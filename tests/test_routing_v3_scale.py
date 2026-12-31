from copy import deepcopy

import pytest

from scripts.intent_training import isolate
from scripts.routing_v3_scale import Similarity, baseline, check_reviews, v


@pytest.mark.parametrize(
    "title", ["应用：平板", "应用=息屏后", "业务：保障", "操作：上行", "应用：传文件"]
)
def test_bad_form(title):
    value = title[3:]
    kind = {
        "平板": "终端",
        "息屏后": "触发条件",
        "保障": "操作",
        "上行": "传输方向",
        "传文件": "业务",
    }[value]
    with pytest.raises(ValueError, match="表单字段"):
        v.check_form_fields(title, [dict(kind=kind, start=3, end=len(title))])


def test_form_and_direction():
    v.check_form_fields(
        "设备：平板；方向：上行方向；操作：保障",
        [
            dict(kind="终端", start=3, end=5),
            dict(kind="传输方向", start=9, end=13),
            dict(kind="操作", start=17, end=19),
        ],
    )
    v.check_form_fields("上行方向：保障", [dict(kind="传输方向", start=0, end=4)])


def test_index_equals_reference():
    rows = baseline()["samples"]
    refs = ["明天晚上要直播", "用微信聊聊天", "Q"]
    test, train = Similarity(refs), Similarity()
    a = b = 0
    for row in rows:
        a = max(a, test.score(row["text"]))
        b = max(b, train.score(row["text"]))
        train.add(row["text"])
        assert train.score(row["text"]) == 1
    assert {"评测集": round(a, 4), "训练集内部": round(b, 4)} == isolate(rows, refs)[
        "max_similarity"
    ]


def test_each_review_exactly_once():
    bundle = baseline()
    check_reviews(bundle)
    bundle["reviews"][1] = deepcopy(bundle["reviews"][0])
    with pytest.raises(ValueError, match="复核"):
        check_reviews(bundle)
