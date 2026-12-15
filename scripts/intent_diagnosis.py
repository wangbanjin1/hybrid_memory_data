"""Check whether evidence and explicit exclusions reduce category errors on diagnosis cases."""
from intent_report import target
from intent_trial import rows,OUT,cfg,DashScopeClient,json,ThreadPoolExecutor
prompt="""只分析一个用户请求。返回JSON对象，键仅限Q、A、U，值是用户原文中的最短连续引文，不匹配的键省略，均无则{}。U优先且互斥：明显半句中断、仅报所在地没说问题、或两个不同业务目标。Q：询问信息、异常原因、怎么办、能否、请求查询，可省略问句谓语。A：明确让对方实际执行状态变更（恢复、解绑、取消等）。请帮查、想问能改吗、问故障原因均只有Q，陈述已经做过的操作不算A。仅报告现象不问则{}。"""
def check(r):
    client=DashScopeClient(cfg,OUT/'cache')
    v=client.call_json_sync(cfg['judge_model'],prompt,json.dumps(r['turns'],ensure_ascii=False),max_tokens=400,temperature=0,tag='intent_check')
    return r['id'],{k:e for k,e in v.items() if k in ('Q','A','U') and isinstance(e,str) and e and any(e in t for t in r['turns'])}
if __name__=='__main__':
    with ThreadPoolExecutor(4) as p: d=dict(p.map(check,[r for r in rows if r['id'] in target]))
    (OUT/'diagnosis.json').write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
    for c in 'QAU':
        a={k for k,v in target.items() if c in v}
        b={k for k,v in d.items() if c in v}
        print(c,len(a&b),len(b-a),len(a-b))
