"""只处理结构化条件。维度按事件、业务、轮次重复绑定。"""
from pathlib import Path
import json,itertools as it,math,sys,random,collections
OUT=Path(__file__).resolve().parent
ROOT=OUT.parent
sys.path.insert(0,str(ROOT))
from src.assessment_plan import planner
def read(x):return json.loads((ROOT/x).read_text('utf-8-sig'))
def save(x,obj): (OUT/x).write_text(json.dumps(obj,ensure_ascii=False,indent=1),'utf8')
tree=read('因子树/因子树.json')
roots=tree['维度'];rules=tree['约束']
tasks=read('configs/assessment_plan/tasks.json')
config=read('configs/assessment_plan/factors.json')
domain=config['domains']
biz=read('configs/default.json')['business_rules']
apps=biz['app_catalog'];svc=biz['businesses'];pkg=biz['packages']
bands=read('configs/assessment_plan/tier_value_mapping.json')['qualitative_tiers']
acts=['short','medium','long']
nodes=[];by={};paths={}
def index(n,par=-1):
 i=len(nodes);nodes.append(n);paths[n['路径']]=i;by.setdefault(n['名称'],i)
 n.update(id=i,父=par)
 n['子']=[index(c,i) for c in n.pop('子项')]
 return i
for r in roots:index(r)
N=lambda i:nodes[i]['名称']
kids=lambda i:nodes[i]['子']
leaves=[n['id'] for n in nodes if not n['子']]
def lineage(i):
 a=[]
 while i>=0:a.append(i);i=nodes[i]['父']
 return a[::-1]
chain=list(map(lineage,range(len(nodes))))
def under(i,s):return by[s] in chain[i]
def scope(i):return set(desc[i])
desc=[{j for j,c in enumerate(chain) if i in c} for i in range(len(nodes))]
review={i for i in leaves if nodes[i].get('状态')=='待审核'}
reserved={i for i in leaves if nodes[i].get('状态')=='预留扩展'}
fixed=desc[by['初始状态']] & set(leaves)
inactive=review|reserved
excluded=inactive|fixed
derived={i for i,c in enumerate(chain) if any(nodes[j].get('角色') for j in c)}
names=[n['名称'] for n in nodes]
def at(p,v):
 return next(i for i in kids(by[p]) if N(i)==v)
def mid(i):return N(chain[i][-2])
def dictvals(f):return {k:v for k,v in f.items() if k!='note'}
metrics=dict(zip('分辨率 码率 往返时延 丢包率 卡顿率 抖动 初始缓冲时长'.split(),'resolution bitrate_kbps rtt_ms loss_ratio stall_ratio jitter_ms buffer_ms'.split()))
service={v['cn']:k for k,v in svc.items()}|{'看直播':'video','视频通话':'voip','语音通话':'voip'}
catalog=[(k,u) for k,a in apps.items() for u in a['sub_services']]
def limits(u,p):
 if u=='语音通话':return []
 k=service[u];b=svc[k];cap=pkg[p]['max_resolution_by_business'].get(k)
 return [v for v in b.get('resolutions',[]) if cap is not None and v<=cap]
def required_kqi_cn(u):
 b=svc[service[u]];req=b.get('required_kqi_by_sub_service',{}).get(u,b['required_kqi'])
 return [k for k,v in metrics.items() if v in req and not (u=='语音通话' and v=='resolution')]
def optional_kqi_cn(u):
 b=svc[service[u]];req=set(b.get('required_kqi_by_sub_service',{}).get(u,b['required_kqi']))
 return [k for k,v in metrics.items() if v in b['optional_kqi'] and v not in req and not (u=='语音通话' and v=='resolution')]
def support(u):
 return required_kqi_cn(u)+optional_kqi_cn(u)
def tiers(i):
 k=mid(i);v=N(i)
 if v=='无干扰':k='干扰事件数量'
 if k=='干扰事件数量' and v!='无干扰':v+='干扰'
 return bands.get(k,{}).get('tiers',{}).get(v)
