"""Read-only audit of source workbooks. Names are the join keys."""
from run import D,CONFIG,RULES,ROOT,OUT,dump,CODES,TASKS,INDEX,R
import openpyxl
import hashlib
import math
import json
from pathlib import Path
from src.assessment_plan.factors import METRICS

def axis(k):
    if k in CONFIG["story"] or k in ("重复关系","历史范围","历史异常"):return "故事线"
    if k.startswith('P') or k=="参照方式":return "意图表达"
    if list(D).index("会话长度")<=list(D).index(k)<=list(D).index("交互模式"):return "交互过程"
    return "场景任务"

def inventory():
    checked=[]
    sources={}
    def book(name):
        p=next((ROOT/"因子表").glob(name+"*.xlsx"))
        sources[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
        w=openpyxl.load_workbook(p,read_only=True,data_only=True)
        tabs=[list(t.values)[1:] for t in w if t.title!="静态建模"]
        w.close()
        return tabs
    story,other=book("故事线")
    biz,variants,_=book("场景任务")
    actions,modes=book("交互过程")
    ex,=book("意图表达")
    notes=Path("D:/coding/notes/评测集构建.txt")
    aisf=Path("D:/coding/sharing/slides/storyline_methodology/minimal_eval_alignment_with_aisf.xlsx")
    for p in [notes,aisf]:
        if p.exists():sources[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
    if aisf.exists():
        sheet=openpyxl.load_workbook(aisf,read_only=True,data_only=True)
        entries=list(sheet.worksheets[0].values)[2:8]
        assert [r[1] for r in entries]==["M1","M2","M3","F1","F2","F3"]
        dump("aisf.json",{r[1]:r[4] for r in entries})
        sheet.close()
    annotations={
     "历史回溯距离":"示例离散化为0/1/5/20。其余非负整数不在分母内。",
     "有效重复次数":"保留原示例，补入三档规则门槛4/5/7，规划器另接受非负整数。",
     "干扰事件数量":"多次由3代表。","简称对应对象数":"两个以上由2代表。",
     "初始个人约定":"按单种约定逐个验证。并存多个约定未建模。",
     "业务类型":"由应用和用途推导。网页浏览暂无映射应用，业务边界保留。",
     "目标应用":"按代码字典中的应用ID连接。","子业务类型":"逐一核对应用支持的用途。",
     "修改需求":"将省略的动词补齐，拆开“对象或适用期限”。",
     "会话长度":"与交互模式联动，保留取值对排查轮数冲突。"}
    def add(tab,key,source,dest,note=""):
        if not note and source!=dest:note="检查差异"
        checked.append([tab,key,source,dest,note or "一致"])
    for tab,values in [("故事线",story),("场景任务",variants),("交互过程",actions)]:
        for _,k,v,*_ in values:
            dest='、'.join(map(str,D.get(k,[]))) or "按应用及用途推导"
            add(tab,k,v,dest,annotations.get(k,""))
    for cat,k,_,rule,*_ in other:
        add("构建说明",k,rule,CONFIG["parameters" if cat=="实例参数" else "constraints"][k],cat)
    for _,k,v,*_ in modes:add("交互模式",k,v,D["交互模式"][k])
    for slot,_,title,_,code,status in ex:
        add(slot,code,title,D[code[:2]][code],"待审核，隔离检查" if code in R else "")
        assert ("审核" in status)==(code in R)
    for row,key in zip(biz,["openlive","video","short_video","cloudgame","meeting","game","voip","voip","browsing","download"],strict=True):
        label=row[0]
        b=RULES["businesses"][key]
        apps=[]
        for a in RULES["app_catalog"].values():
            for s in a["sub_services"]:
                if a.get("sub_service_business_override",{}).get(s,a["business_id"])==key and (key!="voip" or label==s):
                    apps.append(a["cn"]+"（"+s+"）")
        req=b.get("required_kqi_by_sub_service",{}).get(label,b["required_kqi"])
        opt=[v for v in b["optional_kqi"] if v not in req]
        names={v:k.replace("初始缓冲时长","初始缓冲") for k,v in METRICS.items()}
        res=b["resolutions"] if "resolution" in req+opt else []
        cap=[p["max_resolution_by_business"].get(key) for p in RULES["packages"].values()]
        compare=['、'.join(apps) or "暂无对应应用",'、'.join(names[k] for k in req),'、'.join(names[k] for k in opt),
                 '、'.join(str(n)+'P' for n in res) or '不适用',' / '.join(str(n)+'P' for n in cap) if res else "不适用",
                 b["latency_ms_bounds"][-1],b["bitrate_max_kbps"] if 'bitrate_kbps' in req+opt else '不适用']
        add("业务白名单",label," · ".join(map(str,row[1:]))," · ".join(map(str,compare)),
            "游戏不开放码率，配置的底层上限不作为可选参数" if key=="game" else "")
    for k in D:
        if k not in {r[1] for r in checked} and not k.startswith('P') and k!='交互模式':
            add("补充条件",k,"表外",'、'.join(D[k]),axis(k)+"任务分支细化，需业务审核")
    assert not any(r[-1]=="检查差异" for r in checked),[r for r in checked if r[-1]=="检查差异"]
    dim=[]
    for a in ["故事线","场景任务","交互过程","意图表达","全部"]:
        keys=[k for k in D if a=="全部" or axis(k)==a]
        size=[len(D[k]) for k in keys]
        act=[len(set(D[k])-set(R)) for k in keys]
        dim.append([a,len(keys),sum(size),sum(act),str(math.prod(size)),str(math.prod(act))])
    dump("inventory.json",dict(checks=checked,dimension=dim,hashes=sources))
    print(len(checked),dim)
if __name__=="__main__":inventory()
