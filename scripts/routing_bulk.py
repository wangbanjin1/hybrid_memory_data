"""Resumable multi-batch routing generation, with validation before publication."""
import json
from scripts.routing_increment import (current,select,WORK,package,OUT,ROOT,audit_batch,delta,
                                       check_row,engine,validate_tokens,load_config,rows)
from scripts.semantic_training import render_jobs,restore_markers
from scripts.intent_training import grams
from scripts.routing_physics import combinations_of,SCENES
from collections import Counter

def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8')
    tmp.replace(path)


def prepare(folder):
    active=current()
    folder.mkdir(parents=True,exist_ok=True)
    if not (folder/'baseline.json').exists():
        write(folder/'baseline.json',active)
    history=json.loads((folder/'baseline.json').read_text('utf8'))['samples']
    if active['samples'][:len(history)]!=history:
        raise ValueError('历史样本已变化')
    for start in range(len(history),len(history)+2000,50):
        file=folder/f'plan_{start}.json'
        if file.exists():
            seed,pp=json.loads(file.read_text('utf8'))
        else:
            seed,pp=select(history)
            write(file,[seed,pp])
        draft=[package(start+i,p,p[2],'test') for i,p in enumerate(pp)]
        audit_batch(draft)
        history.extend(draft)
        print('planned',len(history),len(set(combinations_of(history))),flush=True)


if __name__=='__main__':
    prepare(WORK/'plus2000')
