"""Run the consumer's real BGE/FAISS semantic stage offline, without changing its output."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/semantic_library'


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def run(consumer, original, output):
    import faiss
    import torch
    torch.set_num_threads(4)
    sys.path.insert(0, str(consumer.resolve()))
    from domain_routing import semantic as sem
    from offline.build_domain_library import digest, save

    faiss.omp_set_num_threads(1)
    original = original / 'output/domain_semantic_index' if original else None
    from shutil import copyfile
    with TemporaryDirectory() as baseline:
        sem.OUT = Path(baseline)
        if original:
            for filename in sem.FILES:
                copyfile(original/filename, sem.OUT/filename)
        else:
            from offline.build_index import build_index, DEFAULT_MODEL
            base=read(DATA/'source/domain.json')
            save(sem.OUT/'samples.json',dict(samples=base))
            build_index(sem.OUT/'samples.json',sem.OUT,DEFAULT_MODEL,32)
            save(sem.OUT/'audit.json',dict(counts=Counter(r['scene_id'] for r in base)))
            save(sem.OUT/'manifest.json',dict(experimental=True,version='domain-v1-rebuilt',
                 files={k:digest(sem.OUT/k) for k in sem.FILES if k!='manifest.json'},
                 documents=digest(sem.CFG/'documents.json'),
                 normalizer=digest(consumer/'common/normalization/text.py')))
        index, rows, vectors, info = sem.resources()
        run_comparison(sem, sem.OUT, output, index, rows, vectors, info)


def run_comparison(sem, original, output, index, rows, vectors, info):
    import faiss
    from offline.build_domain_library import digest, evaluation, save, audit
    from common.normalization.text import normalize_text
    if rows != read(DATA/'source/domain.json') or sem.read(sem.CFG/'ood_extra.json') != read(DATA/'source/extra.json'):
        raise ValueError('外部基线不一致')
    if read(DATA/'release/ood_extra.json') != sem.read(sem.CFG/'ood_extra.json'):
        raise ValueError('域外补充集不匹配')
    new = read(DATA/'release/samples.json')['samples']
    if new[:len(rows)] != rows:
        raise ValueError('增量改变了既有样例')
    additions = new[len(rows):]
    queries = [q for q in evaluation() if q['split']=='development']
    near = audit(new,queries,[])
    if near:
        raise ValueError(near[:2])
    probes = read(DATA/'source/probes.json')
    model = sem._model(info['model'])
    check = model.encode([r['text'] for r in rows[::25]], normalize_embeddings=True,show_progress_bar=False)
    if min((vectors[::25]*check).sum(axis=1))<.999:
        raise ValueError('编码器不兼容')

    def predict(q):
        r = sem.match(dict(normalized_text=normalize_text(q['text'])))
        if r['execution_status'] != 'success':
            raise RuntimeError(r)
        return dict(action=r['decision'], domain=r['domain_id'], reason=r['reason_code'])

    def trial():
        return [predict(q) for q in queries+probes]

    before = trial()
    with TemporaryDirectory() as stage:
        folder = Path(stage)
        augmented = faiss.clone_index(index)
        augmented.add(model.encode([r['text'] for r in additions],normalize_embeddings=True,
                                   show_progress_bar=False).astype('float32'))
        faiss.write_index(augmented,str(folder/'intent.index'))
        save(folder/'metadata.json',dict(read(original/'metadata.json'),samples=new))
        save(folder/'samples.json',dict(samples=new))
        save(folder/'audit.json',dict(counts=Counter(r['scene_id'] for r in new)))
        manifest = read(original/'manifest.json')
        manifest['version']='domain-extension-20261231'
        manifest['files']={k:digest(folder/k) for k in manifest['files']}
        save(folder/'manifest.json',manifest)
        sem.OUT=folder
        sem._index.cache_clear()
        after=trial()

    def correct(q,r):
        return (q['expected']['decision'],q['expected']['domain_id'])==(r['action'],r['domain'])

    report={'release':read(DATA/'release/manifest.json')['sha256'],
            'matcher':digest(Path(sem.__file__)), 'index':info['index_hash'],'model':info['model'],'thresholds':digest(sem.CONFIG)}
    for name,sl in [('development',slice(0,len(queries))),('probes',slice(len(queries),None))]:
        cases = list(zip((queries+probes)[sl],before[sl],after[sl],strict=True))
        summary = {}
        for i,label in [(1,'before'),(2,'after')]:
            summary[label]=dict(actions=Counter(t[i]['action'] for t in cases),
                                correct=sum(correct(t[0],t[i]) for t in cases),
                                wrong_direct=sum(t[i]['action'] in ('OOD','CONFIRMED') and
                                                 not correct(t[0],t[i]) for t in cases))
        summary['regressions']=[q['id'] for q,a,b in cases if correct(q,a) and not correct(q,b)]
        summary['changes']=[dict(id=q['id'],before=a,after=b) for q,a,b in cases if a!=b]
        report[name]=summary
        print(name,summary['before'],summary['after'],summary['regressions'],flush=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    if any(report[k]['regressions'] or report[k]['after']['wrong_direct']>report[k]['before']['wrong_direct']
           for k in ('development','probes')):
        raise SystemExit('回归未通过，禁止启用')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('consumer',type=Path)
    parser.add_argument('original',type=Path,nargs='?')
    parser.add_argument('--output',type=Path,default=DATA/'regression.json')
    args=parser.parse_args()
    run(args.consumer,args.original,args.output)
