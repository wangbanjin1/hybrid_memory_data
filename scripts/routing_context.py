"""Assemble paired training inputs without modifying the factor tree or live cohort."""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from scripts.routing_history import routing_input

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT/'configs/routing_context.json'
DOMAINS = {'experience_assurance':'体验保障', 'computing_network_assistance':'算网助端',
           'network_device_energy_saving':'端网节能', 'OOD':'域外'}
NOW = '2026-12-31T09:30:00+08:00'


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def context(row, mode):
    # Synthetic snapshots only. Neither original scene answers nor future states are used as evidence.
    user = 'u-'+row['id']
    ctx = dict(user=user, session='current', turn=4, as_of=NOW, candidates=[])
    if mode is None:
        return ctx
    prior = row['input'].get('previous')
    distractor = mode if isinstance(mode,dict) else None
    if distractor:
        mode='独立任务'
    same = mode.startswith('同会话') or mode in ('已撤销','多候选待澄清')
    def task(idx, app, service, sid, status='生效中'):
        return dict(task_id=idx, user_id=user, session_id=sid, turn=2 if sid=='current' else 1,
                    ingested_at='2026-12-31T09:28:00+08:00' if sid=='current' else '2026-12-31T09:05:00+08:00',
                    confirmed_scene='体验保障', application=app, business=service,
                    start_time='2026-12-31T09:00:00+08:00',end_time='2026-12-31T10:00:00+08:00',
                    duration_minutes=60, status=status)
    if distractor:
        if prior:
            raise ValueError('历史干扰不得替代续办任务')
        item=task('T1',distractor['app'],distractor['service'],distractor['session'])
        item['confirmed_scene']=distractor['scene']
        ctx['candidates']=[item]
        return ctx
    if mode in ('无关任务','同名应用干扰'):
        if prior:
            raise ValueError('续答需要明确历史构造规则')
        ctx['candidates']=[task('T1','腾讯会议','视频会议','previous')]
        return ctx
    if not prior or mode not in ('同会话唯一','跨会话唯一','同会话可消歧','跨会话可消歧','已撤销','多候选待澄清'):
        raise ValueError('历史模式与请求不兼容')
    sid='current' if same else 'previous'
    main=task('T2' if mode=='同会话可消歧' else 'T1',prior['应用'],prior['业务'],sid,
              '已撤销' if mode=='已撤销' else '生效中')
    main.update(direction=prior['传输方向'],latency_ms=prior['时延'])
    if main['duration_minutes']!=prior['持续时间']:
        raise ValueError('历史时长不一致')
    ctx['candidates'].append(main)
    if mode.endswith('可消歧'):
        ctx['candidates'].append(task('T1' if main['task_id']=='T2' else 'T2','优酷','视频点播','other'))
    if mode=='多候选待澄清':
        # Both tasks were confirmed together, no order or recency cue selects one.
        ctx['candidates'].append(dict(main,task_id='T2',application='钉钉' if main['application']=='腾讯会议' else '腾讯会议'))
    return ctx


def supervise(row, visible):
    """Ground truth depends on visible tasks, never on the retrieved illustration."""
    if row['scope']=='OOD':
        return dict(decision='域外拒识',scene=None,task=None,reason='域外诉求')
    if row['scope']=='ID':
        name=row['domains'][0]
        scene={'意图生成体验保障':'体验保障','端网意图节能':'端网节能','算网助端(toC)':'算网助端'}[name]
        return dict(decision='确认场景',scene=scene,task=None,reason='本轮独立诉求')
    if row['scope']!='RESUME' or row['intents'][0]['scene']!='视频会议':
        raise ValueError('未支持的续答类型')
    matches=[t for t in visible if t['business']=='视频会议']
    valid=[t for t in matches if t['status']=='生效中' and t['start_time']<=NOW<t['end_time']]
    if len(valid)==1:
        return dict(decision='复用历史场景',scene=valid[0]['confirmed_scene'],task=valid[0]['task_id'],
                    reason='唯一有效任务' if len(visible)==1 else '业务对象消歧')
    return dict(decision='澄清',scene=None,task=None,reason=(
        '多个有效任务' if valid else '关联已失效' if matches else '缺少关联任务'))


