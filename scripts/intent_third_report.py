"""Render user-facing third round findings and keep the evidence review reproducible."""
from intent_third_results import *
from pathlib import Path
docs=folder.parent.parent
def receipts():
    stats=Counter()
    items=[]
    for f in sorted(out.glob('*.json')):
        b=json.loads(f.read_bytes())
        usage=b['usage']
        name=f.stem
        status_='试跑排除' if name.startswith('align') else '重跑替换' if name in ['match_2700','discover_2700'] else '采用'
        stats[status_]+=usage['total_tokens']
        items.append([name,b.get('model'),b.get('id'),b.get('date'),b.get('status'),status_,usage['prompt_tokens'],usage['completion_tokens'],usage['total_tokens']])
    output('接口回执',['批次','模型','响应编号','响应时间','状态码','用途','输入','输出','总计'],items)
    return stats,len(items),len({r[2] for r in items})
def recall(cases):
    byid={x['id']:x for x in cases}
    answers=list(csv.DictReader((base/'结果/选择问句复核.csv').open(encoding='utf-8-sig')))
    audit=[]
    for r in answers:
        x=byid[r['样本']]
        pred=[a for a in x['orig'] if re.search('二选|选择|选项|真假|备选',a['label'])]
        audit.append([r['样本'],x['text'],r['本次阅读判断'],r['检查范围'],'、'.join(a['label'] for a in x['orig']),'、'.join(a['label'] for a in pred),'命中' if pred and r['本次阅读判断']=='符合' else '误报' if pred else '漏报' if r['本次阅读判断']=='符合' else '正确排除'])
    output('选择问句回查',['样本','用户原文','阅读判断','上轮结果来源','本轮自由提取','选择关系线索','核查结果'],audit)
    return Counter(r[-1] for r in audit)