def describe(i):
 n=nodes[i];v=N(i);p=mid(i);d,e=map(N,chain[i][:2]);a=tiers(i)
 kind='定性枚举';val=v;src='因子树及原表';how='按当前对象记录所选类别';weight=1
 if i in fixed:kind='固定初态';how='初始记忆为空，不参与选择'
 elif i in derived:kind='派生校验';how='由字段比较结果回填，不重复选择'
 elif a:
  kind='数值档位';src='档位映射及任务门槛';val=a.get('minutes') or '、'.join(z+str(a[k]) for k,z in zip(acts,'短中长'));how='按活跃档读取代表值，按任务门槛另行判定'
  if p=='有效重复次数' and v=='刚达门槛':val+='。高频改用短4、中5、长7，周期均为4'
 elif v=='周':kind='日历集合';val='周一至周日的非空子集，共127种';weight=127;how='选择一个或多个星期，再对齐日历'
 elif v=='月':kind='待细分';val='月内日期、月末处理待配置';how='需指定缺日时跳过还是顺延'
 elif p=='业务类型':
  kind='业务目录';src='默认配置 · 应用目录';opts=[apps[k]['cn'] for k,u in catalog if u==v];weight=len(opts)
  val='、'.join(opts) or '无应用绑定，保留异常分支';how='限定子业务，再与应用白名单取交集'
 elif p=='指标覆盖档位':
  kind='指标范围';src='业务指标与套餐配置';how='按所选业务类型的必选/可选目录自动展开具体物理指标与离散/连续形态'
  val='按业务目录自动绑定（会议/直播含离散分辨率+连续时延，游戏/传输仅连续指标）'
 elif v=='等价单位换算':kind='单位映射';val='秒、分钟、小时';weight=3;how='先转秒，倍率依次为一、六十、三千六百，时长不变'
 elif d=='意图表达':kind='语言素材';val=n['示例'];src='原表达表例句或类别';how='只保留素材索引，不生成话语'
 elif v in ['历史实测值','历史申请值','历史事件','当前配置','已有任务'] or e in ['初始状态','事件关系']:kind='历史状态';how='按场次或适用范围索引，缺证据则保留未决状态'
 elif e in ['单轮交互行为','交互轮数','状态演进']:kind='状态转移';how='按顺序应用变化，保留未修改字段'
 elif p in ['时间跨度','时间调整方式','参数调整方式','运算','时间要素组合','参数边界','参数约束形式','时间段数量','保障周期','重复保障']:kind='待细分';how='保留关系，时刻、步长及重复上限待配置'
 elif p in ['目标应用','子业务类型','业务数量','应用关系','用途关系']:kind='业务目录';src='业务目录及任务关系';how='按应用与用途的相等关系筛选候选对'
 ids=[j+1 for j,r in enumerate(rules) if paths[r['作用于']] in chain[i] or paths[r['前项']] in chain[i]]
 return dict(路径=n['路径'],类型=kind,候选=val,依据=n['依据'],来源=src,依赖='；'.join(dict.fromkeys(nodes[j]['条件'] for j in chain[i][1:])),选取=' → '.join(nodes[j]['类型'] for j in chain[i][:-1]),规则=ids,校验='、'.join(str(j) for j in ids) or '父项激活且满足选取上下限',计数='固定为空' if i in fixed else '待审停用' if i in review else '预留扩展' if i in reserved else '派生不计' if i in derived else '参与',实例化=how,权重=weight)
meta={i:describe(i) for i in leaves}
empty={i for i in range(len(nodes)) if kids(i) and (desc[i]&set(leaves))<=excluded}
# 选择修改必须至少改变一项，关闭空子集重复路径
nodes[by['修改需求']]['下限']=1
def count(i,m=1):
 n=nodes[i]
 if i in excluded or i in derived or i in empty:return 0
 if not kids(i):return meta[i]['权重'] if m==2 else 1
 a=[count(j,m) for j in kids(i) if j not in excluded|derived|empty]
 if n['类型']=='组合':return math.prod(a)
 if m==0:
  a=[count(j,0) for j in kids(i) if kids(j) and j not in derived|empty]
  if any(not kids(j) and j not in excluded for j in kids(i)) and n['下限'] and n["类型"]!="多选":a.append(1)
  if not a:return 1
  if n["类型"]=="多选":return 2**len(a)
 dp=[1]
 for w in a:dp=[x+y*w for x,y in zip(dp+[0],[0]+dp)]
 return sum(dp[n['下限']:n['上限']+1])
