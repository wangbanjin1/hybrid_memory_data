"""Second-round reading check based on the text of 30 additional requests."""
from intent_second_results import *
checks=['查询 待核 查询 待核 办理 其他 查询 查询 查询 查询',
        '查询 其他 查询 查询 查询 待核 其他 查询 待核 查询',
        '办理 查询 查询 查询 办理 查询 其他 其他 查询 查询']
ref={f'{s}-{i:04d}':v for s,seq in zip(QUOTA,checks) for i,v in enumerate(seq.split(),501)}
def check(cases):
    known={k:v for k,v in ref.items() if v!='待核'}
    lines=[]
    for x in cases:
        if x['k'] not in ref:continue
        lines.append([x['k'],x['text'],ref[x['k']], '、'.join(display(n) for n in x['kept'] if n in ('133','58')) or '未命中查询或办理'])
    csvout('新增抽查样本',['样本','原文','阅读判断','闭集复核结果'],lines)
    output=[]
    for name,n in [('查询','133'),('办理','58')]:
        positive={k for k,v in known.items() if name==v}
        pred={x['k'] for x in cases if x['k'] in known and n in x['kept']}
        output.append(f'|{display(n)}|{len(positive&pred)}|{len(pred-positive)}|{len(positive-pred)}|')
    return output
