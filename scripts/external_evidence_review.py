"""Review aggregate external measurements only. No raw turns or generated examples."""
import json
import random
from collections import defaultdict
from .independent_evidence import OUT, measure
from .external_factor_evidence import root, rows
from .factor_value_review import main as run_reviews

SYS = """本质实验只看因子树一级二级取值的外部证据。输入只含原始画像与公开基准的统计，及按业务域数分层抽取的匿名标注序列。禁止用内部样本、常识、结构自洽论证。按待审一级逐个判断其二级选项集合。保留=每一类均有直接相同语义的观测。复核=仅部分有直接证据或只有类比。待证=没有有效观测。领域、应用、活动目标、支线不可混同。工具动作不证明用户明示，词面命中不证明语义。C3跨段消息数不是会话轮数。输出JSON对象 {"结果":[{"名称":"照抄一级名称","结论":"保留/复核/待证三选一","理由":"25字内具体观测或缺口","核查":"25字内缺哪些值，勿新增因子"}]}。"""


def batches():
    stats=measure()
    strata=defaultdict(list)
    for r in rows("B1_TACT/datasets/TACT_multiwoz/test.jsonl"):
        turn=[m["annotation"].lower() for m in r["generated_dialogue"] if m["speaker"]=="USER"]
        k=len({a.split("_",1)[1] for s in turn for a in s.split(" | ") if a.startswith(("book_", "find_"))})
        strata[k].append(turn)
    rng=random.Random(61225)
    stats["TACT"]["分层标注序列"]=[rng.choice(strata[k]) for k in sorted(strata)]
    tree=json.loads((root/"因子树/因子树.json").read_text(encoding="utf-8-sig"))
    for d in tree["维度"]:
        for e in d["子项"]:
            children=e["子项"]
            for i in range(0,len(children),6):
                options={c["名称"]:[v["名称"] for v in c["子项"]] for c in children[i:i+6]}
                yield dict(维度=d["名称"],要素=e["名称"],待审一级=list(options),二级=options,统计=stats)


if __name__=="__main__":
    import sys
    from . import factor_value_review as driver
    driver.OUT=OUT
    driver.SYS=SYS
    driver.batches=batches
    sys.argv[1:]=["--limit","23"]
    run_reviews()