def enumerate_small(i):
 n=nodes[i]
 if not kids(i):yield (i,);return
 a=[j for j in kids(i) if j not in excluded|derived|empty]
 for k in ([len(a)] if n['类型']=='组合' else range(n['下限'],min(n['上限'],len(a))+1)):
  for combo in it.combinations(a,k):
   for row in it.product(*(enumerate_small(j) for j in combo)):yield sum(row,())
# 路由时支持指定任意多个祖先或叶子，冲突显式报错
def route(i,rng,force=frozenset()):
 n=nodes[i]
 if i in excluded or i in derived:raise ValueError(n['路径'])
 if not kids(i):return {i}
 a=[j for j in kids(i) if j not in derived and j not in excluded and j not in empty]
 must=[j for j in a if force & desc[j]]
 if n['类型']!='组合':
  lo=max(n['下限'],len(must));hi=min(len(a),n['上限'])
  if lo>hi:raise ValueError(n['路径'])
  k=rng.randint(lo,hi)
  a=must+rng.sample([j for j in a if j not in must],k-len(must))
 return set().union(*(route(j,rng,force) for j in a))
PLACEHOLDER_DOMAINS=('算网助端(toC)','端网意图节能','网内意图')
def vals(z):return {N(j) for i in z for j in chain[i]}
def field(z,s,default=None):return next((N(j) for j in kids(by[s]) if z & desc[j]),default)
def reset(z,s,v=None):
 z.difference_update(desc[by[s]])
 if v is not None:z.add(at(s,v))
