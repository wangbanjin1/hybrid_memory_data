"""静态条件计数。剪枝后分别保留每个前提类别的重数。"""
from routing import *
from functools import lru_cache
@lru_cache(None)
def space(i,m=1):
 # 返回 结构签名（分支路径的集合）或具体选择数
 n=nodes[i];ch=[j for j in kids(i) if j not in excluded|derived|empty]
 if i in excluded|derived|empty:return 0
 if not kids(i):return meta[i]['权重'] if m==2 else 1
 if m==0:
  sub=[j for j in ch if kids(j)]
  if n['类型']=='组合':return math.prod(space(j,0) for j in sub)
  if n['类型']=='多选':return math.prod(1+space(j,0) for j in sub)-(1 if len(ch)==len(sub) and n['下限'] else 0)
  return int(len(ch)>len(sub) or not n['下限'])+sum(space(j,0) for j in sub)
 return count(i,m)
def adjusted(i,m):
 # 仅对完整包含依赖两端的子树消元，外部条件留给共同祖先
 def c(s):return space(by[s],m)
 def scaled(z,a,b):
  assert z%a==0,(N(i),a,z)
  return z//a*b
 raw=space(i,m);k=N(i)
 if not raw or not kids(i):return raw
 if m==0:
  # 各签名只识别激活的非叶节点。来源与阶段等枚举折叠，用签名集合消重
  return masks(i)
 x=raw
 if k in ['故事线','历史事件与证据']:
  dual=c('跨源事件关联') if k=='故事线' else 1
  mod=c('历史输入形态')
  x=scaled(x,3*4*mod*dual,2*mod+2+4*mod*dual)
  x=scaled(x,c('事件执行状态')*4*4,1+2*4+c('曾经生效')*4*4)
 if k in ['故事线','状态演进','偏好变化方式','发生变化']:
  window=c('观察窗口') if k in ['故事线','状态演进'] else 1
  a=(12*c('变更期限')+(0 if k=='发生变化' else 1))*window
  b=(0 if k=='发生变化' else 1)+3*(2+2*(2+3*window))
  x=scaled(x,a,b)
 if k=='故事线':
  x=scaled(x,c('主线与支线关系')*3,1+c('存在支线')*3)
  x=1+x//2
 if k=='意图生成体验保障':
  num=sum(space(j,m)*(4 if N(j)=='会议' else 2 if N(j)=='开直播' else 1) for j in kids(by['业务类型']))
  x=scaled(x,c('业务类型')*4*4,num)
 if k=='业务与应用':
  x=adjusted(by['意图生成体验保障'],m)+(c('业务与应用')-c('意图生成体验保障'))
 if k=='场景任务':
  # 体验保障展开业务类型×参数条件；3个非体验保障大场景仅作意图占位（任务参数限定为未指定参数）
  a=c('任务/工具参数')
  base_spec=c('参数约束形式')*c('参数边界')*c('参数目标')*c('参数调整方式')*c('参数参考基准')*c('资源分配')
  assure_param=1+3*base_spec*c('降级容忍度')*c('多指标关系')
  placeholder_cnt=c('业务与应用')-c('意图生成体验保障')
  rest=scaled(x,c('业务与应用')*a,1)
  x=rest*(adjusted(by['意图生成体验保障'],m)*assure_param+placeholder_cnt)
 if k in ['意图表达','句式修饰']:x=x//2
 if k=='语言变体':x=(raw+1)//2-1
 return x
# 结构计数使用非叶激活签名。给每个控制分支携带有限个语义状态，在最近共同祖先合并
def projection(m):
 # 用于受约束后的实际记录投影
 return tuple(sorted({j for i in m for j in chain[i] if kids(j)}))
@lru_cache(None)
def masks(i):
 n=N(i);raw=space(i,0)
 if not raw:return 0
 if n=='故事线':
  # 空历史只保留时间轴。双源可激活跨源关系；支线、变化、执行等按实际激活子树决定。
  return 1+space(by['时间轴'],0)*masks(by['历史事件与证据'])*(masks(by['事件关系'])//space(by['跨源事件关联'],0))*masks(by['状态演进'])*3
 if n=='历史事件与证据':
  # 仅咨询无配置、待执行或撤销有配置、曾生效有结果及异常
  return raw//2*3
 if n=='事件关系':return raw
 if n=='场景任务':
  return space(by['业务与应用'],0)*space(by['时间'],0)*space(by['任务/工具参数'],0)*space(by['业务约束'],0)
 if n=='业务与应用':return raw
 if n=='任务/工具参数':return raw
 return raw
def spaces():
 table=[]
 for i in range(len(nodes)):
  if not kids(i):continue
  table.append([nodes[i]['路径']]+[str(x) for m in range(3) for x in (space(i,m),adjusted(i,m))])
 joint=[]
 for k in range(1,5):
  for sub in it.combinations(roots,k):
   joint.append([' × '.join(n['名称'] for n in sub)]+[str(math.prod(fn(n['id'],m) for n in sub)) for m in range(3) for fn in [space,adjusted]])
 return table,joint

