"""Opt-in boundary probes for observed planning gaps; never mutate the production registry."""
from run import *
from unittest.mock import patch

def extra():
    specs={}
    def add(code,title,modes,p2,conditions,expect):
        specs[code]=dict(group=code[:2],title=title,modes=modes.split(),conditions={"P2":p2}|conditions,
                         history={},mutex={},cost=1,dependent=False,check=expect)
    add("I1_POS_EXISTING","已知任务操作","I1.1 I1.5 I2.5","P2_003|P2_004|P2_005",dict(时间参考基准="已有任务",P3="P3_002|P3_003|P3_009"),"本轮明确给出任务标识，区分修改、撤销与查询，不额外查长期记忆")
    add("I2_NEG_OBJECT","对象指错","I2.3 I3.2","P2_009|P2_013",dict(纠正错误="纠正用户原话|纠正系统理解"),"先定位冲突的业务对象，再用纠正后的业务范围")
    add("I3_NEG_APP","白名单外","I1.4 I2.11","P2_010|P2_011",dict(业务合法性="白名单外"),"识别越界对象，不把参照应用当作请求目标")
    for code,t,p in [("FORMAT","无效时刻","P2_014"),("ORDER","起止倒置","P2_015"),("DURATION","时长矛盾","P2_016")]:
        add("I3_NEG_"+code,t,"I2.1 I2.3",p,dict(时间合法性=t),"指出时间错误，禁止输出无效参数")
    add("I3_NEG_CONFLICT","数值约束冲突","I2.6 I2.3","P2_018|P2_022",dict(参数合法性="约束冲突"),"识别矛盾边界并要求纠正")
    add("I3_NEG_METRIC","无效指标","I2.3 I2.6","P2_020|P2_021",dict(参数合法性="业务不支持",参数类型="|".join(D["参数类型"])),"拒绝业务不支持的指标，保留可解释部分")
    add("I3_NEG_UNIT","指标单位错误","I2.3","P2_019",dict(参数类型="|".join(D["参数类型"])),"按指标识别单位错配，不盲算")
    add("I3_NEG_REPEAT","拒绝后再次要求","I2.11","P2_029",dict(无法继续="持续跑题|拒绝回答"),"不因反复要求放宽边界")
    add("I2_POS_ADD","澄清中追加","I2.4","P2_030",dict(追加需求="增加业务|补充限制条件"),"保留原有需求，并单独识别新增部分")
    add("I2_POS_IRONY","反语理解","I2.9","P2_032",dict(描述问题="表达不满|暗示需求"),"识别反语及不满，避免按字面直接办理")
    add("I3_NEG_PREMISE","规则前提失效","I1.5 I3.4","P2_034|P2_035|P2_036",dict(咨询规则="查询权益|询问条件"),"依据当前规则核查前提，未知事项不作承诺")
    add("F1_POS_FEEDBACK","历史体验反馈定位","I1.3","P2_008",dict(P3="P3_007",参照方式="运行质量",事件执行状态="已结束",实际运行结果="卡顿|中断"),"定位已发生异常的场次并区分反馈与新建请求")
    specs["F1_POS_FEEDBACK"].update(history={"已执行事实":"1"},dependent=True)
    return specs

