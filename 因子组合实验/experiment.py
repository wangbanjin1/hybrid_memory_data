import collections
import itertools as it
import random

from routing import (
 N,
 apply,
 bands,
 base,
 biz,
 derived,
 excluded,
 field,
 fixed,
 full,
 leaves,
 match,
 meta,
 nodes,
 periods,
 plan,
 planner,
 policies,
 relative,
 reserved,
 review,
 rule_by_id,
 rules,
 save,
 tasks,
 tree,
)
from spaces import spaces

P=policies()
strategies='随机合法 单值优先 两两优先 三因子优先 分层递归 缺口优先 池内全遍历'.split()
labels=[t['任务'] for t in tree['任务审核']]
def witness():
 r=random.Random(89);res={}
 for i in leaves:
  if i in fixed:res[i]='固定为空';continue
  if i in review:res[i]='待审核';continue
  if i in reserved:res[i]='预留扩展';continue
  if i in derived:
   res[i]={'相同':'原值与新值相等','不同':'原值与新值不同','白名单内且用途匹配':'腾讯会议办理会议','白名单外':'未登记应用','应用与用途不匹配':'腾讯会议办理游戏','有效':'时间有效','时长矛盾':'起止与时长同时给出但差值不等','无效时刻':'超出时钟范围','起止倒置':'同日起点晚于终点','合法':'参数合法','业务不支持':'游戏指定分辨率','套餐超限':'标准档开直播要求1080P','约束冲突':'上下界倒置','单指标':'单体验指标','多指标':'多体验指标','是':'触发降档例外','否':'不触发降档例外'}.get(N(i),N(i))
   continue
  for _ in range(350):
   z=apply(full(r,[i]))[0]
   if i in z:res[i]=sorted(z);break
  if i not in res:res[i]='待排查'
 return res
def features(p):
 s=set(p['z'])
 groups=['历史范围','周期粒度','干扰结构','偏好变化方式','事件证据来源','事件执行状态','业务数量','时间段数量','会话长度','诉求主干']
 a=[(k,field(s,k,'关闭')) for k in groups]
 return (s,set(it.combinations(a,2)),set(it.combinations(a,3)),{p['mode']},set(p['tasks']),{tuple(sorted(s))})
def ordered(feats,k,r):
 order=list(range(len(feats)))
 if k==6:return order
 r.shuffle(order)
 if k==0:return order
 if k==4:
  groups=collections.defaultdict(list)
  for j in order:groups[tuple(feats[j][3])].append(j)
  return [j for row in it.zip_longest(*groups.values()) for j in row if j!=None]
 selected=[];seen=[set() for _ in feats[0]]
 while order:
  # 只评估随机窗口内的增量，保留同预算
  pool=r.sample(order,min(18,len(order)))
  def score(j):
   if k<4:return len(feats[j][k-1]-seen[k-1])
   return sum(len(feats[j][h]-seen[h])/max(1,len(feats[j][h])) for h in range(4))
  j=max(pool,key=score);order.remove(j);selected.append(j)
  for h,x in enumerate(feats[j]):seen[h].update(x)
 return selected
def sweep(pool):
 rows=[]
 eligible=[p for p in pool if p['f']['历史范围']=='已有' and p['act']=='medium']
 for h,c in it.product(P['高频门槛'],P['周期门槛']):
  lim=dict(base['medium'],H=h,C=c)
  for case,n in [('固定历史',P['固定重复次数'])]+[(t+k,n) for t,x in [('高频',h),('周期',c)] for k,n in relative(x).items()]:
   counts=collections.Counter()
   for p in eligible:
    # 只复核频次敏感的谓词，其他属性保持不变
    f=p['f']|{'有效重复次数':n}
    for i,t in sensitive:
     if t['modes'] and f['交互模式'] not in t['modes']:continue
     if next(planner.matches(f,t,lim),None) is None:counts[i]+=1
   rows.append([h,c,case,n,len(eligible),int(n>=h),int(n>=c),sum(counts.values()),*[counts[i] for i,t in sensitive]])
 return rows
