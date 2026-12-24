"""边界明确的小空间全枚举，独立核对策略和规则效果。"""
import collections
import itertools as it
import json
import math
import random

from experiment import P, strategies
from routing import (
 OUT,
 N,
 apply,
 by,
 catalog,
 kids,
 limits,
 options_by_name,
 pkg,
 rule_by_id,
 save,
)


def exhaustive():
 # 来源、位置、执行、周期、业务数量、时段、轮数、干扰。执行按是否曾生效分组。
 axes=['事件证据来源','场所识别线索','事件执行状态','重复间隔','业务数量','时间段数量','会话长度','干扰结构']
 domains=[[N(j) for j in kids(by[k])] for k in axes]
 domains[1]=list(dict.fromkeys(map(N,options_by_name['场所识别线索'])))
 domains[3]=['无固定周期']+domains[3]
 allrows=list(it.product(*domains))
 valid=[row for row in allrows if row[0]=='对话与单据' or row[1] in ('无','仅基站' if row[0]=='仅单据' else '仅场所名')]
 assert len(valid)==8*math.prod(map(len,domains[2:]))
 fs=[]
 for x in valid:
  v=tuple(enumerate(x));fs.append([set(v),set(it.combinations(v,2)),set(it.combinations(v,3)),{x[6]}])
 den=[len(set.union(*z)) for z in zip(*fs)]
 sums=[]
 for seed in P['随机种子']:
  for k,strat in enumerate(strategies):
   r=random.Random(seed);ids=list(range(len(fs)))
   if k==0:r.shuffle(ids)
   if k==4:
    # 按来源、执行状态、周期轮转
    buckets=collections.defaultdict(list);r.shuffle(ids)
    for j in ids:buckets[valid[j][0],valid[j][2],valid[j][3]].append(j)
    ids=[j for row in it.zip_longest(*buckets.values()) for j in row if j!=None]
   if k in (1,2,3,5):
    work=ids;ids=[];seen=[set() for _ in range(4)]
    for pos in range(256):
     candidates=r.sample(work,min(32,len(work)))
     def score(j):
      if k==5:return sum(len(fs[j][h]-seen[h])/len(fs[j][h]) for h in range(3))
      return len(fs[j][k-1]-seen[k-1])
     j=max(candidates,key=score);ids.append(j);work.remove(j)
     for a,b in zip(seen,fs[j]):a.update(b)
    r.shuffle(work);ids+=work
   # 256 之后的贪心用随机尾部，八成阈值只统计到256
   seen=[set() for _ in range(4)];hit=[None]*3
   for pos,j in enumerate(ids,1):
    for a,b in zip(seen,fs[j]):a.update(b)
    for h in range(3):
     if pos<=256 and hit[h]==None and len(seen[h])>=den[h]*.8:hit[h]=pos
    if pos in (16,32,64,128,256,len(ids)):
     sums.append([seed,strat,pos,*[len(seen[h]) for h in range(3)],*den[:3],*[round(100*len(seen[h])/den[h],3) for h in range(3)],round(pos*100/len(ids),3),*[v or '尚未达到' for v in hit]])
   assert len(set(ids))==len(valid)
 return dict(轴=axes,取值=domains,理论=len(allrows),合法=len(valid),统计=sums)
def binding():
 # 独立枚举多业务可绑定的应用用途对；区分有序业务与交换等价
 result=[]
 for same_a,same_u in it.product([True,False],repeat=2):
  pool=[(a,u,b,v) for (a,u),(b,v) in it.product(catalog,repeat=2) if (a==b)==same_a and (u==v)==same_u]
  result.append(['同应用' if same_a else '不同应用','同用途' if same_u else '不同用途',len(pool),len({tuple(sorted([(a,u),(b,v)])) for a,u,b,v in pool}),sum(len(set(limits(u,p))&set(limits(v,p))) for a,u,b,v in pool for p in pkg)])
 assert sum(r[2] for r in result)==len(catalog)**2
 return result
def replay():
 rows=json.loads((OUT/'规划记录.json').read_text('utf8'))
 f=[set(p['raw']) for p in rows];cols=[];overlaps=[]
 # 独立作用通过隔离其他规则计算。标记类只观察，不删除。
 allsets={num:{i for i,z in enumerate(f) if num in apply(z,only=num)[1]} for num in rule_by_id}
 union=set()
 for j,s in allsets.items():
  others=set().union(*(v for k,v in allsets.items() if k!=j))
  cols.append([j,rule_by_id[j]['说明'],len(s),len(s-union),len(s&union),len(s-others)])
  for k in allsets:
   if k<j and s&allsets[k]:
    overlaps.append([k,j,len(s&allsets[k])])
  union.update(s)
 return dict(独立作用=cols,重复作用=overlaps,至少一次改写=len(union),原始=len(rows))
if __name__=='__main__':
 d=exhaustive();d['绑定']=binding();print(d['理论'],d['合法'],d['绑定'],flush=True);d.update(replay());save('完整遍历对照.json',d)

