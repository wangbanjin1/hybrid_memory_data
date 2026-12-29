"""Rebuild factor mappings without touching the original data."""
import json
from collections import Counter

from src.pipeline.stock_factors import OUT, ROOT, PATHS, read_rows, training, evaluation

def export():
    OUT.mkdir(parents=True,exist_ok=True)
    train=[]
    for row in read_rows(ROOT/'data/archive/intent_training_v1/network_2000.jsonl'):
        train.append(dict(id=row['id'],**training(row)))
    evaluation_rows=[]
    stories=[]
    for f in sorted((ROOT/'runs').glob('batch_*/eval_ground_truth/*.jsonl')):
        for story in read_rows(f):
            start=len(evaluation_rows)
            for case in story['stage_b_eval_cases']:
                evaluation_rows.append(dict(id=case['case_id'],persona_id=story['persona_id'],
                                            run_id=f.parents[1].name,**evaluation(case)))
            cases=evaluation_rows[start:]
            observed=sorted({p for c in cases for p in c['observed_paths']})
            mapped=sorted({p for c in cases for p in c['mapped_paths']})
            original=story.get('factor_paths',[])
            planned='意图表达 / 诉求主干 / 是否附带执行前提条件 / 是' in story.get('source_factor_paths',[])
            stories.append(dict(run_id=f.parents[1].name,persona_id=story['persona_id'],
                                factor_paths=sorted(set(original).union(mapped)),
                                mapped_paths=mapped,observed_paths=observed,case_ids=[r['id'] for r in cases],
                                planned_precondition=planned,
                                unresolved_precondition=planned and not any('前提条件类型' in p for p in observed)))
    (OUT/'stories.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in stories),encoding='utf8')
    table=[]
    for split,rows in [('train',train),('eval',evaluation_rows)]:
        if len({r['id'] for r in rows})!=len(rows):
            raise ValueError('样本标识重复')
        payload=''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows)
        if split == 'eval':
            (OUT/f'{split}.jsonl').write_text(payload,encoding='utf8')
        counts=Counter(p for r in rows for p in r['observed_paths'])
        table.append(counts)
        print(split,len(rows),sum(bool(r['observed_paths']) for r in rows),len(counts),sum(bool(r['review']) for r in rows))
    report=['# 归档第一版训练样本与存量评测集的因子对应关系','',
            '以下训练统计仅对应归档第一版，不参与新版训练规划。逐条读取 2,000 条训练样本和 2,044 条评测会话。每个取值按样本去重，同一样本可对应多个取值。只统计原文或已绑定槽位能支持的规则命中，未命中表示暂未识别。原有规划标签、意图优先级、时钟起止区间不直接计为槽位关系。','',
            '第一版训练集映射位于 data/archive/intent_training_v1/alignment/train.jsonl，按样本编号、评测集按批次与会话编号关联。证据记录用户轮次、原文摘录及可用的槽位编号。只保留在各自数据集一侧，不写入被测智能体输入。','',
            '| 分支 | 取值 | 训练样本 | 评测会话 |','| --- | --- | ---: | ---: |']
    for name,path in PATHS.items():
        report.append(f'| {path.split(" / ")[-2]} | {name} | {table[0][path]} | {table[1][path]} |')
    report+=['','## 待复核与统计边界','',
             '未识别的取值可以作为补标或补测候选。相互兼容、冲突、资源可行性等需要独立校验，不从同时出现多个值直接推断。域外拒识不按域内业务关系推断。','',
             '评测侧的 review 字段保留需核对的条件作用范围及原文与真值疑点。补标按话语中的要求记录，包括咨询和假设，不表示同意办理，也不代表已有独立评分。','']
    report.insert(2,f"训练集有 {sum(bool(r['observed_paths']) for r in train):,} 条匹配，覆盖 {len(table[0])}/40 个新增取值。评测集有 {sum(bool(r['observed_paths']) for r in evaluation_rows):,} 条匹配，覆盖 {len(table[1])}/40 个新增取值。合并去重为 {len(set(table[0])|set(table[1]))}/40。")
    report.insert(3,'')
    for label, records in [('训练样本', train), ('评测会话', evaluation_rows)]:
        report.append(f"{label}共 {len(records):,} 条，已映射 {sum(bool(r['mapped_paths']) for r in records):,} 条，其中 {sum(bool(r['fallback']) for r in records)} 条按原有因子归类，不计入新增取值覆盖。")
        report.append('')
    report.append(f"共有 {sum(bool(r['review']) for r in evaluation_rows)} 条评测会话需复核，可能与已匹配会话重叠。")
    for r in evaluation_rows:
        for note in r['review']:
            if '受保护' in note:
                report.append(f"- {r['id']}　{note}")
    report+=['','## 故事线核对','',
             '在 stories.jsonl 中保留原有生成记录并合并各会话实测路径。原始规划曾勾选执行前提的故事线，若所有会话都未识别到具体前提类型，则列入以下清单。未据规划猜测具体类型。','']
    report.extend('- '+r['persona_id'] for r in stories if r['unresolved_precondition'])
    (OUT/'README.md').write_text('\n'.join(report)+'\n',encoding='utf8')


if __name__=='__main__':
    export()