def apply(z,skip=0,only=None):
 z=z.copy();v=vals(z);flags=set();trace=set()
 def drop(j,k,test=True,repl=None):
  if not test:return
  trace.add(j)
  if j==skip or only not in (None,j):return
  b=z&desc[by[k]];reset(z,k,repl)
  if b!=z&desc[by[k]]:flags.add(j)
 cold='空白' in v
 for j,k in enumerate('事件关系 历史事件与证据 状态演进 背景事件分布 历史回溯距离 目标时段覆盖'.split(),1):drop(j,k,cold)
 drop(7,'初始状态',cold)
 drop(39,'记忆需求形态',cold,'无需记忆')
 placeholder_dom=field(z,'业务与应用') in PLACEHOLDER_DOMAINS
 if placeholder_dom:
  drop(49,'记忆需求形态',True,'无需记忆')
  drop(49,'任务/工具参数',field(z,'任务/工具参数')!='未指定参数','未指定参数')
  drop(49,'业务数量','同大场景多业务' in vals(z),'单业务')
 cross_scene='跨大场景多业务' in vals(z)
 drop(50,'记忆需求形态',cross_scene,'无需记忆')
 v=vals(z)
 if cold and field(z,'是否引用外部或历史信息')!='是':
  if field(z,'时间参考基准')=='历史事件':reset(z,'时间参考基准','当前时刻')
  if field(z,'参数参考基准') in ('历史申请值','历史实测值'):reset(z,'参数参考基准','当前配置值')
 drop(8,'跨源事件关联','对话与单据' not in v)
 src=field(z,'事件证据来源')
 if src in ['仅对话','仅单据']:
  allowed='仅场所名' if src=='仅对话' else '仅基站'
  drop(9,'场所识别线索',field(z,'场所识别线索') not in ['无',allowed],'无')
 drop(38,'历史输入形态',src=='仅单据')
 drop(10,'支线后续变化','存在支线' not in v)
 drop(40,'场景任务关联','仅主线' in v)
 drop(41,'重复关系','零次' in v)
 drop(42,'处理反馈','仅咨询' in v)
 drop(43,'多意图归属清晰度','单业务' in v)
 if field(z,'网络状态是否已核实')=='否':
  drop(44,'是否资源不足');drop(44,'是否覆盖不稳')
 if field(z,'是否有反馈')=='否':
  drop(45,'能否归因到该方法');drop(45,'是否明确有效')
 if field(z,'能否归因到该方法')=='否':
  drop(46,'是否明确有效')
 qty=field(z,'记忆需求数量')
 mtype=field(z,'记忆类型组合')
 if qty=='单条记忆（1条）' and mtype not in (None,'仅情景记忆','仅语义记忆','仅程序记忆'):
  repl={'情景与语义':'仅情景记忆','语义与程序':'仅语义记忆','情景与程序':'仅程序记忆'}.get(mtype,'仅情景记忆')
  drop(51,'记忆类型组合',True,repl)
 elif qty=='双条记忆（2条）' and mtype=='三类记忆协同':
  drop(52,'记忆类型组合',True,'情景与语义')
 if field(z,'记忆类型组合') in ('仅情景记忆','仅语义记忆','仅程序记忆') or field(z,'记忆需求数量') in ('单条记忆（1条）','双条记忆（2条）'):
  drop(53,'召回配比要求')
 if v&{'逐步迁移','逐渐弃用'}:drop(11,'变更期限',True,'长期')
 if '多业务' not in v:
  drop(12,'业务×参数')
  for k in ['业务类别','业务执行关系','业务优先级','业务×时间','业务×资源','业务×时间×参数']:drop(35,k)
 if '多时间段' not in v:
  drop(13,'时间×参数')
  for k in ['时间段关系','业务×时间×参数']:drop(36,k)
 if '重复保障' not in v:drop(37,'周期例外')
 u_biz=field(z,'业务类型')
 spec_param='已指定参数' in v
 kqi_now=units(z,u_biz) if spec_param and u_biz else []
 drop(17,'多指标关系',spec_param and len(kqi_now)<2)
 drop(27,'观察窗口','限期' not in vals(z))
 drop(29,'历史异常','曾经生效' not in v)
 drop(25,'会议用途','会议' not in v)
 drop(30,'直播角色',not v&{'开直播','看直播','视频通话'})
 if only in (None,30) and skip!=30 and '直播角色' in vals(z):
  u=field(z,'业务类型');role=field(z,'直播角色')
  if role not in {'开直播':['开播','上麦'],'看直播':['观看'],'视频通话':['对词']}[u]:drop(30,'直播角色',True,{'开直播':'开播','看直播':'观看','视频通话':'对词'}[u])
 if not spec_param:
  for k in ['业务×参数','时间×参数','业务×时间×参数']:drop(32,k)
 if spec_param and '分辨率' not in kqi_now:drop(32,'降级容忍度');drop(32,'降档例外')
 if '仅咨询' in v:drop(33,'配置选择方式')
 emo=sorted(z&{by[x] for x in ['显式负面情绪','显式正面情绪','中性无情绪色彩']})
 if len(emo)>1 and skip!=23 and only in (None,23):z.difference_update(emo[1:]);flags.add(23);trace.add(23)
 return z,flags,trace

# 以下取值属于实验规则，不能写回生产配置
base={k:planner.thresholds({'activity':k}) for k in acts}
def policies():
 return json.loads((OUT/'实验参数.json').read_text('utf-8-sig'))
def relative(n):
 if type(n)!=int or n<2:raise ValueError('门槛至少为二')
 return {'零次':0,**({'偶发':1} if n>2 else {}),'临界未达':n-1,'刚达':n,'刚超过':n+1}
def periods():return [x for k in range(1,8) for x in it.combinations(range(1,8),k)]
def full(r,force=()):
 return set.union(*(route(d['id'],r,set(force)) for d in roots))
def business(z,app,u,pack,res=None,invalid=False):
 bad='白名单外' if app not in apps else '应用与用途不匹配' if (app,u) not in catalog else '白名单内'
 p='约束冲突' if invalid else '合法'
 if res and res not in limits(u,pack):p='套餐超限' if res in svc[service[u]].get('resolutions',[]) else '业务不支持'
 return bad,p
def timing(start,end,dur=None):
 if not (0<=start<1440 and end>=0):return '无效时刻'
 if end<=start:return '起止倒置'
 if dur!=None and dur!=end-start:return '时长矛盾'
 return '有效'
def transition(state,op,key='',value=None):
 s=state.copy()
 if op in ['撤销需求','无法继续']:s.pop(key,None);s['进度']='撤销' if op=='撤销需求' else '未决'
 elif op in ['反问','切换话题']:s['进度']='暂存'
 elif op in ['修改需求','纠正错误','补充信息','选择候选','协商方案','提出需求','追加需求']:
  s[key]=value;s['进度']='更新'
 return s
