"""Build 12 incremental cohorts plus additional independent rejection requests."""
import json
from scripts.network_increment import nt, plan, staged, make_requests

WORK = nt.WORK/'scale2000'
WORK.mkdir(exist_ok=True,parents=True)
CFG = nt.load_config()
APPS = nt.BusinessRuleEngine(CFG['business_rules']).apps
SYSTEM = nt.SYSTEM + """
按表达要求灵活变换措辞，长背景至多一句。避免照抄开头，避免反复使用“有两件事”“以下要求同时生效”，句子要自然。每句只表达原来的业务。不要把改写说明、表达要求、业务规则写进请求，不要在末尾总结。咨询须出现“只咨询，不执行”。同步必须保留本人授权。条件、等待时延、额外延迟、首次响应或字幕首字这些指标含义必须完整。保留网侧、联网省电含义。"""

def dump(path,data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    tmp.replace(path)


def render(items, path, system=SYSTEM):
    client=nt.DashScopeClient(CFG['llm'],WORK)
    requests=make_requests(items)
    output=nt.load(path) if path.exists() else {}
    for attempt,size in enumerate([6,3,1]):
        todo=[k for k in requests if k not in output]
        packs=[{k:requests[k] for k in todo[i:i+size]} for i in range(0,len(todo),size)]
        for i in range(0,len(packs),12):
            chunk=packs[i:i+12]
            replies=client.batch_call_json([dict(model=CFG['llm']['generator_model'],system=system,
                user=json.dumps(pack,ensure_ascii=False),temperature=.78,max_tokens=360*size,
                bypass_cache=bool(attempt)) for pack in chunk])
            for pack,reply in zip(chunk,replies,strict=True):
                if not isinstance(reply,dict):
                    continue
                for k in pack:
                    item=items[int(k)]
                    text=reply.get(k)
                    if not isinstance(text,str):
                        continue
                    try:
                        nt.package(int(k),item['plan'],item['bindings'],text,APPS)
                    except (KeyError,ValueError,IndexError):
                        continue
                    output[k]=text
            dump(path,output)
            print(path.name,attempt,len(output),flush=True)
            if i==0 and not output:
                raise RuntimeError('No valid responses')
        if len(output)==len(items):
            break


def generate():
    history=nt.rows(nt.OUT/'network.jsonl')
    items=[]
    for number in range(1,13):
        batch=plan(history,409+number)
        history.extend(staged(batch,{str(i):r['plan'][-1] for i,r in enumerate(batch)},number))
        items.extend(batch)
    dump(WORK/'plans.json',items)
    render(items,WORK/'business.json')


if __name__=='__main__':
    generate()
