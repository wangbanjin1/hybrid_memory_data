import json
import statistics as st
import sys
from pathlib import Path

from experiment import P, labels, strategies
from routing import (
 OUT,
 N,
 apps,
 catalog,
 chain,
 derived,
 excluded,
 fixed,
 leaves,
 limits,
 meta,
 nodes,
 pkg,
 reserved,
 review,
 roots,
 rule_by_id,
 rules,
 service,
 support,
 tasks,
 tree,
)


def load(s):return json.loads((OUT/(s+'.json')).read_text(encoding='utf8'))
d=load('实验记录');pool=load('规划记录');extra=load('引导补充');cfg=load('因子路由与取值配置')
def summarize(a):return [round(x,3) for x in [st.mean(a),st.pstdev(a),min(a),max(a)]]
def scientific(n):return f'{int(n):.4g}'
def table(rows):return '\n'.join('| '+' | '.join(str(x).replace('|','或') for x in r)+' |' for r in [rows[0],['---']*len(rows[0]),*rows[1:]])
def chart(series):
 return [[k,b,*[round(st.mean(x[j] for x in d['轨迹'] if x[1]==k and x[2]==b),2) for j in range(10,16)]] for k in series for b in P['记录点']]
metrics2='叶子 二元 三元 交互 任务 路径'.split()
summary=chart(strategies)
strength=[['策略','预算','指标','均值％','总体标准差','最小％','最大％']]
for k in strategies:
 for b in P['记录点']:
  for j,m in enumerate(metrics2):
   strength.append([k,b,m,*summarize([x[j+10] for x in d['轨迹'] if x[1]==k and x[2]==b])])
a={};b={}
a['门槛实验']=[['高频门槛','周期门槛','对照条件','重复次数','历史条件数','高频达标','周期达标','候选次数',*d['敏感']],*d['参数']]
for root in roots:
 a[root['名称']]=[['构成要素','叶子','完整路径','取值类型','候选值或范围','依据','来源','依赖','选取路径','校验规则序号','计数','实例化','验证']]
 for i,w in meta.items():
  if root['id'] not in chain[i]:continue
  hit=cfg['路径见证'][str(i)]
  a[root['名称']].append([N(chain[i][1]),N(i),w['路径'],w['类型'],w['候选'],w['依据'],w['来源'],w['依赖'],w['选取'],w['校验'],w['计数'],w['实例化'],'有路径见证' if isinstance(hit,list) else hit])
a['目录绑定']=[['业务用途','可用应用','支持指标','套餐','支持画质档位']]+[[u,'、'.join(apps[k]['cn'] for k,v in catalog if v==u) or '无绑定','、'.join(support(u)),p['cn'],'、'.join(map(str,limits(u,kp))) or '不适用'] for u in service if u!='实时音视频通话' for kp,p in pkg.items()]
a['约束']=[['序号','输入','命中条件','目标','操作','说明']]+[
 [j,r['前项'],'、'.join(r['命中任一']),r['作用于'],r['操作'],r['说明']]
 for j,r in rule_by_id.items()]
tot={i for p in pool for i in p['tasks']};ext={i for p in extra for i in p['tasks']};zero=sum(not p['tasks'] for p in pool)
taskrows=[x+[sum(i in p['tasks'] for p in extra),'补充新增' if i in ext-tot else '自然命中' if i in tot else '尚未命中'] for i,x in enumerate(d['任务'])]
scales=['范围','结构签名','激活后签名','定性原数','静态剪枝后','离散展开前置','离散剪枝后','定性保留率％','离散保留率％']
def counts(rows):
 return [scales]+[x+[round(100*int(x[4])/int(x[3]),7) if int(x[3]) else '关闭',round(100*int(x[6])/int(x[5]),7) if int(x[5]) else '关闭'] for x in rows]