def derive(z,f):
 v=vals(z);a=set();marks=[]
 def tag(j,m=''):
  a.add(j)
  if m:marks.append(m)
 if f['时间合法性']!='有效':tag(14,'时间异常')
 if f['业务合法性']!='白名单内':tag(15,'目录异常')
 if f['参数合法性']!='合法':tag(16,f['参数合法性'])
 for j,s in enumerate(['修改需求 纠正错误','撤销需求 无法继续','反问 切换话题','补充信息 选择候选 协商方案'],18):
  if v.intersection(s.split()):tag(j)
 if '参照方式' in v and v&{'空白','多义冲突'}:tag(22,'无依据或歧义，保留澄清')
 if v&{'时间错误','参数错误','对象错误'} or field(z,'是否时间错误')=='是' or field(z,'是否参数错误')=='是' or field(z,'是否对象错误')=='是':tag(24,'话语错误独立校验')
 if '处理经验变更' in v and field(z,'处理经验变更')!='保持':tag(26,'需早期方法')
 if '并列提出需求' in v:tag(28,'逐项核对并发区间')
 if '多业务' in v:tag(34)
 if field(z,'单独问候')=='是' or field(z,'单独告别')=='是' or field(z,'通用域外请求')=='是':tag(31,'不办理业务')
 if field(z,'记忆需求形态')=='需要记忆':tag(47,'按记忆数量与类型组合核验历史依据')
 if field(z,'召回配比要求')=='要求各类数量配比均衡':tag(48,'核验各类召回数量配比均衡')
 return a,marks
modes=list(domain['交互模式'])
exp={v.replace('MOS','主观体验评分'):k for s in ['P1','P2','P3','P4','P5'] for k,v in domain[s].items() if v!='无'}
def encoded(z,j):
 k='P'+str(j)
 if j==2:
  if field(z,'核心操作') in ('新建','修改','撤销','查询') and field(z,'是否仅咨询不办理')!='是' and field(z,'是否附带执行前提条件')!='是' and field(z,'是否要求保留已有任务')!='是' and field(z,'是否套餐冲突')!='是' and field(z,'同时表达互不依赖的多个任务')!='是' and field(z,'只陈述异常与紧迫任务而无指令')!='是':
   return {'新建':'P2_002','修改':'P2_003','撤销':'P2_004','查询':'P2_005'}[field(z,'核心操作')]
  for name,code in [('是否要求保留已有任务','P2_001'),('只陈述异常与紧迫任务而无指令','P2_008'),('是否套餐冲突','P2_023'),('单独问候','P2_025'),('单独告别','P2_026'),('通用域外请求','P2_027'),('纯生活吐槽','P2_028'),('相邻业务越界','P2_033'),('同时表达互不依赖的多个任务','P2_037'),('是否仅咨询不办理','P2_006'),('是否附带执行前提条件','P2_007')]:
   if field(z,name)=='是':return code
  op_map={'新建':'P2_002','修改':'P2_003','撤销':'P2_004','查询':'P2_005'}
  op=field(z,'核心操作')
  return op_map.get(op,'P2_000')
 if j==3:
  refs={N(x) for x in z if x in desc[by['参照方式']]}
  if '运行质量' in refs and field(z,'是否引用外部或历史信息')=='是':return 'P3_012'
  if field(z,'是否引用外部或历史信息')=='是':return 'P3_005'
  if field(z,'是否提及体验要求')=='否':return 'P3_027'
  if field(z,'是否提及活动')=='是' and field(z,'是否提及应用')=='否':return 'P3_019'
  if field(z,'是否给出数值或档位')=='是':return 'P3_002'
  return 'P3_001'
 opts=[exp[N(i)] for i in sorted(z) if exp.get(N(i),'').startswith(k)]
 return opts[0] if opts else k+'_000'
def units(z,u=None):
 v=vals(z)
 if '已指定参数' not in v or not u:return []
 cov=field(z,'指标覆盖档位')
 if cov=='仅核心必选指标':return required_kqi_cn(u)
 if cov=='仅可选扩展指标':return optional_kqi_cn(u) or required_kqi_cn(u)
 return support(u)
