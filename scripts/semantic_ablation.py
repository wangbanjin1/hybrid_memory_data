"""Offline deduplication and three-arm retrieval experiment. No live index changes."""
import sys
from pathlib import Path
import json
from collections import Counter
from tempfile import TemporaryDirectory

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/semantic_library'
OUT=DATA/'trials/bailian_01'


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def save(name,obj):
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def dedup(rows,refs,vectors,cutoff=.90):
    # Only compare equivalent annotated intents. Keep a direct witness, never transitively merge.
    def signature(r):
        ref=refs.get(r['sample_id'])
        if not ref:
            return r['sample_id']
        return (r['scene_id'],r['group_id'],ref['intents'][0]['goal'],
                tuple((s['key'],s['operator'],s['value'],s['unit'],s['status']) for s in ref['slots']))
    kept,removed=[],[]
    seen={}
    for i,r in enumerate(rows):
        group=seen.setdefault(signature(r),[])
        if group:
            scores=vectors[group]@vectors[i]
            j=group[int(scores.argmax())]
            if scores.max()>=cutoff:
                removed.append(dict(removed=r['sample_id'],kept=rows[j]['sample_id'],
                                    similarity=float(scores.max()),text=r['text'],reference=rows[j]['text']))
                continue
        kept.append(i)
        group.append(i)
    return kept,removed


def start(consumer):
    import torch,faiss
    torch.set_num_threads(4)
    faiss.omp_set_num_threads(1)
    sys.path.insert(0,str(consumer.resolve()))
    from domain_routing import semantic as sem
    from offline.build_index import DEFAULT_MODEL
    model=sem._model(DEFAULT_MODEL)
    rows=read(DATA/'release/samples.json')['samples']
    refs={r['sample_id']:r for r in read(DATA/'release/references.json')}
    vectors=model.encode([r['text'] for r in rows],normalize_embeddings=True,show_progress_bar=False)
    kept,removed=dedup(rows,refs,vectors)
    save('dedup.json',dict(threshold=.90,original=len(rows),retained=len(kept),removed=removed))
    print('retained',len(kept),'removed',len(removed),flush=True)
    if 'compare' in sys.argv:
        compare(sem,model,rows,refs,vectors,kept)