b['结论']=[['指标','实测','范围'],['完整树节点',len(nodes),'包含四个维度根节点'],['跨树规则',len(rules),'全部规则'],['静态页面叶子',len(meta)-len(review|fixed|derived.intersection(leaves)),'含预留项'],['完整树叶子',len(meta),'含预留、待审与派生'],['实验叶子分母',d['分母'][0][1],'不计停用项，含派生结果'],['待审',len(review),'不参与正式路由'],['自然规划',len(pool),'五组独立种子，含结构化负例'],['自然任务',len(tot),'分母为全部六十五项'],['含引导补充',len(tot|ext),'独立补充流，仅保留对本组有新增的记录'],['无候选',zero,'主池记录'],['多候选',sum(len(p['tasks'])>1 for p in pool),'同一规划支持多项任务']]
b['联合空间']=counts(d['空间']);b['分支规模']=counts(d['子树'])
b['约束消融']=[['序号','操作','规则','触发或改写','移除后结果变化','多规则交叠','释放的叶子种类','改写实例']]+d['消融']
b['策略汇总']=strength
b['增长曲线']=[['种子','策略','预算',*metrics2,'新增任务',*[x+'％' for x in metrics2]]]+d['轨迹']
b['首次达到八成']=[['种子','策略',*metrics2[:5]]]+d['首次']
b['分母']=[['种子',*metrics2]]+d['分母']
b['任务覆盖']=[['任务','类别','极性','自然次数',*map(str,P['随机种子']),'主要缺口','条件','补充次数','结论']]+taskrows
b['任务补充']=[['种子','首批命中','池内补充条数','池内最终','选择行','独立流加入后','新增种类']]+d['补充']
b['正交与冗余']=[['种子','规划数','无任务','首轮叶集重复','业务投影重复','候选集合重复','原有后消失叶']]+d['冗余']
b['异常与澄清']=[['种子','行号','保留原因','候选数']]+d['异常']
b['规则参数']=a['门槛实验']
group=[['类别','任务数','自然命中','补充后','候选次数']]
for col in [1,2]:
 for k in dict.fromkeys(r[col] for r in taskrows):
  ids={i for i,x in enumerate(taskrows) if x[col]==k}
  group.append([k,len(ids),len(ids&tot),len(ids&(tot|ext)),sum(taskrows[i][3] for i in ids)])