def pair(u,k,z):
 v=vals(z)
 if '同应用多用途' in v:return [(b,w) for b,w in catalog if b==k and w!=u]
 if '多应用同用途' in v:return [(b,w) for b,w in catalog if b!=k and w==u]
 if '多应用不同用途' in v:return [(b,w) for b,w in catalog if b!=k and w!=u]
 return [(b,w) for b,w in catalog if b==k and w==u]
def plan(r,idx,*,guide=None,sampler=None):
 sample=route if sampler is None else sampler
 mode=modes[idx%len(modes)];mi=idx%21;act=r.choice(acts);lim=base[act]
 # 只按交互路径和输入语义分层，不看任务谓词
 forces=set()
 def pick(k,vs):forces.add(at(k,r.choice(vs.split())))
 if mi in [1,11]:forces.add(by['多业务'])
 if mi in [2,6,14,18]:forces.add(by['已有'])
 if mi in [2,18]:forces.add(at('是否引用外部或历史信息','是'))
 if mi==4:forces.add(at(r.choice(['是否仅咨询不办理','是否附带执行前提条件']),'是'))
 if mi==3:forces.add(at(r.choice(['单独问候','通用域外请求','单独告别']),'是'))
 if mi==13:forces.add(at('只陈述异常与紧迫任务而无指令','是'))
 if mi not in (3,4,13,15) and r.random()<.68:forces.add(at('核心操作',r.choice(['新建','修改','查询'])))
 if mi in (0,1,8) and r.random()<.7:forces.add(at('是否给出数值或档位','是'))
 if mi==5:forces.add(at('是否提及体验要求','否'))
 selected=forces if guide is None else guide
 z=full(r,selected) if sampler is None else set.union(*(sample(d['id'],r,selected) for d in roots))
 if field(z,'核心操作') in ('新建','修改','撤销','查询') and mi!=3:
  for _bn in ('单独问候','单独告别','通用域外请求','纯生活吐槽','只陈述异常与紧迫任务而无指令','是否仅咨询不办理','是否附带执行前提条件','是否要求保留已有任务','是否套餐冲突','同时表达互不依赖的多个任务'):
   if not (selected & desc[by[_bn]]):reset(z,_bn,'否')
 # 只用可解释的单轮动作序列替换无序的任意动作子集
 reset(z,'单轮交互行为')
 seq=tree['交互路径'][mi][2].split(' → ')
 if mi==2:seq=['提出需求']
 if mi==3:seq=['社交与结束' if field(z,'通用域外请求')!='是' else '切换话题']
 if mi==18:seq[0]='提出需求'
 if mi==15:seq=['暂时跑题','返回原话题']
 if mi==19:seq=['提出需求','反问','协商方案']
 rounds=[]
 for step_i,x in enumerate(seq):
  j=by[x];zz=set(sample(j,r))
  if step_i>0 and x in ('补充信息','仅补充部分信息','补齐全部缺项','选择候选','协商方案','纠正错误','修改需求'):
   if r.random()<.55:zz.update(sample(by['应答方式'],r))
   elif r.random()<.22:zz.update(sample(by['无法继续'],r))
  rounds.append(sorted(zz));z.update(zz)
 reset(z,'会话长度',['单轮','双轮','三轮及以上'][len(seq)-1])
 u=field(z,'业务类型') or '';choices=[k for k,w in catalog if w==u] if u else []
 app=r.choice(choices) if choices else ''
 placeholder_dom=field(z,'业务与应用') in PLACEHOLDER_DOMAINS
 cross_scene='跨大场景多业务' in vals(z)
 pack=r.choice(list(pkg));explicit=r.random()<.18
 if mi in (1,11):
  reset(z,'执行时序','并行' if '多个并发任务' in vals(z) else r.choice(['并行','串行']))
 raw=z.copy();z,flag,tr=apply(z)
 v=vals(z);f={}
 multi_fields=collections.defaultdict(list)
 for i in sorted(z):
  for j,k in zip(chain[i],chain[i][1:]):
   if nodes[j]['类型']=='多选':
    if N(k) not in multi_fields[N(j)]:multi_fields[N(j)].append(N(k))
   elif nodes[j]['类型']!='组合':f[N(j)]=N(k)
  if tiers(i) and act in tiers(i):f[mid(i)]=tiers(i)[act]
 for mk,mv in multi_fields.items():
  f[mk]=mv[0] if len(mv)==1 else mv
  f[mk+'集合']=mv
 f['用户是否指定应用']=f.get('目标应用')
 f['子业务角色']=f.get('子业务类型')
 if f.get('修改需求')=='修改时长':f['修改需求']='修改时间'
 for j in range(1,6):f['P'+str(j)]=encoded(z,j)
 n=0
 if '有效重复次数' in v:
  n={'零次':0,'偶发未达门槛':r.choice([1,lim['H']-1]),'刚达门槛':lim[r.choice(['H','C'])],'稳定高频':max(lim['H']+1,f['有效重复次数'])}[field(z,'有效重复次数')]
 if '变化轨迹' in v:f['偏好变化方式']=field(z,'变化轨迹')
 if '重复间隔' in v:f['周期粒度']=field(z,'重复间隔')
 if '曾经生效' in v:f['事件执行状态']=field(z,'当前阶段')
 if '已有' in v:
  old,new=r.randrange(3),r.randrange(3)
  f['变更对比']='不同' if old!=new else '相同';f['新旧档位']=[old,new]
  z.add(at('变更对比',f['变更对比']))
 if '高密' in v:f['场馆']='高密'
 elif '大型' not in v:f['场馆']='普通'
 if f.get('降级容忍度')=='不允许降级':f['画质要求']='坚持原画'
 elif '降级容忍度' in f:f['画质要求']='可协商'
 if '业务×时间' in f:f['业务时段关系']='共用时段' if f['业务×时间']=='多业务共享时间' else '间隔'
 if '业务×参数' in f:f['业务分配']=f['业务×参数']
 if '时间×参数' in f:f['时段分配']=f['时间×参数']
 if '多指标关系' in f:f['指标取舍']='优先保底' if f['多指标关系']=='优先级取舍' else '同等保障'
 kqi=units(z,u) if u else [];resolution=r.choice(limits(u,pack) or [None]) if '分辨率' in kqi else None
 if explicit and '分辨率' in kqi:resolution=max(svc[service[u]].get('resolutions') or [0])
 if placeholder_dom or not u:
  legal,param='白名单内','合法'
 else:
  legal,param=business(z,app,u,pack,resolution,explicit and '参数上下限颠倒' in v)
 t=timing(30,20) if explicit and '起止顺序矛盾' in v else timing(30,60,20) if explicit and '时长与起止差不符' in v and '三项齐全' in v else timing(-1,60) if explicit and '时间格式无效' in v else '有效'
 f.update(目标应用=app,子业务类型=u,交互模式=mode,有效重复次数=n,参数数量='多指标' if len(kqi)>1 else '单指标' if kqi else '无',业务合法性=legal,参数合法性=param,时间合法性=t)
 if '有干扰' not in v:f['干扰事件数量']=0
 if '多业务' in v and '跨大场景多业务' not in v:
  others=pair(u,app,z) if u else []
  if not others:return None
  second=r.choice(others)
  category='同类业务' if service[u]==service[second[1]] else '不同类别业务'
  reset(z,'业务类别',category);f['业务类别']=category
  if '多业务共享参数' in v:
   common=[key for key in kqi if key in support(second[1])]
   if kqi and not common:return None
   kqi=common
   if '分辨率' not in kqi:
    resolution=None
    if param=='套餐超限':param=f['参数合法性']='合法'
   elif resolution not in limits(second[1],pack) and param=='合法':
    shared=sorted(set(limits(u,pack))&set(limits(second[1],pack)))
    if not shared:return None
    resolution=r.choice(shared)
   f['参数数量']='多指标' if len(kqi)>1 else '单指标' if kqi else '无'
   if len(kqi)<2:
    reset(z,'多指标关系');f.pop('多指标关系',None);f.pop('指标取舍',None)
   if '分辨率' not in kqi:
    reset(z,'降级容忍度');f.pop('降级容忍度',None);f.pop('画质要求',None)
 else:second=None
 if mi!=3 and '仅咨询' in v:f.pop('配置选择方式',None)
 if mi==3:
  z.difference_update(desc[by['场景任务']]);z.difference_update(desc[by['信息呈现']]);second=None;app='';u='';kqi=[];resolution=None
  for key in list(f):
   if key in by and (under(by[key],'场景任务') or under(by[key],'信息呈现')):f.pop(key)
  f.update(参数数量='无',业务合法性='白名单外' if field(z,'通用域外请求')=='是' else '白名单内',时间合法性='有效',参数合法性='合法',P3='P3_000')
 f['是否跨场景占位']=placeholder_dom or cross_scene
 ex,tags=derive(z,f)
 if kqi:reset(z,'参数数量',f['参数数量'])
 if '分辨率' in kqi:
  f['降档例外']='是' if f.get('场馆')=='普通' or f.get('画质要求')=='坚持原画' else '否'
  reset(z,'降档例外',f['降档例外'])
 for k in ['时间合法性','参数合法性','业务合法性']:
  if mi==3:continue
  label={'白名单内':'白名单内且用途匹配'}.get(f[k],f[k])
  z.add(at(k,label))
 # 重复实例仅存索引与独立属性（后轮继承全局历史范围与业务数量约束）
 state={};turns=[]
 for j,step in enumerate(seq):
  op=next((N(b) for b in chain[by[step]] if nodes[b]['父']==by['单轮交互行为']),step)
  state=transition(state,op,'目标',j)
  if j==0:
   tz=sorted(z&desc[by['意图表达']])
  else:
   tz_raw=set(sample(by['意图表达'],r))
   if '空白' in v or placeholder_dom or '跨大场景多业务' in v:reset(tz_raw,'记忆需求形态','无需记忆')
   if '单业务' in v:reset(tz_raw,'多意图归属清晰度')
   tz=sorted(apply(tz_raw)[0])
  turns.append([step,rounds[j],tz,state.get('进度','观察')])
 periods_n=2 if '多时间段' in v else 1
 bind=[]
 for j,(b,w) in enumerate([(app,u)]+([second] if second else [])):
  if not w:continue
  q=kqi if not j or '多业务共享参数' in v else units(z,w)
  for h in range(periods_n):
   bind.append([apps.get(b,{}).get('cn','无应用'),w,h+1,q,limits(w,pack),param if not j else business(set(),b,w,pack,resolution if '多业务共享参数' in v else None)[1]])
 history=[] if ('空白' in v or placeholder_dom or '跨大场景多业务' in v) else [sorted(z&desc[by['历史事件与证据']])]
 if history and ('跨时段' in v or n>=2):
  extra,_,_=apply(sample(by['历史事件与证据'],r));history.append(sorted(extra))
 return dict(z=sorted(z),raw=sorted(raw),hits=sorted(flag|ex),tags=tags,f=f,act=act,mode=mi,turns=turns,bind=bind,history=history,package=pkg[pack]['cn'],resolution=resolution)
def match(p,lim=None):
 f=p['f'];hits=[]
 is_placeholder=bool(f.get('是否跨场景占位')) or f.get('业务与应用') in PLACEHOLDER_DOMAINS or f.get('场景跨度')=='跨大场景多业务'
 if lim is None:lim=base[p['act']]
 for i,t in enumerate(tasks.values()):
  if is_placeholder and t.get('group','')[:1] in ('M','F'):continue
  if t['mutex'].get('历史',f['历史范围'])!=f['历史范围']:continue
  if t['history'] and f['历史范围']=='空白':continue
  if f.get('历史范围')=='已有' and t['history'] and any(k.startswith('经验') for k in t['history']) and f.get('处理经验类型')!='业务处置':continue
  if t['modes'] and f['交互模式'] not in t['modes']:continue
  if next(planner.matches(f,t,lim),None) is not None:continue
  if any(x.startswith('经验') and x[-1].isdigit() for x in t['history']):
   if by[tree['任务审核'][i]['证据']] not in p['z']:continue
  if any(v for v in planner.requirements(f,t,lim).values()) and not p['history']:continue
  hits.append(i)
 return hits

