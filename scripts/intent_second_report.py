from intent_second_page import *
from intent_second_check import check
from intent_second_feasibility import feasibility
def report(cases,tables,receipts):
    hit=sum(bool(x['kept']) for x in cases)
    primary=[x for x in cases if x['s'] in list(QUOTA)[:3]]
    assert len(primary)==2100 and len(cases)==3000
    cnt=Counter(x['status'] for x in cases)
    cov={k:sum(r[1]>0 for r in tables[k]) for k in tables}
    tokens=sum(r[-1] for r in receipts)
    out=['# 意图表达蒸馏｜第二轮','',f'**3,000 条候选请求全部重跑了闭集和开集。** 闭集有 {hit:,} 条至少保留一个因子，{3000-hit} 条未保留。覆盖 34 个父类中的 {cov["父类"]} 个、140 个细粒度因子中的 {cov["细粒度因子"]} 个。开集另提出 {cnt["候选细分"]} 条值得细分的样本，尚待逐例确认。','',f'[打开可筛选的逐条结果]({dest.relative_to(ROOT / "docs").as_posix()}/意图表达结果浏览.html) · [查看目录]({dest.relative_to(ROOT / "docs").as_posix()}) · [查看完整字典](意图表达因子两级目录.md)','',feasibility(cases),'## 1. 哪些表达在样本中更常见？','','按一次候选请求去重，同一父类命中多个子类只算一次。一条请求可命中多项。分母固定为源内全部候选请求，包含未保留标签的样本。表内是复核后标签的观察占比，方便检查漏标对结果的影响。仅据三来源样本估计，不代表联接业务线上用户比例。','']
    for dim,table in tables.items():
        out.extend([f'### {dim}','','|名称|中国移动 600|CSDS 900|BQ 600|三来源合计 2,100|','|---|---:|---:|---:|---:|'])
        top=table[:5]
        if dim=='细粒度因子组合':
            top=top+[r for r in table if '明确催促' in r[0] and r[3]>0][:1]
        for r in top:
            out.append(f'|{r[0]}|{r[6]}|{r[8]}|{r[10]}|{r[3]}（{r[4]}）|')
        out.extend(['',f'[全部{dim}及分来源计数]({dest.relative_to(ROOT / "docs").as_posix()}/{dim}.csv)',''])
    out.extend(['中国移动保留开场，CSDS 只取首组问题关键句，BQ 为单句。多条消息比例受取样结构影响。另四个来源用于发现表达形式，在下载表中单列。','', '## 2. 还有什么值得补充？','',f'开集先隐藏字典，每条自由提取一种表达方式。之后用字典和七个备选细分方向做匹配。模型建议归入现有字典（含待审项）{cnt["已有字典匹配建议"]} 条，建议细分 {cnt["候选细分"]} 条，未归类 {cnt["未归类，待核"]} 条，证据不足或无法判断 {cnt["证据不足或无法判断"]} 条。此处只作补漏，不能把匹配建议当作字典准确率。','','|值得核查的细分方向|模型建议条数|','|---|---:|'])
    for name,n in Counter(x['match'] for x in cases if x['status']=='候选细分').most_common():
        out.append(f'|{name}|{n}|')
    out.extend(['','|优先复核的原话|建议放在哪里|需要保留的信息|','|---|---|---|','|“是常年的还是就几个月呀” · MobileCS-0058|目的与逻辑 → 列出选项请对方判断|保留两个候选答案，不能默认用户已选定其中一个。|','|“说十五分钟解决，现在过去一个多小时了” · CSDS-0026|语用方式 → 对照此前承诺与当前结果|保留承诺时限和实际等待时间，单独的超时标签会丢掉比较依据。|','|“提交了两次，怎么都没成功” · BQ-0578（标点整理）|语用方式 → 用尝试次数说明问题持续|区分首次失败与重复尝试失败。|','','模型有误归类。例如“这个月再两再两天，完了以后下个月能用不？”被建议匹配“要求对多个对象分别给出结果”，原文实际询问跨月使用。候选数不能当成确认新增的类型数。','','## 3. 覆盖边界和抽查','','|字典范围|有命中的父类 / 总数|有命中的细粒度因子 / 总数|','|---|---:|---:|'])
    seen={n for x in cases for n in x['kept']}
    for status,flag in [('已有',False),('待审核',True)]:
        sel={n for n,r in factors.items() if r['id'].startswith('X')==flag}
        groups=lambda ss:len({factors[n]['group'] for n in ss})
        out.append(f'|{status}|{groups(sel&seen)} / {groups(sel)}|{len(sel&seen)} / {len(sel)}|')
    out+=['','|判断所需证据|有观察命中|字典条目|','|---|---:|---:|']
    for typ in ['文本','上下文','业务','对照']:
        sel={n for n,r in factors.items() if r['evidence']==typ}
        out.append(f'|{typ}|{len(sel&seen)}|{len(sel)}|')
    out+=['','完整字典随闭集请求发送。校验逐字引文后，再用具体因子名称和用户原话复核。没有对照句的样本排除对照类，单条消息排除需上下文的预测。查询与办理冲突、明显把查询当成办理的预测单列。业务和上下文相关命中仍需核对原始业务事实。零命中不能解释为现实中没有这种表达。','','另取中国移动、CSDS、BQ 每个来源第 501～510 条，先阅读原文，再核对模型。30 条中有 4 条截断或目标不清，余下 26 条检查查询与办理。判断由本轮分析给出，未经独立业务专家复核，办理样本很少。','','|细粒度因子|命中|误报|漏报|','|---|---:|---:|---:|']
    out+=check(cases)
    out+=['','例如“邀请下我的微信号可以吗”是用问句请求对方执行操作，模型按查询处理。需要同时看动作对象和句式。查询与办理的预测比例仍不适合直接决定评测集配比。']
    out+=['',f'[逐条检查原文与判断]({dest.relative_to(ROOT / "docs").as_posix()}/新增抽查样本.csv)']
    out+=['','## 4. 模型调用记录','','|工作|模型|成功批次|输入 Token|输出 Token|总 Token|','|---|---|---:|---:|---:|---:|']
    for mode,name in [('closed','闭集标注'),('open','开集自由提取'),('review','闭集标签复核'),('mapping','开集归类')]:
        part=[r for r in receipts if r[0].startswith(mode+'_')]
        out.append(f'|{name}|{part[0][1]}|{len(part)}|'+ '|'.join(f'{sum(r[j] for r in part):,}' for j in (-3,-2,-1))+'|')
    out+=[f'|合计|两种模型|{len(receipts)}|'+ '|'.join(f'{sum(r[j] for r in receipts):,}' for j in (-3,-2,-1))+'|','',f'[逐批回执]({dest.relative_to(ROOT / "docs").as_posix()}/接口回执.csv) · [逐条结果]({dest.relative_to(ROOT / "docs").as_posix()}/逐条蒸馏结果.csv) · [开集归类建议]({dest.relative_to(ROOT / "docs").as_posix()}/开集归类建议.csv) · [闭集未采用标注]({dest.relative_to(ROOT / "docs").as_posix()}/闭集未采用标注.csv)','', '同一批 3,000 条候选请求，来自自然语言语料。缺少半结构化模板，无法估计两种输入形式的比例。批次回执与逐条原文保存在本机实验目录。']
    if len(receipts)==525 and tokens==1115568 and sum(r[-4] for r in receipts)==228352:
        out+=['','## 5. 本轮费用估算','','按 2026 年 12 月 15 日的[百炼北京地域实时推理价格](https://help.aliyun.com/zh/model-studio/model-pricing)计算，回执时间为北京时间 20:14:59 至 20:22:16。DeepSeek 适用忙时价。以下未扣免费额度。','','|模型|输入 Token（含缓存）|缓存命中|输出 Token|每百万输入 / 输出价格|估算费用|','|---|---:|---:|---:|---:|---:|','|qwen3.8-flash|576,866|228,352|159,934|0.8 / 2.7 元|0.71～0.89 元|','|deepseek-v4.1-flash|274,773|0|103,995|2 / 8 元|1.38 元|','','共约 **2.09～2.27 元**。按[官方缓存计费说明](https://help.aliyun.com/zh/model-studio/context-cache)，千问该型号的命中价需查控制台。将命中部分按免费到普通输入原价给出上下界。若两个模型均有足够的有效免费额度，实付可为零。未查询账户账单。']
    (ROOT/'docs/意图表达蒸馏第二轮结果.md').write_text('\n'.join(out)+'\n',encoding='utf-8-sig')
if __name__=='__main__':
    data,receipts=readjobs()
    cases=classify(data)
    tables=summarize(cases)
    write_csv(cases,tables,receipts)
    page(cases,tables)
    report(cases,tables,receipts)