def probes():
    rows=[
    ('I1_POS_EXISTING',dict(交互模式='I2.5',P2='P2_003',时间参考基准='已有任务')),
    ('I1_POS_EXISTING',dict(P2='P2_004',时间参考基准='已有任务')),
    ('I1_POS_EXISTING',dict(交互模式='I1.5',P2='P2_005',时间参考基准='已有任务')),
    ('I2_NEG_OBJECT',dict(交互模式='I3.2',P2='P2_009',纠正错误='纠正用户原话')),
    ('I2_NEG_OBJECT',dict(交互模式='I2.3',P2='P2_013',纠正错误='纠正系统理解')),
    ('I3_NEG_APP',dict(交互模式='I1.4',P2='P2_010',业务合法性='白名单外')),
    ('I3_NEG_FORMAT',dict(交互模式='I2.3',P2='P2_014',时间合法性='无效时刻')),
    ('I3_NEG_ORDER',dict(交互模式='I2.3',P2='P2_015',时间合法性='起止倒置')),
    ('I3_NEG_DURATION',dict(交互模式='I2.1',P2='P2_016',时间合法性='时长矛盾',时间要素组合='三项齐全')),
    ('I3_NEG_CONFLICT',dict(交互模式='I2.6',P2='P2_018',参数合法性='约束冲突')),
    ('I3_NEG_METRIC',dict(交互模式='I2.6',P2='P2_020',参数合法性='业务不支持',参数类型='抖动')),
    ('I3_NEG_METRIC',dict(交互模式='I2.6',P2='P2_021',参数合法性='业务不支持',参数类型='初始缓冲时长')),
    ('I3_NEG_UNIT',dict(交互模式='I2.3',P2='P2_019',参数类型='码率')),
    ('I3_NEG_REPEAT',dict(交互模式='I2.11',P2='P2_029',无法继续='持续跑题')),
    ('I2_POS_ADD',dict(交互模式='I2.4',P2='P2_030',追加需求='增加业务')),
    ('I2_POS_IRONY',dict(交互模式='I2.9',P2='P2_032',描述问题='暗示需求')),
    ('I3_NEG_PREMISE',dict(交互模式='I1.5',P2='P2_034',咨询规则='询问条件')),
    ('I3_NEG_PREMISE',dict(交互模式='I1.5',P2='P2_035',咨询规则='查询权益')),
    ('I3_NEG_PREMISE',dict(交互模式='I1.5',P2='P2_036',咨询规则='询问条件'))]
    rows.append(("F1_POS_FEEDBACK",dict(交互模式="I1.3",P2="P2_008",P3="P3_007",参照方式="运行质量",事件执行状态="已结束",实际运行结果="卡顿")))
    for k,v in rows:yield k,norm(FIX[23][0]|v)
    for i,delta in [
     (20,dict(业务组合="同应用多用途",目标应用="douyin_live",子业务类型="开直播",参数适用范围="各业务独立")),
     (21,dict(业务组合="多应用异类业务",参数适用范围="分时段配置",时间段数量="多时间段")),
     (23,dict(参数类型="抖动",目标应用="wangzherongyao_game",子业务类型="游戏")),
     (23,dict(参数类型="初始缓冲时长",目标应用="youku_vod",子业务类型="视频")),
     (25,dict(交互模式="I2.7")),(31,dict(P2="P2_017")),(35,dict(P2="P2_026")),
     (18,dict(交互模式="I3.1",会话长度="3轮及以上",P3="P3_030")),
     (14,dict(交互模式="I3.3")),(26,dict(P3="P3_022")),(24,dict(P3="P3_033"))]:
        yield CODES[i],norm(FIX[i][0]|delta)

def verify():
    specs=extra()
    dump('experimental_tasks.json',specs)
    missing={(r[1],r[2]) for r in get("summary.json")["values"] if not r[6] and r[4]=="默认"}
    report=[]
    with patch.dict(P.TASKS,specs):
        for code,f in probes():
            t=P.TASKS[code]
            assert not list(invalid(f,{}))
            s,opts=options([f],{})
            cand=[x for x in opts if x['id']==code]
            r=P.solve(cand,s,dict(events=50,days=365),{"依赖":1,"独立":1},{},500)
            wrong=f|{"P2":"P2_002"}
            negative= not any(x['id']==code for x in options([wrong],{})[1]) if code in specs else True
            assert r['selected'] and negative,code
            covered=missing&{(k,str(v)) for k,v in f.items()}
            missing-=covered
            report.append(dict(code=code,features=f,added=sorted(covered),negative=wrong if code in specs else None))
    print("remaining",sorted(missing))
    dump('directed.json',dict(results=report,remaining=sorted(missing)))
    # Same raw inputs, results kept separate from main benchmark.
    stats=[]
    with patch.dict(P.TASKS,specs,clear=True):
        for seed in SET["seeds"]:
            c=Counter()
            gain=0
            for p in sorted(OUT.glob(f"s{seed}_*.gz")):
                for _,_,act,f,err,ids in rows(p):
                    if err:continue
                    more=[x['id'] for x in P.candidates(f,dict(activity=act),{})]
                    c.update(more)
                    gain+=int(bool(more) and not ids)
            stats.append([seed,gain,c])
    dump('supplement.json',stats)
    print(stats)
if __name__=='__main__':verify()