def compare(sem,model,rows,refs,vectors,kept):
    import faiss
    from offline.build_domain_library import evaluation, digest, audit, save as write
    from common.normalization.text import normalize_text
    from offline.build_index import DEFAULT_MODEL, QUERY_PREFIX
    queries=[q for q in evaluation() if q['split']=='development']
    probes=[dict(q,split='probes',group_id=q['id']) for q in read(DATA/'source/probes.json')]
    candidates=read(OUT/'accepted.json')
    additions=candidates['samples']
    if not additions:
        raise ValueError('没有通过审核的增量')
    if read(DATA/'release/ood_extra.json')!=sem.read(sem.CFG/'ood_extra.json'):
        raise ValueError('额外域外库不一致')
    # Evaluate semantic novelty against the full source, including removed rows and OOD.
    new=model.encode([r['text'] for r in additions],normalize_embeddings=True,show_progress_bar=False)
    extra=model.encode(read(DATA/'release/ood_extra.json'),normalize_embeddings=True,show_progress_bar=False)
    history=np.vstack([vectors,extra])
    keep_new=[]
    blocked=[]
    for i,r in enumerate(additions):
        score=float((history@new[i]).max())
        if score>=.90 or audit([r],queries+probes,[]):
            blocked.append(dict(id=r['sample_id'],score=score))
        else:
            keep_new.append(i)
            history=np.vstack([history,new[i]])
    inc=[additions[i] for i in keep_new]
    base=[rows[i] for i in kept]
    merged=base+inc
    refs.update({r['sample_id']:r for r in candidates['references']})
    save('expanded.json',dict(samples=merged,references=[refs[r['sample_id']] for r in merged if r['sample_id'] in refs],
                              experimental=True,blocked=blocked))
    arms={'original':(rows,vectors),'deduplicated':(base,vectors[kept]),
          'expanded':(merged,np.vstack([vectors[kept],new[keep_new]]))}
    allq=queries+probes
    def run(pair, batch):
        bank,x=pair
        with TemporaryDirectory() as td:
            folder=Path(td)
            index=faiss.IndexFlatIP(x.shape[1])
            index.add(x)
            faiss.write_index(index,str(folder/'intent.index'))
            write(folder/'metadata.json',dict(samples=bank,model=DEFAULT_MODEL,query_prefix=QUERY_PREFIX,dimension=x.shape[1]))
            write(folder/'samples.json',dict(samples=bank))
            write(folder/'audit.json',dict(counts=Counter(r['scene_id'] for r in bank)))
            write(folder/'manifest.json',dict(experimental=True,version='ablation',
                  files={k:digest(folder/k) for k in sem.FILES if k!='manifest.json'},
                  documents=digest(sem.CFG/'documents.json'),normalizer=digest(sem.ROOT/'common/normalization/text.py')))
            sem.OUT=folder
            sem._index.cache_clear()
            results=[]
            for q in batch:
                r=sem.match(dict(normalized_text=normalize_text(q['text'])))
                if r['execution_status']!='success':
                    raise RuntimeError(r)
                expected=q['expected']
                feat=r['features']
                top='OOD' if feat['negative']>feat['score'] else feat['ranking'][0]
                label=expected['domain_id'] or expected['decision']
                best=r['details']['groups'][top]['support'][0]
                results.append(dict(witness=best['sample_id'],score=best['score'],id=q['id'],text=q['text'],expected=label,top=top,
                   decision=r['decision'],domain=r['domain_id'],reason=r['reason_code'],
                   correct=(r['decision'],r['domain_id'])==(expected['decision'],expected['domain_id'])))
            return results
    results={k:run(v,allq) for k,v in arms.items()}
    # Restore direct witnesses lost on development only. Never use validation for selection.
    lost={a['witness'] for a,b in zip(results['original'][:len(queries)],results['expanded'])
          if a['correct'] and not b['correct']}
    restore=[i for i,r in enumerate(rows) if r['sample_id'] in lost and i not in kept]
    final_ids=sorted(kept+restore)
    final=[rows[i] for i in final_ids]+inc
    arms['guarded']=(final,np.vstack([vectors[final_ids],new[keep_new]]))
    save('guarded.json',dict(samples=final,restored=[rows[i]['sample_id'] for i in restore],
        references=[refs[r['sample_id']] for r in final if r['sample_id'] in refs],experimental=True))
    results['guarded']=run(arms['guarded'],allq)
    validation=[q for q in evaluation() if q['split']=='validation']
    if audit(final,validation,[]):
        raise ValueError('与验证集近重复')
    for name,arm in arms.items():
        results[name].extend(run(arm,validation))
    report={'sizes':{k:len(b[0]) for k,b in arms.items()},'added':len(inc),
            'by_domain':Counter(r['scene_id'] for r in inc),'model':DEFAULT_MODEL,
            'thresholds':digest(sem.CONFIG),'matcher':digest(Path(sem.__file__))}
    for section,sl in [('dev',slice(0,len(queries))),('probes',slice(len(queries),len(allq))),('validation',slice(len(allq),None))]:
        report[section]={}
        for name,data in results.items():
            sub=data[sl]
            scored=[q for q in sub if q['expected']!='CLARIFY']
            report[section][name]=dict(n=len(sub),top_n=len(scored),top_hits=sum(q['top']==q['expected'] for q in scored),
               correct=sum(q['correct'] for q in sub),wrong=sum(not q['correct'] and q['decision'] in ('CONFIRMED','OOD') for q in sub),
               actions=Counter(q['decision'] for q in sub))
    # Historical raw Top-1 diagnostic, without the out-of-scope network domain.
    records=[r for r in read(ROOT/'data/intent_training/network.json')['samples']
             if r['structure'] in ('单场景单意图','域外拒识') and r['scope']!='RESUME']
    if records:
        labels=['意图生成体验保障','算网助端(toC)','端网意图节能','网内','域外']
        ids=['experience_assurance','computing_network_assistance','network_device_energy_saving','in_network_intent','OOD']
        gold=np.array([labels.index(r['domains'][0]) for r in records])
        qvec=model.encode([QUERY_PREFIX+r['text'] for r in records],normalize_embeddings=True,show_progress_bar=False)
        diag={}
        for name,(bank,v) in arms.items():
            y=np.array([ids.index(r['scene_id']) for r in bank]+[4]*len(extra))
            scores=qvec@np.vstack([v,extra]).T
            scores[:,y==3]=-1
            ok=y[scores.argmax(axis=1)]==gold
            diag[name]=dict(total=len(records),hits=int(ok.sum()),by_domain={label:int(ok[gold==i].sum()) for i,label in enumerate(labels) if i!=3})
        report['training_top1']=diag
    save('results.json',results)
    save('report.json',report)
    print(report)


if __name__=='__main__':
    start(Path(sys.argv[1]))
