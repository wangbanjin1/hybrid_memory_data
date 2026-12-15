"""Run two small, explicitly uncached verification requests. Keep receipts separate."""
from intent_trial import OUT,cfg,DashScopeClient,json,rows,PROMPTS
from datetime import datetime,timezone
from unittest.mock import patch
import httpx
sample=['MobileCS-0007','MobileCS-0013','CSDS-0026','BQ-0011','CSDS-0085','BQ-0010']
texts={r['id']:r['turns'] for r in rows}
payload=json.dumps({str(i):texts[k] for i,k in enumerate(sample,1)},ensure_ascii=False)
post=httpx.Client.post
def capture(self,*a,**kw):
    res=post(self,*a,**kw)
    if res.is_success:
        b=res.json()
        record.update(status=res.status_code,id=b.get('id'),request_id=res.headers.get('x-request-id'),model=b.get('model'),usage=b.get('usage'),date=res.headers.get('date'))
    return res
if __name__=='__main__':
    dest=OUT/('verify_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
    dest.mkdir()
    print(dest)
    for mode,role in [('closed','judge_model'),('open','generator_model')]:
        c=DashScopeClient(dict(cfg,enable_cache=False,max_retries=1),dest)
        record=dict(mode=mode,sample=sample,requested_model=cfg[role])
        with patch.object(httpx.Client,'post',capture):
            v=c.call_json_sync(cfg[role],PROMPTS[mode],payload,temperature=0,max_tokens=1500,tag='verify',bypass_cache=True)
        record.update(local=c.usage,output=v)
        (dest/f'{mode}.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
        print(record.get('status'),record.get('model'),str(record.get('id'))[:10],c.usage,v)
