"""Local contracts for terminal paths and memory count boundaries."""
from itertools import product

import pytest

from scripts.full_tree_review import INDEX, LEAVES, MEM, TREE, check_rules, memory_check, valid_memory

routes = [p for p in LEAVES if p.startswith(MEM+" / ")]


def test_inventory():
    assert len(INDEX)==858 and len(LEAVES)==572
    assert len(routes)==21
    assert len(set(routes))==len(routes)
    assert sum(p.startswith(MEM) for p in INDEX)==38
    assert set(memory_check())==set(routes)
    assert len(TREE["约束"])==32
    assert not list(check_rules())


@pytest.mark.parametrize("total",range(7))
def test_each_count_vector_has_one_base_route(total):
    for counts in product(range(total+1),repeat=3):
        if sum(counts)!=total:
            continue
        hits=[p for p in routes if valid_memory(p,counts)]
        nonzero=[k for k in counts if k]
        eligible=total>=3 and len(nonzero)>1
        balanced=eligible and max(nonzero)-min(nonzero)<=1
        assert len(hits)==1+int(balanced)
        assert sum(p.endswith("仅要求各类覆盖") for p in hits)==int(eligible)
        assert sum(p.endswith("要求各类数量配比均衡") for p in hits)==int(balanced)


@pytest.mark.parametrize("counts", [(0,0),(-1,1,0),(True,0,0),(1.0,0,0),(1,2,3,4)])
def test_bad_counts(counts):
    assert not any(valid_memory(p,counts) for p in routes)


@pytest.mark.parametrize("rule", [39,47,48,49,50])
def test_memory_rules_bound(rule):
    entry, = [r for r in TREE["约束"] if r["编号"]==rule]
    assert MEM in (entry["前项"]+entry["作用于"])
    if rule==48:
        assert set(entry["命中任一"])=={p.split(" / ")[7] for p in routes if "召回配比要求" in p}
    else:
        args={39:dict(history=False),47:dict(evidence=False),49:dict(placeholder=True),50:dict(cross=True)}
        for p,case in memory_check().items():
            assert valid_memory(p,case["合法例"],**args[rule])==p.endswith("无需记忆")
