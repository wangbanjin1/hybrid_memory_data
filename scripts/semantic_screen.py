"""Freeze quality decisions before retrieval comparisons."""
from scripts.semantic_ablation import DATA, OUT, ROOT, read, save
from scripts.semantic_release import assemble, key
from scripts.semantic_expand import plans, project
from scripts.routing_physics import engine, check

REJECT={'BL-005':'下行修饰划动，语序不自然','BL-009':'下行看直播不自然',
        'BL-017':'回切方向不明确','BL-027':'没有明确网络协同要求',
        'BL-030':'询问能否收到验证码，没有申请节能','BL-032':'把微信消息误写成节能消息',
        'BL-036':'电话低电量说法生硬','BL-045':'直播充值金币对象含混'}
SCENE={'游戏':'手机游戏','直播':'直播','传文件':'文件传输','视频会议':'视频会议'}


def screen():
    accepted=[]
    reasons={}
    bank=read(DATA/'release/samples.json')['samples']
    extra=read(DATA/'source/extra.json')
    excluded=[r['text'] for r in read(DATA/'source/probes.json')]
    excluded.extend(r['text'] for r in read(ROOT/'data/intent_training/network.json')['samples'])
    for path in (ROOT/'runs').glob('batch_*/session_inputs.jsonl'):
        import json
        for line in path.read_text('utf-8-sig').splitlines():
            excluded.append(str(json.loads(line)['首轮输入']))
    rules=engine()
    for r,p in zip(read(OUT/'candidates.json'),plans(),strict=True):
        if r['plan']!=p:
            raise ValueError('渲染计划不一致')
        if r['review'].get('pass') is not True:
            reasons[p['id']]='未通过异构审查'
            continue
        if p['id'] in REJECT:
            reasons[p['id']]=REJECT[p['id']]
            continue
        if project(p,r['text'])!=r['sample']:
            raise ValueError('槽位与原文不一致')
        for k,w,op,v,u in p['slots']:
            if k in ('时延','上行速率'):
                check(rules,SCENE[p['slots'][0][1]],None,[(k,op,v,u)])
        accepted.append(r['sample'])
    rows=assemble(bank,extra,accepted,excluded)
    save('accepted.json',dict(samples=rows[len(bank):],references=accepted,rejected=reasons))
    print(len(accepted),len(reasons))


if __name__=='__main__':
    screen()
