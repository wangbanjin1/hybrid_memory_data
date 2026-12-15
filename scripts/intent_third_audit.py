"""Audit the request-level rule independently of the stored feature-level judgments."""
from intent_third_results import *
def audit(cases):
    with (folder/'调整前请求判定.csv').open(encoding='utf-8-sig') as f:
        old={k:(a,b) for k,a,b in list(csv.reader(f))[1:]}
    assert len(old)==len(cases)==3000
    change=[];pending=[]
    context={'BQ-0535':'仅有名词短语，缺少后续诉求','BQ-0231':'词序残缺，需要原始上下文','MobileCS-0076':'语音转写不清，需要补上下文','MobileCS-0038':'问候和应答后没有说完具体诉求'}
    for x in cases:
        k=x['id'];a,b=old[k];c=x['status'];d=supplemented(x)
        if (a,b)!=(c,d):change.append([k,x['text'],a,c,b,d])
        if d==un:
            reason=context.get(k,'已有可读的表达线索，建议重新标注')
            pending.append([k,x['text'],reason,'；'.join(e['label']+'（'+e['reason']+'）' for e in x['orig'])])
    output('请求判定变更',['编号','原文','独立提取调整前','独立提取调整后','历史合并调整前','历史合并调整后'],change)
    output('待复核请求',['编号','原文','阅读建议','未保留特征及原因'],pending)
    moves=Counter(r[5] for r in change if r[4]==un and r[5]!=un)
    assert moves=={'部分匹配':324,coarse:4,none:2} and len(pending)==33
    assert all(supplemented(x)=='部分匹配' for x in cases if x['id'] in ['MobileCS-0216','CSDS-0127'])
    return len(pending)
