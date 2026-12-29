import json
import math
import random
import unittest

from routing import (
 OUT,
 N,
 apply,
 at,
 business,
 by,
 derived,
 desc,
 enumerate_small,
 excluded,
 field,
 fixed,
 full,
 kids,
 leaves,
 limits,
 match,
 meta,
 nodes,
 optional_kqi_cn,
 paths,
 periods,
 pkg,
 plan,
 policies,
 read,
 relative,
 required_kqi_cn,
 reserved,
 review,
 route,
 rules,
 service,
 support,
 tasks,
 timing,
 transition,
 tree,
)
from spaces import space


class Routing(unittest.TestCase):
 def test_small(self):
  total=0
  for n in nodes:
   i=n['id']
   if kids(i) and 0<space(i)<=3000:
    seq=list(enumerate_small(i));self.assertEqual(len(seq),space(i),N(i))
    self.assertEqual(sum(math.prod(meta[j]['权重'] for j in x) for x in seq),space(i,2))
    self.assertEqual(len(set(seq)),len(seq),N(i))
    total+=1
  print('小树计数交叉验证',total)
 def test_basics(self):
  self.assertEqual((len(nodes),len(meta),len(rules)),(921,622,32))
  self.assertEqual(len(periods()),127)
  self.assertEqual(relative(5)['临界未达'],4)
  self.assertNotIn('偶发',relative(2))
  with self.assertRaises(ValueError):relative(1)
  self.assertEqual(timing(30,20),'起止倒置')
  self.assertEqual(timing(10,20,11),'时长矛盾')
  self.assertEqual(business(set(),'tencentmeeting','会议','normal',1080)[1],'业务不支持')
  self.assertEqual(business(set(),'douyin_live','开直播','normal',1080)[1],'套餐超限')
  self.assertEqual(business(set(),'tencentmeeting','游戏','normal')[0],'应用与用途不匹配')
  self.assertEqual(transition({'甲':1,'乙':2},'撤销需求','甲')['乙'],2)
 def test_routing(self):
  r=random.Random(765)
  with self.assertRaises(ValueError):route(by['业务数量'],r,{by['单业务'],by['多业务']})
  for _ in range(100):
   z,_,_=apply(full(r,[by['空白'],by['单业务'],by['单时间段'],by['单次']]))
   self.assertFalse(z&(desc[by['事件关系']]|desc[by['业务×参数']]|desc[by['业务×时间']]|desc[by['时间段关系']]|desc[by['周期例外']]|excluded))
   self.assertEqual(z,apply(z)[0])
 def test_zero_start(self):
  rng=random.Random(411)
  for j in range(80):
   t=plan(rng,j)
   if t:
    self.assertEqual(len(set(t["z"])&desc[by["初始状态"]]),2)
    self.assertFalse({"初始偏好","初始个人约定","初始处理经验","初始业务状态"}&t["f"].keys())
 def test_catalog_and_counts(self):
  cfg=read('因子组合实验/因子路由与取值配置.json')
  self.assertEqual(cfg['节点'],nodes)
  self.assertEqual(cfg['规则'],rules)
  self.assertEqual(cfg['任务'],tasks)
  self.assertEqual((len(review),len(reserved),len(fixed)),(3,2,12))
  self.assertEqual(len(set(leaves)-review-fixed-derived),586)
  denominator=set(leaves)-excluded
  self.assertEqual(len(denominator),605)
  self.assertEqual(len(denominator-derived),584)
  for row in read('因子组合实验/实验记录.json')['分母']:
   self.assertEqual(row[1],len(denominator))
  for entry in tree['业务目录']:
   u=entry['业务类型']
   self.assertEqual(set(entry['必填指标'].split('、')),set(required_kqi_cn(u)))
   self.assertEqual(set(entry['可选指标'].split('、')),set(optional_kqi_cn(u)))
  for pack in pkg:self.assertEqual(limits('语音通话',pack),[])
  for filename in ['规划记录','引导补充']:
   for plan_row in read('因子组合实验/'+filename+'.json'):
    self.assertTrue(set(plan_row['z'])<=denominator)
    if plan_row['bind'] and '业务类别' in plan_row['f']:
     same=len({service[b[1]] for b in plan_row['bind']})==1
     self.assertEqual(plan_row['f']['业务类别'],'同类业务' if same else '不同类别业务')
    for _,u,_,q,_,_ in plan_row['bind']:
     self.assertTrue(set(q)<=set(support(u)),(u,q))
 def test_outputs(self):
  cfg=json.loads((OUT/'因子路由与取值配置.json').read_text('utf8'))
  for s,x in cfg['路径见证'].items():
   i=int(s)
   if i not in excluded|derived:self.assertIn(i,x)
  rows=json.loads((OUT/'规划记录.json').read_text('utf8'))
  self.assertEqual(len(rows),policies()['每组规划']*len(policies()['随机种子']))
  for p in rows:
   self.assertEqual(match(p),p['tasks'])
   self.assertFalse(excluded.intersection(p['z']))
  for s in policies()['随机种子']:
   r=random.Random(s);j=0
   for p in [x for x in rows if x['seed']==s][:10]:
    while True:
     t=plan(r,j);j+=1
     if t:break
    self.assertEqual(t['z'],p['z'])
 def test_memory_split_and_cross_scene_guards(self):
  r=random.Random(2026)
  single_types=['仅情景记忆','仅语义记忆','仅程序记忆']
  cross2=['情景与语义','情景与程序','语义与程序']
  ratios=['仅要求各类覆盖','要求各类数量配比均衡']
  # 1. Verify all 20 legal (qty, type, ratio) combinations survive apply(z) intact
  legal_cnt=0
  for qty,types,need_ratio in [
   ('单条记忆（1条）',single_types,False),
   ('双条记忆（2条）',single_types+cross2,False),
   ('多条记忆（≥3条）',single_types,False),
   ('多条记忆（≥3条）',cross2+['三类记忆协同'],True),
  ]:
   for mt in types:
    for rt_val in (ratios if need_ratio else [None]):
     branch=nodes[by[qty]]['路径']+' / 记忆类型组合 / '+mt
     if rt_val:
      branch+=' / 召回配比要求 / '+rt_val
     force={by['已有'],by['意图生成体验保障'],by['单业务'],paths[branch]}
     z,_,_=apply(full(r,force))
     self.assertEqual(field(z,'记忆需求数量'),qty)
     self.assertEqual(field(z,'记忆类型组合'),mt)
     self.assertEqual(field(z,'召回配比要求'),rt_val)
     legal_cnt+=1
  self.assertEqual(legal_cnt,20)
  self.assertEqual(space(by['需要记忆']),20)
  for qty,mt in [('单条记忆（1条）','情景与语义'),('双条记忆（2条）','三类记忆协同')]:
   with self.assertRaises(ValueError):
    route(by['需要记忆'],r,{by[qty],by[mt]})
  # 3. Verify all 10 cross-scene intent placeholder leaves enforce 无需记忆 & zero history
  for dom in ['算网助端(toC)','端网意图节能','网内意图']:
   z,_,_=apply(full(r,{by['已有'],by[dom],at('记忆需求数量','双条记忆（2条）')}))
   self.assertEqual(field(z,'记忆需求形态'),'无需记忆')
   self.assertEqual(field(z,'任务/工具参数'),'未指定参数')
   p=plan(r,0,guide={by['已有'],by[dom],at('记忆需求数量','双条记忆（2条）')})
   self.assertIsNotNone(p)
   self.assertEqual(p['history'],[])
   self.assertTrue(p['f']['是否跨场景占位'])
   self.assertFalse(any(list(tasks.values())[tid].get('group','')[:1] in ('M','F') for tid in match(p)))
  for leaf_name in ['体验保障与算网助端','体验保障与端网节能','体验保障与网内意图','多大场景联合协同','集中与分工顺序衔接','多域并行协同','条件触发联动']:
   z,_,_=apply(full(r,{by['已有'],by['多业务'],by['跨大场景多业务'],by[leaf_name],at('记忆需求数量','多条记忆（≥3条）')}))
   self.assertEqual(field(z,'记忆需求形态'),'无需记忆')
  # 4. Verify mi==3 cleans 信息呈现 fields from f without stale leakage
  p3=plan(r,3)
  self.assertIsNotNone(p3)
  for stale_k in ('记忆需求形态','记忆需求数量','记忆类型组合','召回配比要求'):
   self.assertNotIn(stale_k,p3['f'])
if __name__=='__main__':unittest.main(verbosity=2)

