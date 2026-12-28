"""Incremental single-turn training. Offline planning by default, --render for a new staged batch."""
import argparse
import json
from collections import Counter
from random import Random

from scripts import network_training as nt


def leaves(node):
    if not node.get('子项'):
        yield node['路径']
    for child in node.get('子项', []):
        yield from leaves(child)


TREE = next(n for n in nt.load(nt.ROOT/'因子树/因子树.json')['维度'] if n['名称']=='意图表达')
PATHS = {path.removeprefix('意图表达 / '):path for path in leaves(TREE)}
# Single-turn, complete slots, no previous state. Only request alterations outside locked spans.
POOLS = {
    '话语铺垫': ['冗长背景淹没请求','语用方式 / 背景引出需求','语用方式 / 寒暄过渡到任务',
                  '边界表达 / 先闲聊埋线索再办事','边界表达 / 办完转闲聊'],
    '句式修饰 / 标准用词与句法': ['相对基准语气转换','冗余修饰','使用礼貌用语'],
    '句式修饰 / 语言变体': ['近义替换','功能词替换','限定词变化','句式改写','拆句','合句',
                            '从属嵌套转换','显式负面情绪','显式正面情绪','中性无情绪色彩',
                            '中英混杂表达','方言或区域口语习惯词'],
    '节奏噪声 / 句法组织': ['碎片短语指令','无关实体干扰','多层定语嵌套','句尾追补参数'],
}


def expression(p, bindings, rng):
    style = p[0]
    multi = len(bindings)>1
    consult = style=='只问不办'
    paths = ['诉求主干 / 是否仅咨询不办理 / '+('是' if consult else '否'),
             '诉求主干 / 是否明确提出操作指令 / '+('否' if consult else '是'),
             '信息呈现 / 记忆需求形态 / 无需记忆',
             '信息呈现 / 保障时间 / 是否提及时间 / 是',
             '信息呈现 / 体验参数 / 是否提及体验要求 / 是',
             '信息呈现 / 缺失与澄清结论 / 信息齐全',
             '信息呈现 / 上下文指代 / 是否引用外部或历史信息 / 否']
    if multi:
        paths += ['信息呈现 / 多意图归属清晰度 / 归属明确',
                  '诉求主干 / 边界与语用特征 / 同时表达互不依赖的多个任务 / 是']
    if not consult:
        paths.append('诉求主干 / 核心操作 / 新建')
    if style=='委婉请求':
        paths.append('句式修饰 / 语用方式 / 委婉请求对方做事')
    form = rng.random()<.13 and style in ('直接请求','先说条件','补充要求')
    paths.append('信息呈现 / 输入形态 / '+('半结构化表单' if form else '自然语言'))
    if style=='直接请求' and not form and rng.random()<.35:
        paths.append('句式修饰 / 语用方式 / 明确催促')
    if multi and not form and style != '口语短句' and rng.random()<.35:
        paths.append('句式修饰 / 复杂表达 / 跨句依赖')
    if not form:
        for key, choices in POOLS.items():
            if key=='话语铺垫' and (style in ('口语短句','先说条件') or rng.random()<.5):
                continue
            if key.startswith('节奏噪声') and (style!='口语短句' and rng.random()<.6):
                continue
            value = rng.choice(choices)
            if key.startswith('节奏噪声'):
                if style=='口语短句':
                    value='碎片短语指令'
                elif value=='碎片短语指令':
                    continue
            if value=='合句' and '句式修饰 / 复杂表达 / 跨句依赖' in paths:
                continue
            if style=='口语短句' and value in ('冗余修饰','从属嵌套转换','合句'):
                continue
            paths.append(key+' / '+value)
    return [PATHS[k] for k in paths]


def features(style, bindings, slots, paths):
    domains = tuple(b['domain'] for b in bindings)
    scenes = tuple(b['scene'] for b in bindings)
    mode = ('单意图' if len(domains)==1 else
            '共享开始时间' if sum(t=='开始时间' for t,_,_ in slots)==1 else '分别指定开始时间')
    day = next(t for t,_,_ in slots if t in ('日期','周期'))
    params = tuple((t,v) for t,_,v in slots if t in nt.PARAMS)
    cross = (domains,style,mode)
    units = {('表达与时间',cross), ('业务',scenes), ('时间',day,mode), ('表达',style)}
    for d in set(domains):
        units.update(('场景与表达',d,path) for path in paths)
    for scene,(typ,val) in zip(scenes,params,strict=True):
        units.update([('业务与参数',scene,typ,val),('业务与句式',scene,style),
                      ('业务与时间',scene,mode,day)])
    key = (scenes,style,mode,tuple((t,tuple(map(int,owners)),v) for t,owners,v in slots))
    return key,units,cross


def history_row(row):
    return features(row['expression'],row['intents'],
                    [(s['type'],s['owners'],s['value']) for s in row['slots']],
                    row.get('planned_paths',[]))


