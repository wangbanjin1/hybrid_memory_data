"""Build a deterministic, separately auditable context increment from unused request groups."""
import json
import random
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from scripts.routing_context import ROOT, DEFAULT, read, digest, assemble, retrieve, stats

CONFIG=ROOT/'configs/routing_context_increment.json'
BASE=ROOT/'data/routing_context'


def plan(pool, cfg):
    rng=random.Random(cfg['seed'])
    resume=[]
    strata=defaultdict(list)
    for row in pool:
        if row['scope']=='RESUME':
            resume.append(row)
        else:
            key=(row['intents'][0]['scene'] if row['intent_count'] else '域外',row['pattern'])
            strata[key].append(row)
    modes=cfg['history_modes']
    for row in resume:
        yield row,None,['检索']
        for mode in modes:
            yield row,mode,['历史','历史与检索']
    pairs=cfg['size']-len(pool)-2*len(resume)*len(modes)
    if not 0<=pairs<=len(pool)-len(resume):
        raise ValueError('当前可用请求不足以满足指定数量')
    # Spread paired controls across service and expression strata.
    ordered=[]
    for group in strata.values():
        rng.shuffle(group)
        ordered.extend(((i+rng.random())/len(group),row) for i,row in enumerate(group))
    ordered.sort(key=lambda x:x[0])
    for i,(_,row) in enumerate(ordered):
        if i<pairs:
            variants=[('历史','检索')[i%2],'历史与检索']
        else:
            variants=[('历史','检索','历史与检索')[i%3]]
        options=[t for t in cfg['distractors'] if not row['intent_count'] or t[1]!=row['intents'][0]['scene']]
        app,business,scene=rng.choice(options)
        history=dict(app=app,service=business,scene=scene,session=rng.choice(['previous','current']))
        yield row,history,variants


def build(consumer):
    cfg=read(CONFIG)
    base=read(DEFAULT)
    previous=BASE/cfg['parent']
    meta=read(previous/'manifest.json')
    source=ROOT/'data/intent_training'/base['source_batch']/'network.json'
    if any(digest(file)!=meta[key] for file,key in [
            (source,'source_hash'),(previous/'samples.jsonl','samples_hash'),
            (ROOT/base['library'],'index_hash'),(ROOT/base['extra'],'extra_hash')]):
        raise ValueError('源数据或检索库与首批不一致')
    version=subprocess.check_output(['git','-C',str(consumer),'rev-parse','HEAD'],text=True).strip()
    subprocess.run(['git','-C',str(consumer),'diff','--quiet',meta['consumer'],'--','common','offline/build_index.py'],check=True)
    sys.path.insert(0,str(consumer.resolve()))
    from common.preprocessing.pipeline import prepare
    pool=[]
    rejected=[]
    for row in read(source)['samples']:
        if row['id'] in meta['provenance'] or row['intent_count']>1:
            continue
        tasks=prepare(row['text'])['tasks']
        if len(tasks)!=1 or not tasks[0]['normalized_text'].strip():
            rejected.append(dict(id=row['id'],subtasks=len(tasks)))
            continue
        pool.append(row)
    prepared,hits,info=retrieve(base,consumer,pool)
    rows=[]
    for row,mode,variants in plan(pool,cfg):
        number=int(row['id'].split('-')[-1])
        spec=dict(requests=[(number,'inputs',mode)],variants={'inputs':variants})
        for item in assemble([row],spec,prepared,hits):
            item['id']=f"ctx-{meta['total']+len(rows)+1:04}"
            rows.append(item)
    if len(rows)!=cfg['size'] or len({json.dumps(r['input'],sort_keys=True) for r in rows})!=len(rows):
        raise ValueError('增量条数或输入去重失败')
    summary=stats(rows)
    dest=BASE/cfg['batch_id']
    dest.mkdir(exist_ok=True)
    path=dest/'samples.jsonl'
    path.write_bytes(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows).encode())
    manifest=dict(summary,**info,consumer=version,parent=cfg['parent'],source_batch=base['source_batch'],
                  source_hash=digest(source),config_hash=digest(CONFIG),samples_hash=digest(path),excluded=rejected,
                  provenance={r['id']:dict(factors=r['factor_paths'],model=r['render_source']) for r in pool})
    (dest/'manifest.json').write_bytes((json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode())
    print(summary)


if __name__=='__main__':
    build(Path(sys.argv[1]))