def retrieve(config, consumer, selected):
    import faiss
    import torch
    import numpy as np
    sys.path.insert(0,str(consumer.resolve()))
    from common.preprocessing.pipeline import prepare
    from common.models.model_manager import _model
    from offline.build_index import QUERY_PREFIX, DEFAULT_MODEL
    torch.set_num_threads(4)
    faiss.omp_set_num_threads(1)
    library=read(ROOT/config['library'])
    refs={r['sample_id']:r for r in library['references']}
    bank=[r for r in library['samples'] if r['scene_id'] in DOMAINS]
    bank.extend(dict(sample_id=f'extra-{j:02}',text=t,scene_id='OOD')
                for j,t in enumerate(read(ROOT/config['extra'])))
    prepared={}
    for row in selected:
        result=prepare(row['text'])
        if len(result['tasks'])!=1:
            raise ValueError('需要按子意图分别检索 '+row['id'])
        task=result['tasks'][0]
        prepared[row['id']]={k:task[k] for k in ('sub_intent_id','normalized_text','evidence',
                             'negation_scopes','conditions','input_modality')}
    model=_model(DEFAULT_MODEL)
    def encode(texts):
        return model.encode(texts,normalize_embeddings=True,show_progress_bar=False).astype('float32')
    vectors=encode([r['text'] for r in bank])
    queries=encode([QUERY_PREFIX+p['normalized_text'] for p in prepared.values()])
    index=faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    scores,order=index.search(queries,len(bank))
    if not np.allclose(scores,np.take_along_axis(queries@vectors.T,order,axis=1),atol=1e-5):
        raise ValueError('相似度复核失败')
    hits={}
    for key,dist,rank in zip(prepared,scores,order,strict=True):
        best=bank[rank[0]]
        other=next(i for i,j in enumerate(rank) if bank[j]['scene_id']!=best['scene_id'])
        ref=refs.get(best['sample_id'])
        hits[key]=dict(sample_id=best['sample_id'],text=best['text'],scene=DOMAINS[best['scene_id']],
                       similarity=round(float(dist[0]),6),margin=round(float(dist[0]-dist[other]),6),
                       reference_intents=ref['intents'] if ref else [],reference_slots=ref['slots'] if ref else [])
    return prepared,hits,dict(model=DEFAULT_MODEL,prefix=QUERY_PREFIX,library_size=len(bank),
                              index_hash=digest(ROOT/config['library']),extra_hash=digest(ROOT/config['extra']))



def assemble(selected, config, prepared, hits):
    rows=[]
    for row,(number,combo,mode) in zip(selected,config['requests'],strict=True):
        sid=row['id']
        if sid!=f'v3-routing-{number:03}' or row['intent_count']>1:
            raise ValueError('请求编号或意图数量错误')
        for variant in config['variants'][combo]:
            if variant not in ('请求','历史','检索','历史与检索'):
                raise ValueError('未定义的输入配置')
            ctx=context(row,mode if '历史' in variant else None)
            inputs=routing_input(row['text'],source=row['input']['source'],**ctx)
            inputs['as_of']=NOW
            inputs['preprocessing']=prepared[sid]
            if ('历史' in variant)!=bool(inputs.get('history_candidates')):
                raise ValueError('历史拼接不完整')
            label=supervise(row,inputs.get('history_candidates',[]))
            if '检索' in variant:
                inputs['rag']=hits[sid]
            target={k:row[k] for k in ('intent_count','count_mask','intent_labels','tokens','entities',
                                      'slots','entity_relations','slot_relations','intent_relations')}
            target['routing']=label
            target['history_links']=[dict(entity=link['entity'],task=label['task'],relation='refers_to')
                                     for link in row.get('history_links',[]) if label['task']]
            rows.append(dict(id=f'ctx-{len(rows)+1:03}',group_id=sid,variant=variant,
                             input=inputs,target=target))
    return rows


def stats(rows):
    count=Counter()
    for r in rows:
        inp=r['input']
        route=r['target']['routing']
        if 'rag' in inp:
            expected=route['scene'] or ('域外' if route['decision']=='域外拒识' else None)
            count['不可确定' if not expected else '一致' if inp['rag']['scene']==expected else '不一致']+=1
    return dict(total=len(rows),groups=len({r['group_id'] for r in rows}),
                variants=Counter(r['variant'] for r in rows),
                decisions=Counter(r['target']['routing']['decision'] for r in rows),
                reasons=Counter(r['target']['routing']['reason'] for r in rows),rag=count)


def build(consumer,config_file=DEFAULT):
    import subprocess
    config=read(config_file)
    source=ROOT/'data/intent_training'/config['source_batch']/'network.json'
    bundle=read(source)
    base={r['id']:r for r in bundle['samples']}
    selected=[base[f'v3-routing-{n:03}'] for n,_,_ in config['requests']]
    if len({r['id'] for r in selected})!=len(selected):
        raise ValueError('重复请求')
    version=subprocess.check_output(['git','-C',str(consumer),'rev-parse','HEAD'],text=True).strip()
    if subprocess.run(['git','-C',str(consumer),'diff','--quiet',config['consumer_version'],
                       'HEAD','--','common','offline/build_index.py']).returncode:
        raise ValueError('预处理或检索版本变化，须重新核验')
    prepared,hits,meta=retrieve(config,consumer,selected)
    rows=assemble(selected,config,prepared,hits)
    summary=stats(rows)
    dest=ROOT/'data/routing_context'/config['batch_id']
    dest.mkdir(exist_ok=True,parents=True)
    def write(name,content):
        (dest/name).write_bytes(content.encode('utf8'))
    write('samples.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    write('manifest.json',json.dumps(dict(summary,**meta,consumer=version,source_batch=config['source_batch'],
        source_hash=digest(source),config_hash=digest(config_file),samples_hash=digest(dest/'samples.jsonl'),
        provenance={r['id']:dict(factors=r['factor_paths'],model=r['render_source']) for r in selected}),
        ensure_ascii=False,indent=2)+'\n')
    from scripts.routing_context_view import render
    render(dest,rows)
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('consumer',type=Path)
    parser.add_argument('--config',type=Path,default=DEFAULT)
    args=parser.parse_args()
    build(args.consumer,args.config)