def plan(history, seed, width=12):
    rng = Random(seed)
    seen = set()
    counts = Counter()
    recent = []
    def record(f):
        key,units,_ = f
        seen.add(key)
        counts.update(units)
        recent.append(units)
        del recent[:-16]
    for row in history:
        if row['structure']!='域外拒识':
            record(history_row(row))
    # Each stratum gets independent candidates for all six styles and both start-time modes.
    if width<12 or width%12:
        raise ValueError('候选池宽度应为12的正整数倍')
    batches = []
    for i in range(width):
        schedule = []
        for ds,j in nt.strata():
            style = nt.STYLES[(j+i)%6]
            shared = len(ds)>1 and ((j//6+i//6)%2==0)
            schedule.append((ds,(style,shared,rng.choice(['周期','日期']))))
        batches.append(nt.plans(seed=rng.randrange(2**32),schedule=schedule))
    result = []
    local = Counter()
    for candidates in zip(*batches,strict=True):
        best = None
        for p,b in candidates:
            paths = expression(p,b,rng)
            f = features(p[0],b,nt.TAG.findall(p[3]),paths)
            key,units,cross = f
            if key in seen:
                continue
            gain = sum(1 for u in units if not counts[u])
            score = (-local[cross], -counts['表达与时间',cross],gain,
                     min((nt.distance(units,r) for r in recent[-16:]),default=1))
            if best is None or score>best[0]:
                best = score,p,b,paths,f
        if best is None:
            raise ValueError('候选耗尽，请扩大候选池')
        score,p,b,paths,f = best
        local[f[2]] += 1
        record(f)
        result.append(dict(plan=p,bindings=b,planned_paths=paths,time_mode=f[2][-1],
                           new_units=score[2]))
    return result


def make_requests(items):
    return {str(i):dict(原句=r['plan'][-1],风格=r['plan'][0],
                        表达要求=[p.removeprefix('意图表达 / ') for p in r['planned_paths']],
                        约束=list(dict.fromkeys(nt.RULES[b['domain']] for b in r['bindings'])))
            for i,r in enumerate(items)}


def staged(items, rendered, batch):
    cfg = nt.load_config()
    apps = nt.BusinessRuleEngine(cfg['business_rules']).apps
    data = []
    for i,item in enumerate(items):
        row = nt.package(i,item['plan'],item['bindings'],rendered[str(i)],apps)
        row.update(id=f'network-{batch:03}-{i+1:03}',planned_paths=item['planned_paths'])
        data.append(row)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render',action='store_true',help='调用模型渲染并保存独立待审批次')
    parser.add_argument('--preview',type=int,default=1,help='离线模拟连续批数')
    args = parser.parse_args()
    if args.preview<1 or (args.render and args.preview!=1):
        parser.error('正式渲染一次只接受一批，离线试排批数至少为一')
    release = nt.OUT/'network_2000.jsonl'
    history = nt.rows(release if release.exists() else nt.OUT/'network.jsonl')
    directory = nt.OUT/'increments'
    files = sorted(directory.glob('batch_*.jsonl'))
    for f in files:
        history.extend(nt.rows(f))
    first = 1 + max([int(r['id'].split('-')[1]) for r in history if r['id'].count('-')==2],default=0)
    for number in range(first,first+args.preview):
        items = plan(history,409+number)
        matrix = Counter((r['plan'][0],r['time_mode']) for r in items if len(r['bindings'])>1)
        print('批次',number,'域内规划',len(items),'多意图句式与开始时间组合',len(matrix),
              '新增覆盖项',sum(r['new_units'] for r in items))
        nt.WORK.mkdir(exist_ok=True,parents=True)
        prefix = nt.WORK/f'increment_{number:03}'
        prefix.with_suffix('.json').write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf8')
        if not args.render:
            # Simulate only in memory. No preview record is imported by a later run.
            rendered = {str(i):item['plan'][-1] for i,item in enumerate(items)}
            history.extend(staged(items,rendered,number))
            continue
        rendered = nt.render(make_requests(items),prefix.with_suffix('.render.json'))
        data = staged(items,rendered,number)
        refs = [r['首轮输入'] for f in (nt.ROOT/'runs').glob('batch_*/session_inputs.jsonl') for r in nt.rows(f)]
        if not refs:
            raise ValueError('评测集参照为空')
        print(nt.isolate(data,refs))
        previous = history+[r for name in ('train.jsonl','slots.jsonl') for r in nt.rows(nt.OUT/name)]
        nt.isolate(data,[r['text'] for r in previous])
        directory.mkdir(exist_ok=True,parents=True)
        payload = ''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in data)
        with (directory/f'batch_{number:03}.jsonl').open('x',encoding='utf8') as f:
            f.write(payload)


if __name__=='__main__':
    main()
