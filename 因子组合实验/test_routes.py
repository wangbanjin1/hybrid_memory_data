from spaces import *
import unittest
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
  self.assertEqual((len(nodes),len(meta),len(rules)),(709,515,38))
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
   self.assertFalse(z&(desc[by['事件关系']]|desc[by['业务×参数']]|desc[by['业务×时间']]|desc[by['时间段关系']]|desc[by['周期例外']]|inactive))
   self.assertEqual(z,apply(z)[0])
 def test_zero_start(self):
  rng=random.Random(411)
  for j in range(80):
   t=plan(rng,j)
   if t:
    self.assertFalse(set(t["z"])&desc[by["初始状态"]])
    self.assertFalse({"初始偏好","初始个人约定","初始处理经验","初始业务状态"}&t["f"].keys())
 def test_outputs(self):
  cfg=json.loads((OUT/'因子路由与取值配置.json').read_text('utf8'))
  for s,x in cfg['路径见证'].items():
   i=int(s)
   if i not in inactive|derived:self.assertIn(i,x)
  rows=json.loads((OUT/'规划记录.json').read_text('utf8'))
  self.assertEqual(len(rows),policies()['每组规划']*len(policies()['随机种子']))
  for p in rows:
   self.assertEqual(match(p),p['tasks'])
   self.assertFalse(inactive.intersection(p['z']))
  for s in policies()['随机种子']:
   r=random.Random(s);j=0
   for p in [x for x in rows if x['seed']==s][:10]:
    use_archive=bool(set(p['z'])&desc[by['初始状态']])
    while True:
     t=plan(r,j,replay_archive=use_archive);j+=1
     if t:break
    self.assertEqual(t['z'],p['z'])
if __name__=='__main__':unittest.main(verbosity=2)