b['分组']=group
control=load('完整遍历对照')
b['小空间全枚举']=[['种子','策略','规划数','单值','二元','三元','单值总数','二元总数','三元总数','单值％','二元％','三元％','完整％','单值八成','二元八成','三元八成']]+control['统计']
b['目录配对']=[['应用','用途','有序对','交换去重','套餐内共享分辨率组合']]+control['绑定']
b['逐项加入']=[['序号','说明','单独改写','首次改写','前序已改','独有改写']]+control['独立作用']
b['约束交叠']=[['规则一','规则二','同一规划被两者改写']]+control['重复作用']
b['未覆盖与停用']=[['路径','状态','建议']]+[[w['路径'],w['计数'] if i in excluded else '映射待完善',w['实例化']] for i,w in meta.items() if i in excluded or w['类型']=='待细分' or '待配置' in w['候选'] or not w['权重']]
b['主池逐条']=[['种子','记录','匹配任务数','交互路径','激活叶数']]+[[p['seed'],p['index'],len(p['tasks']),tree['交互路径'][p['mode']][0],len(p['z'])] for p in pool]
b['小空间统计']=[['策略','预算','三元均值％','标准差','最小％','最大％']]+[[k,n,*summarize([x[11] for x in control['统计'] if x[1]==k and x[2]==n])] for k in strategies for n in (16,32,64,128,256,3072)]
def report():
 n=len(pool)
 allrow=d['空间'][-1]
 best=max([x for x in summary if x[1]==128],key=lambda r:r[6])
 lines=[['策略','叶子％','二元％','三元％','交互％','任务％','路径％']]+[[x[0],*x[2:]] for x in summary if x[1]==128]
 small=[['维度','定性原数','静态约束后','离散代表展开后']]+[[r[0],*[scientific(r[t]) for t in (3,4,6)]] for r in d['空间'][:4]+[allrow]]
 result=f"""# 联接智能体 · 因子组合实验

五组共 {n:,} 条自然规划，候选任务覆盖 **{len(tot)}/{len(tasks)}**。从独立随机流中保留 {len(extra)} 条对各自种子有新增的规划，合并后 **{len(tot|ext)}/{len(tasks)}**。自然流里 {zero} 条没有候选，{sum(len(x['tasks'])>1 for x in pool)} 条有多个候选。这里只核查规划条件，不生成证据，不代表模型能力或最终样本通过率。

## 一　路由与具体取值

四个维度为故事线、场景任务、交互过程、意图表达。完整树有 {len(nodes)} 个节点、{len(meta)} 个叶子、{len(rules)} 条规则。页面展示 {len(meta)-len(review|fixed|derived.intersection(leaves))} 个叶子，含 {len(reserved)} 个预留项。实验排除 {len(fixed)} 个固定初态、{len(review)} 个待审项和 {len(reserved)} 个预留项，分母为 {len(meta)-len(excluded)}。{sum(isinstance(v,list) for v in cfg['路径见证'].values())} 个叶子有结构路径见证，{len(derived.intersection(leaves))} 个为派生校验。路径可达不保证可生成。静态页面将初始状态固定为空，并隐藏待审与派生项，不能直接用页面叶子数作为实验分母。

场景任务由业务与应用、时间、任务/工具参数、业务约束组成。仅意图生成体验保障进入当前业务规划，算网助端(toC)、端网意图节能、网内意图仅预览。业务目录有 {len(tree['业务目录'])} 类业务，看直播沿用视频指标，单列为用途。网页浏览暂无应用绑定。详见取值表。业务白名单与应用不匹配、超套餐、引用无依据分别保留为识别、协商和澄清条件。

**门槛与历史分离。** 高频试验值为 {P['高频门槛']}，周期试验值为 {P['周期门槛']}，来自实验参数，可单独修改。周期两侧的试验值用于敏感性分析。生产高频门槛按短、中、长分别为 4、5、7，周期为 4。原档位映射为 3、4、5，保留作旧值对照。对同一批中活跃历史条件，固定重复次数横向变门槛，再固定门槛纵向改变次数。下表最后一列是六项敏感任务的条件匹配次数，重复命中可累计。其余字段锁定，未重建历史。

{table([['高频门槛','周期门槛','重复次数','历史条件','匹配次数']]+[[x[0],x[1],x[3],x[4],x[7]] for x in d['参数'] if x[2]=='固定历史'])}

## 二　空间规模

{table(small)}

上表用科学计数法保留四位有效数字，完整整数见工作簿。每棵树只展开一个单位，交互轮数为标签。组合节点相乘，互斥分支相加，多选用子集大小的系数求和。结构签名只记录非叶节点，激活后可新增“关闭”签名，所以签名数可能上升。定性层不重复计派生、停用项。离散层只将按周的 127 个非空日期集、目录中匹配的应用、三种时间单位作为额外重数。其他字段取一个代表，不把连续值、未配置时长或语料当作有限全集。

静态剪枝按空历史、来源与场次、偏好变更、业务角色、时段、指标及情绪互斥等局部规则消元。孤立子树假设外部条件成立。联合表按维度乘积计算，尚未扣除逐轮状态、目录绑定失败或跨维度限制。全量合法历史与多轮路径无固定上限，因此没有唯一有限数字。没有把抽样比例外推到这些大整数。

### 可完整遍历的对照空间

固定每种属性只取一次，选择{'、'.join(control['轴'])}。执行只分阶段，周期包括无规律，不再向下展开。只约束证据来源与位置线索，不要求周期和执行属于同一历史事件。共 {control['理论']} 条，来源与位置不符排除 {control['理论']-control['合法']} 条，合法 {control['合法']} 条，有效率 66.67%。全枚举得到 24 种单值、245 对、1,390 种三元组。每种策略逐个访问每条路径，贪心前 256 条每次抽 32 条比增量，此后打乱剩余路径。下表是 128 条预算的三元覆盖统计。完整路径均只覆盖 4.17%。

{table([b['小空间统计'][0]]+[r for r in b['小空间统计'][1:] if r[1]==128])}

另对 {len(catalog)} 对应用用途绑定做有序配对。共享分辨率计数为每个业务对逐套餐取共同画质档位后求和。业务顺序承担优先级时不能做交换去重。

{table(b['目录配对'])}

## 三　约束与反例

以自然流每条原始规划为对照，逐规则记录变化，再关闭一项后重算。下表统计发生结构变化的规划条数。多条规则可能改写同一条，不能相加求净排除数。校验或状态规则只标注，不删规划。因移除规则会改变后续激活，表中变化量不能解释为独立因果效应。

{table([['作用目标','移除后变化','与其他改写重合']]+[
 [rule_by_id[r[0]]['作用于'].split(' / ')[-1],r[4],r[5]]
 for r in sorted(d['消融'],key=lambda x:-x[4])[:7]])}

独立施加各条规则时，{control['至少一次改写']} 条至少有一次改写。原始全开树同时包含不适用的分支，不能将改写率当作业务拒绝率。工作簿另给出逐项加入、两两交叠及各规则独有改写条数。

## 四　正交性与冗余

{table(b['正交与冗余'])}

同一应用可以对应多个用途，受目录限制，不宜自由相乘。工作日与浮动幅度可独立；偏好迁移只允许长期。修改需求至少改变一项。偏好变化和固定周期按具体轨迹与粒度取值。业务投影按应用、用途、时段序号、指标、时间跨度及交互模式归并，候选集合只比较非空结果，两者均不自动删样。

## 五　策略对比

五组在各自同一规划池取前 128 条。下表为五次比例的算术平均值，表格另列总体标准差和极值。单值、两两、三因子和缺口策略每步随机检查最多 18 条候选并取增量最大者，分层按交互路径轮转。池内全遍历按原顺序访问全部记录，前缀单独对比。不能将其解释为遍历全局合法空间。

{table(lines)}

二元和三元投影取历史范围、周期、干扰、偏好变化、证据来源、执行状态、业务数量、时段数、会话长度与诉求主干，关闭是单独的状态。分母为同种子全池实际出现的不同投影，叶子为{d['分母'][0][1]}（含派生），交互为21条原路径，任务为65，完整路径为池中不同主记录叶集。规划采用交互路径分层和随机递归选值，非均匀抽样。高阶覆盖数不可直接跨池比较。

## 六　任务条件

{table(group)}

调用原规划器匹配谓词和证据需求函数，并核对历史、经验方法及允许交互路径。留出与常规分开标识，未执行容量分配。多选转旧单值字段按固定顺序取代表，存在漏判可能。逐项失败条件列为各项独立不满足次数，可重叠。自然流不命中不证明不可达。程序经验要求特定历史方法、适用场景、请求和交互同时成立，应优先扩大这些分支的独立候选流。未覆盖任务如下。

{'、'.join(labels[i] for i in range(len(tasks)) if i not in tot|ext)}

## 七　增长与建议

{table([['种子','首128条','池内补充条数','池内最终','独立流加入后']]+[[x[0],x[1],x[2],x[3],x[5]] for x in d['补充']])}

128 条时任务均值最高的是{best[0]}（{best[6]}%）。有限八属性对照建议优先三元或缺口采样，再全枚举核对遗漏。任务覆盖按主池另算，建议每组先用128条做快速回归，再比较256、512和768条的新增任务。池内贪心补充只改变访问顺序，独立流另试每组{P['补充尝试']}次，未使用任务专用样例。叶子增长放缓后，优先查未命中的联合前提，不据此确定正式题量。

本次只存储索引、离散条件、状态摘要和规则结果。事件、业务和交互分别保留代表性重复绑定，不构造实际对话或单据。精确的任意长度时序、全业务联合合法总数及模型评测均不在实测结论内。
"""
 (OUT/'因子组合实验报告.md').write_text(result,'utf8')