def report(cases):
    from intent_third_retry import eligible,apply_retry
    from intent_third_page import page
    before=len(eligible(cases))
    fixed=apply_retry(cases)
    from intent_third_audit import audit
    audit(cases)
    page(cases)
    stats,count,unique=receipts()
    test=recall(cases)
    print(count,unique,stats,test)
    freq=tables(cases)
    head=overview(cases)
    c=Counter(x['status'] for x in cases)
    merged=Counter(supplemented(x) for x in cases)
    old=Counter(x['status'] for x in cases if x['old'])
    reasons=Counter(a['reason'] for x in cases for a in x['orig'] if a['type']==un)
    discarded=sum(a['type']==invalid for x in cases for a in x['orig'])
    history_extra=sum(bool({a['n'] for a in x['entries'] if a['n']}-{a['n'] for a in x['orig'] if a['n']}) for x in cases)
    rescue=[x for x in cases if x['status']==none and any(a['type']==fine for a in x['entries'])]
    output('历史找回的未匹配请求',['编号','用户原话','独立提取','历史复核可匹配因子'],([x['id'],x['text'],'、'.join(a['label'] for a in x['orig']), '；'.join(sorted({fname(a['n']) for a in x['entries'] if a['n']}))] for x in rescue))
    def link(file,title):return '['+title+']('+results.relative_to(docs).as_posix()+'/'+file+')'
    lines=['# 意图表达蒸馏｜第三轮逐特征匹配','',f'**加入历史复核后，无法判断的请求从 363 条降至 {merged[un]} 条。** 其中 324 条已命中细粒度因子，另有特征待核，改为部分匹配。其余改判的请求中，4 条仅匹配父类，2 条有可判断的特征但未匹配。','','本次只调整请求级汇总，保留逐特征判断和原始证据。部分匹配可能来自证据不足，不能直接认定字典缺项。','',' · '.join([link('请求判定变更.csv','逐条变更对照'),link('待复核请求.csv','剩余 33 条复核建议')]),'',' · '.join([link('第三轮结果.html','交互浏览'),link('请求匹配明细.csv','3,000 条请求'),link('逐特征证据.csv','逐特征原文及历史复核'),link('父类与细粒度因子组合分布.csv','高低频组合')]),'','## 1. 表达体系能解释多少特征？','',f'从 3,000 条请求中，得到 {head[1]:,} 个可判断的表达特征。另有 {head[5]:,} 项待核、{discarded:,} 项无效或重复，均未进入特征匹配率分母。每条请求可以有多个特征。','','|范围|可判断特征|细粒度匹配|仅父类匹配|无匹配|父类匹配率|细粒度匹配率|','|---|---:|---:|---:|---:|---:|---:|']
    for name,part in [('全部来源',cases)]+[(s,[x for x in cases if x['s']==s]) for s in QUOTA]:
        a=overview(part);lines.append('|'+name+'|'+'|'.join(map(str,a[1:5]+a[6:]))+'|')
    lines+=['','父类匹配率包括已匹配到具体子类的特征。两项比例都只针对模型提取且可判断的特征，无法衡量模型漏掉的表达。一个特征若只匹配到父类，仍需判断是否有必要新增子类。完全未匹配也可能来自提取过细或分类错误。','',link('仅父类匹配.csv','仅父类匹配明细')+' · '+link('完全未匹配.csv','完全未匹配明细'),'','## 2. 一次请求中，哪些特征仍有缺口？','','|判定|全部请求|占 3,000 条比例|其中上轮至少一个标签|加入历史匹配后（全量）|判定依据|','|---|---:|---:|---:|---:|---|']
    for t,ex in [('完全匹配','所有保留的特征都匹配到细粒度因子'),('部分匹配','细粒度匹配与其他状态并存，或仅父类与未匹配并存'),(coarse,'可判断的特征只匹配到父类'),(none,'可判断的特征均无匹配'),(un,'没有任何可判断的特征')]:
        lines.append(f'|{t}|{c[t]}|{ratio(c[t],len(cases))}|{old[t]}|{merged[t]}|{ex}|')
    lines+=['','例如中国移动用户说“嗯请帮我查询一下我都订了什么业务呀”。查询已匹配“目的与逻辑 → 仅查询信息或可行性”，开头的“嗯”仍待核。整条请求记为部分匹配。','', '剩余 33 条中，29 条仍有可读的表达线索，建议重新标注。例如“在哪里绑定支付银行卡？”可以识别为操作咨询。另 4 条建议补看上下文。这里保留模型原判，阅读建议未改写原始标签。']
    lines+=['','加入历史匹配后，只补入复核通过的历史细粒度标签，保留本轮发现的缺口，不把旧标签直接当作缺口的答案。两种口径分别用于定位独立提取的遗漏、筛选合并后仍需审核的请求。','','例如“是常年的还是就几个月呀”包含口语重复和二选一询问。模型把口语重复匹配到“标准用词与句法 → 冗余修饰”，把二选一询问标成无匹配。按原文复核，后者可以放到“目的与逻辑”下作为待审子类。模型未命中不能直接推导出需要新增父类。','',f'独立提取判为完全未匹配的 {c[none]} 条中，有 {len(rescue)} 条从历史复核中找回了至少一个具体因子。比如“我想更换手机号”，独立提取只给出“简短直接诉求”，历史复核找回了“请求目标 → 提出实际办理或变更要求”。应先复核这批差异，再讨论新增父类。','',link('历史找回的未匹配请求.csv','查看历史找回明细'),'','## 3. 开集漏检与历史复用','','沿用上一轮逐例判断的 62 条选择问句检查样本。按独立提取的中文特征名查找“二选、选择、选项、真假、备选”，不使用原话中的“还是”代替模型识别。', '',f'上轮开集提出 17 条，12 条符合。此次命中 {test["命中"]} 条、误报 {test["误报"]} 条、漏报 {test["漏报"]} 条。样本按上轮结果和关键词挑选，只能用于排错。新旧提取方式与识别规则均有差异。', '',link('选择问句回查.csv','62 条回查结果'),'','## 4. 哪些组合出现得多？','','以下按中国移动、CSDS、BQ 共 2,100 条候选请求计算。每个组合在一条请求内只计一次。补充列合并历史特征并按因子去重。','', '|父类 → 细粒度因子组合|仅本轮提取|补充历史后|','|---|---:|---:|']
    combined={r[2]:r for r in freq if r[0]=='加入历史复核' and r[1]=='细粒度因子组合'}
    for r in [r for r in freq if r[0]=='仅独立提取' and r[1]=='细粒度因子组合'][:5]:
        v=combined[r[2]];lines.append(f'|{r[2]}|{r[3]}（{r[4]}）|{v[3]}（{v[4]}）|')
    lines+=['',f'历史开集摘录与闭集证据经过重新匹配后，为 {history_extra:,} 条请求补充了至少一个独立提取未命中的细粒度因子。增量仍可能包含误判，不能直接作配样权重。','','## 5. 复核口径和调用记录','','本轮只给独立提取模型看原文。匹配时按每个特征的名称和连续原文证据，对照 34 个父类及 141 个细粒度因子。第二轮的 140 项字典按当时顺序还原，逐条核对了历史标签和证据。新字典补入“用大众体感或档位词替代物理单位”。待审因子也纳入匹配。','','同一请求的历史证据单列，避免重复扩大覆盖分母。本轮同名同证据去重，含义相似但措辞不同的提取可能仍有重复。原始语料的缺失上下文、候选请求切分和模板缺失也会影响结果。','',f'有 {before} 条独立特征首次返回了字典外名称。重新提供完整原文和字典后，{fixed} 条得到可判断的结果。格式错误未直接归入无匹配。','','|待核原因|特征条数|','|---|---:|']+[f'|{r}|{n}|' for r,n in reasons.most_common()]
    lines+=['',f'保存了 {count} 份成功响应，{unique} 个不同响应编号，合计 {sum(stats.values()):,} Token。采用批次 {stats["采用"]:,} Token，其余来自字典校验试跑和重跑替换。历史归档用量没有重复计入。', '',link('接口回执.csv','回执明细')+' · '+link('特征覆盖.csv','分来源覆盖表')]
    (docs/'意图表达蒸馏第三轮结果.md').write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
if __name__=='__main__':
    cases,faults=collect()
    assert len(cases)==3000 and not faults,faults
    report(cases)
