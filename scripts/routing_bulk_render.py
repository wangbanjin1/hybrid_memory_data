"""Render staged routing plans, checkpointing every accepted result."""
import asyncio
import json
import re
import httpx
from collections import Counter,defaultdict
from scripts.routing_bulk import (WORK,ROOT,grams,rows,write,load_config,render_jobs,
                                   restore_markers,package,validate_tokens)
from src.pipeline.llm_client import DashScopeClient


class Similarity:
    def __init__(self):
        self.postings=defaultdict(list)
        self.lengths=[]

    def add(self,text):
        key=grams(text)
        for part in key:
            self.postings[part].append(len(self.lengths))
        self.lengths.append(len(key))

    def score(self,text):
        key=grams(text)
        hits=Counter(i for part in key for i in self.postings[part])
        return max((n/(len(key)+self.lengths[i]-n) for i,n in hits.items()),default=0.)


async def run(folder):
    cfg=load_config()['llm']
    model=cfg['generator_model']
    client=DashScopeClient(dict(cfg,max_retries=1),WORK)
    base=json.loads((folder/'baseline.json').read_text('utf8'))['samples']
    train=Similarity()
    refs=Similarity()
    for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')):
        for r in rows(f):
            refs.add(str(r['首轮输入']))
    if not refs.lengths:
        raise ValueError('缺少评测参照')
    for r in base:
        train.add(r['text'])
    saved={}
    jobs={}
    plans={}
    errors=Counter()
    attempts=Counter()
    queue=asyncio.PriorityQueue()
    sem=asyncio.Semaphore(10)
    limit=len(base)+2000
    prompt=''
    def validate(idx,text):
        row=package(idx,plans[idx],text,model)
        validate_tokens(row)
        if re.search(r'先说时间|帮给|起开始|（|先说条件|先说一下时间|时间定在.*起|起，先给|三项时间|表达要求|触发条件是|未提及|意图编号|业务类型|用户诉求|先说主要|使用礼貌|平实直接|句式|清单中',row['text']):
            raise ValueError('不要暴露指导语或重复用词')
        if max(train.score(row['text']),refs.score(row['text']))>=.8:
            raise ValueError('表达与历史重复，改变句式和细节，保留既定槽位')
        train.add(row['text'])

    async def produce():
        nonlocal prompt
        for offset in range(len(base),limit,50):
            file=folder/f'plan_{offset}.json'
            while not file.exists():
                await asyncio.sleep(1)
            _,pp=json.loads(file.read_text('utf8'))
            tasks,prompt=render_jobs(pp,offset)
            target=folder/f'accepted_{offset}.json'
            old=json.loads(target.read_text('utf8')) if target.exists() else {}
            saved[offset]={}
            pending=[]
            for i,p in enumerate(pp):
                idx=offset+i
                plans[idx]=p
                j=jobs[idx]=tasks[str(i)]
                if not p[0]:
                    j['必检']=['域外仅改写用户原话，必须逐字保留全部关键词，不要回答，不要添加保障意图。请变化语序、措辞和说话背景。']
                if str(i) in old:
                    try:
                        validate(idx,old[str(i)])
                        saved[offset][str(i)]=old[str(i)]
                        continue
                    except ValueError:
                        pass
                pending.append(idx)
            write(target,saved[offset])
            for i in range(0,len(pending),5):
                await queue.put((offset,0,pending[i:i+5]))
            await asyncio.sleep(.02)

    async def worker(http):
        while True:
            offset,round_no,ids=await queue.get()
            try:
                pack={str(i):jobs[i] for i in ids}
                extra='仅返回JSON。不同条目不要互相引用。每个值本身用【】包住，比较词不要包进数值括号内。禁止添加未给出的终端、应用和指标。'
                if round_no:
                    extra+='按上次错误逐项修正。换一种自然说法，不展示说明。'
                result=await client._call_json_async(http,sem,model,prompt+extra,json.dumps(pack,ensure_ascii=False),
                    max_tokens=400*len(pack),temperature=.78 if not round_no else .9,bypass_cache=True)
                retry=[]
                for idx in ids:
                    try:
                        text=restore_markers(result.get(str(idx)) if isinstance(result,dict) else None,jobs[idx])
                        validate(idx,text)
                    except (ValueError,IndexError,KeyError) as exc:
                        msg=str(exc)
                        errors[msg[:32]]+=1
                        if result:
                            attempts[idx]+=1
                            jobs[idx]['上次错误']=msg.replace('$','')
                        if attempts[idx]<10 and round_no<16:
                            retry.append(idx)
                        else:
                            print('pending',idx,msg,flush=True)
                        continue
                    saved[offset][str(idx-offset)]=text
                write(folder/f'accepted_{offset}.json',saved[offset])
                if retry:
                    size=2 if round_no<2 else 1
                    for n in range(0,len(retry),size):
                        await queue.put((offset,round_no+1,retry[n:n+size]))
                if len(saved[offset])==50:
                    print('batch',offset//50+1,'accepted',sum(map(len,saved.values())),flush=True)
                write(folder/'status.json',dict(accepted=sum(map(len,saved.values())),ready=sum(len(v)==50 for v in saved.values()),
                    loaded=len(plans),errors=errors.most_common(10),usage=client.usage))
            finally:
                queue.task_done()

    async with httpx.AsyncClient(timeout=httpx.Timeout(38,connect=12),limits=httpx.Limits(max_connections=10,max_keepalive_connections=10)) as http:
        workers=[asyncio.create_task(worker(http)) for _ in range(10)]
        await produce()
        join=asyncio.create_task(queue.join())
        done,_=await asyncio.wait([join,*workers],return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers,return_exceptions=True)
    print('accepted',sum(map(len,saved.values())),errors.most_common(8))
    if any(len(v)!=50 for v in saved.values()):
        raise ValueError('存在未通过的样本，请继续渲染')


if __name__=='__main__':
    asyncio.run(run(WORK/'plus2000'))