sensitive=[(i,t) for i,t in enumerate(tasks.values()) if '有效重复次数' in t['conditions']]
def exp_run():
 sub,joint=spaces();wit=witness()
 guided=[]
 print('路由',collections.Counter(x if x in ['待审核','预留扩展','固定为空','待排查'] else '已定位' for x in wit.values()))
 trials=[];plans=[];effects=[];denoms=[];add=[];first=[];freq=[];duplicates=[];ablation=[];defects=[]
 for seed in P['随机种子']:
  r=random.Random(seed);pool=[];j=0
  while len(pool)<P['每组规划']:
   p=plan(r,j);j+=1
   if not p:continue
   p['tasks']=match(p);pool.append(p)
  feats=list(map(features,pool));union=[set.union(*xs) for xs in zip(*feats)]
  den=[len(x) for x in union];den[0]=len(leaves)-len(excluded);den[3]=len(tree['交互路径']);den[4]=len(tasks)
  denoms.append([seed,*den])
  for k,strat in enumerate(strategies):
   rr=random.Random(seed);order=ordered(feats,k,rr)
   seen=[set() for x in union];old=0;targets={}
   for pos,j in enumerate(order,1):
    for h,x in enumerate(feats[j]):seen[h].update(x)
    for h in range(5):
     if len(seen[h])>=.8*den[h]:targets.setdefault(h,pos)
    if pos in P['记录点'] or pos==len(pool):
     trials.append([seed,strat,pos,*map(len,seen),len(seen[4])-old,*[round(100*len(x)/den[h],4) for h,x in enumerate(seen)]])
     old=len(seen[4])
   first.append([seed,strat,*[targets.get(i,'未达到') for i in range(5)]])
  # 补充仅重排同池剩余记录，不构造任何专用输入
  used=set.union(*(f[4] for f in feats[:128]));before=len(used);extra=[]
  while len(used)<len(union[4]):
   j=max(range(len(pool)),key=lambda j:len(feats[j][4]-used))
   used.update(feats[j][4]);extra.append(j+1)
  add.append([seed,before,len(extra),len(used),'、'.join(map(str,extra))])
  sig=collections.Counter(tuple(p['tasks']) for p in pool if p['tasks'])
  dups=len(pool)-len({tuple(p['z']) for p in pool})
  sem=[(tuple(sorted((a[0],a[1],a[2],tuple(a[3])) for a in p['bind'])),p['f'].get('时间跨度'),p['mode']) for p in pool]
  duplicates.append([seed,len(pool),sum(not p['tasks'] for p in pool),dups,len(pool)-len(set(sem)),sum(v-1 for v in sig.values()),len(set.union(*(set(p['raw']) for p in pool))-union[0])])
  for j,p in enumerate(pool):
   p['seed']=seed;p['index']=j+1
   f=p['f'];s=set(p['raw']);after,changed,_=apply(s)
   for q in p['hits']:
    removed=apply(s,q)[0] if q in changed else after
    effects.append((q,seed,after!=removed,len(changed)>1,tuple(sorted(removed-after)),tuple(sorted(after-removed)),j+1))
   for i in p['tasks']:freq.append((seed,i))
   if p['tags']:defects.append([seed,j+1,'、'.join(p['tags']),len(p['tasks'])])
  plans.extend(pool)
  # 从独立随机流补充候选，只以新增任务排序，不把任务条件传入路由
  g=random.Random(seed+10000);reached=union[4].copy()
  for t in range(P['补充尝试']):
   alt=plan(g,t)
   if alt is None:continue
   cov=set(match(alt))
   if cov-reached:
    alt.update(seed=seed,index=t+1,tasks=sorted(cov),extra=sorted(cov-reached))
    guided.append(alt);reached.update(cov)
  add[-1].extend([len(reached),len(reached)-len(union[4])])
  print(seed,den,add[-1][:4],len(reached),flush=True)
 # 固定同一套自然流，在不同规则下复判
 param=sweep(plans)
 counts=collections.Counter(i for s,i in freq)
 bytask=[]
 for i,(code,t) in enumerate(tasks.items()):
  group=t['group'];cat={'M1':'记忆形成','M2':'记忆更新','E4':'留出对照'}.get(group,'纯意图理解' if group.startswith('I') else '意图与记忆检索')
  polarity='正例' if '_POS_' in code or '正例' in labels[i] else '反例' if '_NEG_' in code or '反例' in labels[i] else '未标极性'
  reasons=collections.Counter()
  if not counts[i]:
   for p in plans:
    f=p['f'];lim=base[p['act']]
    for k,v in t['conditions'].items():
     if next(planner.matches(f,t|{'conditions':{k:v},'modes':[],'cost':0,'group':'','mutex':{}},lim),None):
      reasons[{'P2':'诉求主干','P3':'信息呈现','P5':'节奏噪声'}.get(k,k)]+=1
    if t['modes'] and f['交互模式'] not in t['modes']:reasons['交互路径']+=1
   if not reasons:reasons['历史证据或附加约束']=len(plans)
  bytask.append([labels[i],cat,polarity,counts[i],*[freq.count((s,i)) for s in P['随机种子']],'；'.join(k+'缺'+str(n) for k,n in reasons.most_common(3)) or '存在候选',tree['任务审核'][i]['条件']])
 for q,t in rule_by_id.items():
  rows=[x for x in effects if x[0]==q];mod=[x for x in rows if x[2]]
  ablation.append([q,t['操作'],t['说明'],len(rows),len(mod),sum(x[3] for x in mod),len({i for x in mod for i in x[4]}),('、'.join(map(N,mod[0][4]))+' → '+('、'.join(map(N,mod[0][5])) or '关闭')) if mod else '只标记或未改变结构'])
 save('规划记录.json',plans)
 save('引导补充.json',guided)
 save('因子路由与取值配置.json',dict(实验目标='四维十六要素中用户使用阶段与频率独立选择，初始预置记忆为空，门槛作为独立实验参数，历史次数与规则分开改变。',参数=P,基础规则=base,节点=nodes,叶子=meta,规则=rules,周集合=periods(),路径见证=wit,任务=tasks,档位=bands,业务=biz,执行入口='routing.py'))
 out=dict(子树=sub,空间=joint,分母=denoms,轨迹=trials,首次=first,补充=add,任务=bytask,消融=ablation,冗余=duplicates,参数=param,敏感=[labels[i] for i,_ in sensitive],异常=defects)
 save('实验记录.json',out)
 print('命中',len(counts),len(freq))
if __name__=='__main__':exp_run()

