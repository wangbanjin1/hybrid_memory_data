"""Retry individual rejected plans with a short evidence-only instruction."""
import asyncio
import json
import re
import httpx
from scripts.routing_bulk_accept import (WORK, ROOT,rows,Similarity,additional_checks,load_config,
                                        package,validate_tokens,write)
from scripts.semantic_training import requests,restore_markers
from scripts.routing_entities import NEGATIVES
from src.pipeline.llm_client import DashScopeClient


async def retry(folder):
    cfg=load_config()['llm']
    model=cfg['generator_model']
    client=DashScopeClient(dict(cfg,max_retries=1),WORK)
    failed=json.loads((folder/'rejected.json').read_text('utf8'))
    dest=folder/'fixed.json'
    fixed=json.loads(dest.read_text('utf8')) if dest.exists() else {}
    lookup=Similarity()
    for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')):
        for r in rows(f):
            lookup.add(str(r['首轮输入']))
    evaluation=lookup
    lookup=Similarity()
    for row in json.loads((folder/'baseline.json').read_text('utf8'))['samples']:
        lookup.add(row['text'])
    for f in folder.glob('accepted_*.json'):
        start=int(f.stem.split('_')[-1])
        for k,v in json.loads(f.read_text('utf8')).items():
            key=str(start+int(k))
            if key not in failed and key not in fixed:
                lookup.add(v)
    for k,v in fixed.items():
        if k not in failed:
            lookup.add(v)
    sem=asyncio.Semaphore(5)
    async def one(http,key):
        idx=int(key)
        offset=idx//50*50
        plan=json.loads((folder/f'plan_{offset}.json').read_text('utf8'))[1][idx%50]
        job=requests([plan],idx)['0']
        groups=[]
        for i,intent in enumerate(job['要求'],1):
            if not isinstance(intent,dict):
                groups.append(intent)
                continue
            parts=[]
            for field in job['值']:
                if i not in field['归属'] or field['类型'] in ('日期','开始时间','结束时间','持续时长'):
                    continue
                val=field['原样保留'][1:-1]
                role=field['角色']
                op=field['运算']
                if role=='排除':val='不要'+val
                elif role=='首选':val='优先'+val
                elif role=='备选':val='不行再用'+val
                elif field['类型']=='分辨率' and role=='指定':val='改用'+val
                elif field['类型']=='分辨率' and role=='候选' and any('P' in w for w in parts):val='或者'+val
                elif field['类型'] in ('时延','上行速率','首包响应','字幕首字时延','接管时间','额外延迟'):
                    val={'<=':'不超过','>=':'不低于','<':'低于','>':'高于','+':'比上次提高'}[op]+val
                if field['类型']=='对象' and intent['业务']=='弱网本地接管':
                    val='网侧的'+val
                if field['类型'] in ('分辨率','上行速率','时延') and not any(field['类型'] in w for w in parts):
                    val=field['类型']+val
                if field['类型']=='对象' and intent['业务']=='弱网本地接管':
                    val='网侧的'+field['原样保留'][1:-1]
                parts.append(val)
            hints={'直播':'写开直播','音视频通话':'写视频通话','视频会议':'写会议','低电量触发':'微信消息不能漏',
                   '关键消息可达':'写网络配合，微信消息必须可达','息屏信令节能':'写网络配合，保留来电',
                   '后台通信节能':'写网络配合，例外业务名后紧接除外','智能摘要':'篇幅写约'}.get(intent['业务'],'')
            if any('已纠正'==f['角色'] and i in f['归属'] for f in job['值']):
                hints+=' 两个数字之间要说不对改成'
            if intent['业务'] in ('关键消息可达','后台通信节能','息屏信令节能'):
                parts.insert(0,'网络配合省电')
            if intent['业务']=='音视频通话' and not any('视频通话' in w for w in parts):
                parts.insert(0,'视频通话')
            if intent['业务']=='直播' and not any('直播' in w for w in parts):
                parts.insert(0,'开直播')
            groups.append([parts,hints])
        time=[f['原样保留'][1:-1] for f in job['值'] if f['类型'] in ('日期','开始时间','结束时间','持续时长')]
        task=dict(各项按顺序分别完整表达=groups,共用时间=time,时间形式=job['时间'],语气=job['表达']['表达要求'],
                  请求性质='只咨询，先别执行' if plan[1]=='只问不办' else '直接提出需求')
        sys='以用户口吻写自然中文原话。输出JSON对象，只有text字段，纯文本，不要任何括号和标记。每组词必须逐字出现且次数准确，先说完一组再说下一组，组间用分号，不能遗漏。分辨率、时延、上行速率须写指标名称。日期和时刻相邻，仅结束请在时刻后写结束。不要增加数值、条件、设备和应用。不输出指导语。礼貌用您好，问候用你好，委婉用能不能。'
        if not plan[0]:
            item=NEGATIVES[plan[2][1:-2]]
            task=dict(意图=item['domain'],必须原样出现的词=item['anchors'],语气=job['表达']['表达要求'],
                      场景变化=['替家人处理','临时遇到问题','自己先尝试过','询问需要的步骤','希望约时间','交代个人原因'][idx%6])
            sys='输出JSON对象只有text字段，创作有个人动机的中文用户问题，不能复述提示语和示例，禁止提及包含和关键词。保留给定词，变化语序和动机，不回复用户，不添加域内操作。'
        for attempt in range(9):
            result=await client._call_json_async(http,sem,model,sys,json.dumps(task,ensure_ascii=False),max_tokens=360,temperature=.85,bypass_cache=True)
            if not isinstance(result,dict) or not result:
                continue
            try:
                value=restore_markers(result.get('text'),job)
                row=package(idx,plan,value,model)
                validate_tokens(row)
                additional_checks(row)
                if lookup.score(row['text'])>=.8 or evaluation.score(row['text'])>=(.4 if not plan[0] else .8):
                    raise ValueError('换一种开头和措辞，重新表达，内容不能雷同')
            except (ValueError,IndexError,KeyError) as exc:
                task['上次错误']=str(exc).replace('$','')
                continue
            lookup.add(row['text'])
            fixed[key]=value
            write(dest,fixed)
            print('resolved',key,flush=True)
            return
        print('failed',key,task,flush=True)
    async with httpx.AsyncClient(timeout=httpx.Timeout(30,connect=12)) as http:
        await asyncio.gather(*(one(http,k) for k in failed))


if __name__=='__main__':
    asyncio.run(retry(WORK/'plus2000'))
