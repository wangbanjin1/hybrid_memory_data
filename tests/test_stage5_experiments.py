"""Stage 5 automated gates: 8 controlled experiments, 5-tier ledger, and deterministic replay."""

from __future__ import annotations

from pathlib import Path

from scripts.run_stage5_experiments import generate_stage5_artifacts
from src.pipeline.stage5_experiments import SEEDS, run_all_stage5_experiments


def test_eight_experiments_pass_core_assertions():
    payload = run_all_stage5_experiments()
    assert payload["固定随机种子"] == list(SEEDS)
    assert len(payload["固定随机种子"]) == 5
    exps = payload["八组实验"]
    assert len(exps) == 8

    e1, e2, e3, e4, e5, e6, e7, e8 = exps
    # Exp 1: recursive count matches exhaustive
    assert e1["完全一致"] is True
    assert e1["现行因子树末端可达"] == 572
    # Exp 2: 300-user pool capacity
    assert e2["画像池规模"] == 300
    assert e2["原始复用率"]["种子数"] == 5
    # Exp 3: multi-dim + synthesis beats random
    rnd_rate = e3["策略对照"]["随机选择"]["需求适配率"]["均值"]
    synth_rate = e3["策略对照"]["多维匹配加条件合成"]["需求适配率"]["均值"]
    assert synth_rate > rnd_rate
    assert synth_rate == 1.0
    # Exp 4: zero external cost, no fake billing
    assert e4["外部模型调用次数"] == 0
    assert e4["外部调用费用人民币"] == 0.0
    # Exp 5: storyline topology diversity
    assert e5["故事线总数"] == 17
    assert e5["含支线故事线数"] >= 1
    assert e5["跨源混合证据故事线数"] >= 1
    # Exp 6: 3 modalities equivalent + dynamic boundary pass
    assert e6["三形态等义一致"] is True
    assert e6["动态边界正反例通过"] == "6/6"
    # Exp 7: 6 fault types 100% attributed / blocked
    assert e7["正确归因与拦截数"] == 6
    assert e7["准确率"] == 1.0
    # Exp 8: incremental coverage beats pure random at budget 40
    inc_40 = e8["预算对照"]["预算_40"]["增量调度覆盖率"]["均值"]
    rnd_40 = e8["预算对照"]["预算_40"]["纯随机覆盖率"]["均值"]
    assert inc_40 > rnd_40


def test_five_tier_task_ledger_no_fake_execution_or_latency():
    payload = run_all_stage5_experiments()
    ledger = payload["五层口径任务分账"]
    assert len(ledger) == 65
    assert sum(1 for r in ledger if r["历史已标注数"] > 0) == 30
    assert sum(1 for r in ledger if r["三方联合候选数"] > 0) == 15
    # Must never fabricate live agent pass counts or latency
    assert all(r["真实智能体已执行"] == 0 for r in ledger)
    assert all(r["真实智能体通过"] == 0 for r in ledger)
    assert all(r["真实端到端时延毫秒"] is None for r in ledger)
    assert payload["分级观测与隔离状态"]["真实模型准确率"] is None
    assert payload["分级观测与隔离状态"]["真实分级时延分位数"] is None


def test_stage5_deterministic_replay_hashes(tmp_path: Path):
    r1 = generate_stage5_artifacts(tmp_path / "run1")
    r2 = generate_stage5_artifacts(tmp_path / "run2")
    assert r1["hashes"] == r2["hashes"]
    assert len(r1["hashes"]) == 4
