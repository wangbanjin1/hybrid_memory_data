from src.web.services.memory_review import memory_review


def event(uid, hour, value=None, **kwargs):
    ts = f"2026-01-01T{hour:02d}:00:00"
    exp = {"应写入": {"画质": value}} if value is not None else {}
    return dict(编号=uid, 发生时刻=ts, 可见时刻=ts, 预期记忆变化=exp, **kwargs)


def review(events, **kwargs):
    point = events[-1]["编号"]
    inputs = [dict(会话=point, 可见历史=events[:-1], **kwargs)]
    return memory_review({"events": events}, inputs)[point]


def test_new_update_no_write_and_banned_sources():
    a, b = event("a", 1, 720), event("b", 2, 1080)
    assert review([a])["连续会话"]["新增"] == ["画质"]
    change = review([a, b])["连续会话"]
    assert change["更新"] == ["画质"]
    assert change["会话前"]["画质"]["值"] == 720
    assert change["会话后"]["画质"]["值"] == 1080
    c = event("c", 3, 参考动作=[dict(引用证据=["b"])], 禁用证据=["a"])
    r = review([a, b, c])["连续会话"]
    assert r["会话前"] == r["会话后"]
    assert r["应召回"] == ["b"] and r["不应引用"] == ["a"]


def test_previous_stage_and_late_ticket_are_not_visible():
    a = event("a", 1, 720)
    b = event("b", 2, 1080, 执行方式="阶段快照")
    c = event("c", 3, 2160)
    c["可见时刻"] = "2026-01-01T05:00:00"
    r = review([a, b, c, event("d", 4)])["连续会话"]
    assert r["可见记录"] == ["a"]
    assert r["会话前"]["画质"]["值"] == 720


def test_separate_snapshots_do_not_share_answers():
    a, b = event("a", 1, 720), event("b", 2, 1080)
    c = event("c", 3, 参考动作=[dict(引用证据=["b"])])
    r = review([a, b, c], 分阶段历史={"Stage1_Freeze": [a], "StageA_End": [a, b]})
    assert r["Stage1_Freeze"]["会话前"]["画质"]["值"] == 720
    assert r["Stage1_Freeze"]["应召回"] is None
    assert r["Stage1_Freeze"]["会话后"] is None
    assert r["StageA_End"]["应召回"] == ["b"]


def test_temporary_override_restores_baseline_or_expires():
    a = event("a", 1, 1080)
    b = event("b", 2, 2160, 临时有效期至="2026-01-01T03:00:00")
    assert review([a, b, event("c", 3)])["连续会话"]["会话前"]["画质"]["值"] == 2160
    assert review([a, b, event("c", 4)])["连续会话"]["会话前"]["画质"]["值"] == 1080
    assert not review([b, event("c", 4)])["连续会话"]["会话前"]


def test_history_ttl_and_superseded_preferences():
    a, b, c = event("a", 1, 720), event("b", 2), event("c", 4)
    raw = [dict(node_id="b", memory_events=[dict(
        op="IMPLICIT_MIGRATION_SUPERSEDE", old_key="画质", new_key="新画质")])]
    data = memory_review({"events": [a, b, c]}, [
        dict(会话="b", 可见历史=[a]), dict(会话="c", 可见历史=[a, b])], raw)
    assert data["b"]["连续会话"]["删除"] == ["画质"]
    assert list(data["c"]["连续会话"]["会话前"]) == ["新画质"]
    a["预期记忆变化"]["应写入"]["画质"] = {"op": "SET_ACTIVE_PREF"}
    raw = [dict(node_id="a", timestamp="2025-12-31T02:00:00", ttl_days=1)]
    data = memory_review({"events": [a, c]}, [dict(会话="c", 可见历史=[a])], raw)
    assert data["c"]["连续会话"]["期间到期"] == ["画质"]