report()
print(b['结论'],group)

def excel():
 import subprocess
 import tempfile
 import xml.etree.ElementTree as ET
 import zipfile

 import openpyxl
 exe=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
 books={'因子路由与取值总表':a,'因子组合实验总表':b}
 with tempfile.TemporaryDirectory() as tmp:
  subprocess.run([str(exe if exe.exists() else 'node'),str(OUT/'tables.mjs')],input=json.dumps(books,ensure_ascii=False).encode(),cwd=tmp,check=True)
  for name,wb in books.items():
   f=Path(tmp)/(name+'.xlsx')
   w=openpyxl.load_workbook(f,read_only=True)
   assert w.sheetnames==list(wb)
   for sh in w:
    ar=list(sh.values)[1:]
    for row,expected in zip(ar,wb[sh.title],strict=True):
     assert list(row)==expected,(sh.title,row,expected)
   w.close()
   with zipfile.ZipFile(f) as archive:
    for z in archive.namelist():
     if z.startswith('xl/worksheets/sheet') and z.endswith('.xml'):
      root=ET.fromstring(archive.read(z));assert not root.findall('.//{*}c[@t="e"]')
      tags=[e.tag.split('}')[-1] for e in root]
      assert all(tags.count(t)<=1 for t in ('printOptions','pageMargins','pageSetup','drawing'))
      assert all(len(v.findall('{*}pane'))<=1 for v in root.findall('.//{*}sheetView'))
   (OUT/f.name).write_bytes(f.read_bytes())
if '--xlsx' in sys.argv:excel()

payload=dict(denominator=len(meta)-len(excluded),nodes=nodes,seeds=P['随机种子'],meta=meta,rules=rules,pool=[[p['z'],p['tasks'],p['hits'],p['seed']] for p in pool],tasks=labels,space=d['空间'],summary=summary,methods=strategies,metrics=metrics2,budgets=P['记录点'],param=d['参数'],sensitive=d['敏感'],missing=[[r[0],r[-4]] for r in taskrows if r[-1]=='尚未命中'])
(OUT/'因子组合实验全景图.html').write_text((OUT/'dashboard.tpl').read_text('utf-8-sig').replace('INJECT',json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')),'utf8')

