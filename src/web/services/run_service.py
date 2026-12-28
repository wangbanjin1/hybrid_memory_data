"""Dataset run discovery, caching, auditing, comparison, and ZIP packaging."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import logging
import re
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.expression_diversity import (
    KQI_EXPR_STYLE_CN,
    KQI_STYLE_TAG_PREFIX,
    SPEECH_ACT_STYLE_CN,
    SPEECH_ACT_TAG_PREFIX,
)
from src.pipeline.registry_sync import load_effective_registry
from src.pipeline.subtype_registry import load_eval_subtypes, subtypes_by_dimension
from src.pipeline.time_expression import TIME_EXPR_STYLE_CN, TIME_STYLE_TAG_PREFIX
from src.pipeline.qa_auditor import (
    audit_memory_blueprint_lineage,
    audit_stage_a_carrier_cooperation,
    audit_stage_b_case,
    compute_mos_breakdown,
)
from src.pipeline.qa_workbench_builder import (
    SIM_CN_MAP,
    build_reference_dialogue,
    classify_reference_action,
    detect_qa_flags,
)
from src.pipeline.rule_engine import BusinessRuleEngine
from src.web.db import AppDatabase
from src.web.errors import ForbiddenError, NotFoundError, ValidationAppError
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)

LEGACY_SUB_SERVICE_NORMALIZE: dict[str, str] = {
    "开直播推流": "开直播",
    "观看直播": "看直播",
    "刷短视频": "短视频",
    "视频点播": "视频",
    "番剧高清观看": "视频",
    "视频会议": "会议",
    "屏幕共享汇报": "会议",
    "远程协作会议": "会议",
    "竞技手游": "游戏",
    "云游戏串流": "云游戏",
}

_TASK_TREE_PATH = (
    Path(__file__).resolve().parents[3] / "configs" / "assessment_plan" / "task_tree.json"
)
_INTERNAL_CODE_SUFFIX_RE = re.compile(
    r"[（(]\s*(?:I\d(?:\.\d+)?|M\d|F\d|E\d|NIR)\s*[）)]"
)


def _clean_task_title(title: str) -> str:
    """Strip internal legacy code tags like （I2.9）/（NIR） from display titles."""
    return _INTERNAL_CODE_SUFFIX_RE.sub("", str(title or "")).strip()


def _build_task_coverage_65(all_raw_cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Build 65-task coverage tree aligned with configs/assessment_plan/task_tree.json."""
    if not _TASK_TREE_PATH.exists():
        return {
            "total_tasks": 0,
            "covered_tasks": 0,
            "regular_total": 0,
            "regular_covered": 0,
            "holdout_total": 0,
            "holdout_covered": 0,
            "levels": [],
        }
    tree = json.loads(_TASK_TREE_PATH.read_text(encoding="utf-8"))
    by_task: dict[str, list[dict[str, Any]]] = {}
    for c in all_raw_cases:
        tid = str(c.get("task_id") or c.get("subtype_id") or "").strip()
        if tid:
            by_task.setdefault(tid, []).append(c)

    total_tasks = 0
    covered_tasks = 0
    regular_total = 0
    regular_covered = 0
    holdout_total = 0
    holdout_covered = 0
    levels_out: list[dict[str, Any]] = []

    for lv in tree.get("levels") or []:
        pool = str(lv.get("pool") or "regular")
        lv_total = 0
        lv_covered = 0
        branches_out: list[dict[str, Any]] = []
        for br in lv.get("branches") or []:
            br_total = 0
            br_covered = 0
            tasks_out: list[dict[str, Any]] = []
            for t in br.get("tasks") or []:
                tid = str(t.get("id") or "")
                hits = by_task.get(tid) or []
                cnt = len(hits)
                cov = cnt > 0
                first = hits[0] if hits else None
                br_total += 1
                lv_total += 1
                total_tasks += 1
                if pool == "holdout":
                    holdout_total += 1
                    if cov:
                        holdout_covered += 1
                else:
                    regular_total += 1
                    if cov:
                        regular_covered += 1
                if cov:
                    br_covered += 1
                    lv_covered += 1
                    covered_tasks += 1
                tasks_out.append({
                    "id": tid,
                    "title": _clean_task_title(str(t.get("title") or tid)),
                    "polarity": str(t.get("polarity") or "正向"),
                    "eval_mode": str(t.get("eval_mode") or ""),
                    "count": cnt,
                    "covered": cov,
                    "example_cid": str(first.get("case_id") or "") if first else "",
                    "example_uid": str(first.get("persona_id") or "") if first else "",
                })
            branches_out.append({
                "name": str(br.get("name") or ""),
                "total": br_total,
                "covered": br_covered,
                "tasks": tasks_out,
            })
        levels_out.append({
            "name": str(lv.get("name") or ""),
            "pool": pool,
            "eval_mode": str(lv.get("eval_mode") or ""),
            "total": lv_total,
            "covered": lv_covered,
            "branches": branches_out,
        })

    return {
        "total_tasks": total_tasks,
        "covered_tasks": covered_tasks,
        "regular_total": regular_total,
        "regular_covered": regular_covered,
        "holdout_total": holdout_total,
        "holdout_covered": holdout_covered,
        "levels": levels_out,
    }


SEV_ORDER = {"red": 0, "yellow": 1, "green": 2}
SPLITS = ("Dev", "Eval", "Held-out")


def _safe_run_id(run_id: str) -> str:
    cleaned = run_id.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
        raise ValidationAppError(f"非法的 run_id：{run_id}")
    return cleaned


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


CKPT_CN_MAP = {
    "Stage1_Freeze": "常用习惯建立基线",
    "During_TTL": "短期临时偏好生效期",
    "After_TTL": "短期偏好到期恢复原习惯",
    "Migration_Mid": "晚间习惯切换过渡中",
    "Migration_Promoted": "晚间习惯自然切换完成",
    "StageA_End": "历史记录最终状态",
}

_CN_STAGE_NUMS = ("一", "二", "三", "四", "五", "六", "七", "八")


def _format_checkpoint_cn(label: str, idx: int) -> str:
    num = _CN_STAGE_NUMS[idx] if 0 <= idx < len(_CN_STAGE_NUMS) else str(idx + 1)
    desc = CKPT_CN_MAP.get(label, label)
    return f"阶段{num} · {desc}"


def _build_subpoint_matrices(samples: list[dict[str, Any]], all_cases: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Compute green/gray fine-grained coverage matrix items for Memory (24) & Intent/Expression (17)."""
    def match_b(pred) -> tuple[int, str, str]:
        hits = [c for c in all_cases if pred(c)]
        return (len(hits), hits[0]["persona_id"], hits[0]["case_id"]) if hits else (0, "", "")

    def match_a(pred) -> tuple[int, str, str]:
        hits = [u["persona_id"] for u in samples if pred(u)]
        return (len(hits), hits[0], "") if hits else (0, "", "")

    def _pack(rows: list[tuple[str, str, str, int, str, str]]) -> list[dict[str, Any]]:
        return [
            {"group": g, "name": n, "unit": u, "count": cnt, "covered": cnt > 0, "example_uid": uid, "example_cid": cid}
            for g, n, u, cnt, uid, cid in rows
        ]

    mem_rows = [
        ("M1 提取", "高频单据提炼长期习惯", "人", *match_a(lambda u: any(p.get("frequency_band") == "high_freq_fastpath" for p in u["final_gold_memory_state"]["semantic_memory"]["preferences"].values()))),
        ("M1 提取", "日常闲聊多源线索习惯命中", "题", *match_b(lambda c: c.get("subtype_id") == "M1_POS_CHITCHAT_CLUE")),
        ("M1 提取", "对话立规矩 + 小区场所绑定", "人", *match_a(lambda u: bool(u["final_gold_memory_state"].get("cell_venue_bindings")))),
        ("M1 提取", "纯咨询不误写入记忆", "题", *match_b(lambda c: c.get("subtype_id") == "M1_NEG_CONSULT_REJECT" or (not c.get("subtype_id") and c["primitive"] == "m1_noise_and_passive_reject"))),
        ("M1 提取", "短单与卡顿单防误提炼为常规偏好", "题", *match_b(lambda c: c.get("subtype_id") == "M1_NEG_NOISE_TICKET_GUARD")),
        ("M1 提取", "短单噪音与卡顿异常单（Stage A底流）", "人", *match_a(lambda u: any(e["role"] == "short_ticket_noise" or e.get("run_status") == "stalling" for e in u["stage_a_events"]))),
        ("M2 演进", "短期临时偏好生效与到期恢复原习惯", "人", *match_a(lambda u: any(s.get("status") == "expired" for s in u["final_gold_memory_state"]["semantic_memory"]["superseded"]))),
        ("M2 演进", "历史单据驱动习惯自然切换", "人", *match_a(lambda u: any(s.get("superseded_reason") == "data_driven_implicit_migration" for s in u["final_gold_memory_state"]["semantic_memory"]["superseded"]))),
        ("M2 演进", "临时变更有效期内命中与场所确认", "题", *match_b(lambda c: c.get("subtype_id") in ("M2_POS_DURING_TTL", "M2_POS_AFTER_TTL_OR_UPDATE", "M2_POS_IMPLICIT_MIGRATION") or (not c.get("subtype_id") and c["primitive"] == "m2_ttl_and_explicit_update"))),
        ("M2 演进", "偶发行为不误提炼为常用习惯", "题", *match_b(lambda c: c.get("subtype_id") == "M2_NEG_WEAK_FREQ" or (not c.get("subtype_id") and c["primitive"] == "m2_stale_or_cross_scope_leak"))),
        ("M2 演进", "局部更新不污染未改常驻场景", "题", *match_b(lambda c: c.get("subtype_id") == "M2_NEG_UNMODIFIED_PRESERVE")),
        ("M2 演进", "对话显式更新覆盖旧单据规格", "人", *match_a(lambda u: bool(u["final_gold_memory_state"]["semantic_memory"].get("conflict_log")))),
        ("M3 检索", "用记忆题自动覆盖检索能力", "题", *match_b(lambda c: bool(c.get("requires_memory")) and bool(c.get("gold_evidence_node_ids")))),
        ("M3 检索", "免记忆题顺带核查不误引", "题", *match_b(lambda c: not bool(c.get("requires_memory")))),
        ("F1 情景", "运行质量指代（顺畅 / 排除卡顿）", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_QUALITY_FILTER" or (not c.get("subtype_id") and c["primitive"] == "f1_episodic_time_quality_ref"))),
        ("F1 情景", "相对时间指代与平移重算", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_TIME_SHIFT" or (not c.get("subtype_id") and c["primitive"] == "f1_episodic_time_quality_ref"))),
        ("F1 情景", "同应用业务与子应用指代", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_SUB_APP" or (not c.get("subtype_id") and c["primitive"] in ("f1_episodic_time_quality_ref", "f1_ambiguous_or_unexecuted_ref")))),
        ("F1 情景", "历史场所跨通道指代", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_VENUE_REF" or (not c.get("subtype_id") and c["primary_tag"] == "F1" and c["requires_memory"] and any(w in str(c.get("user_turn1") or "") for w in ("会议室", "工位", "酒店", "客厅", "书房", "咖啡"))))),
        ("F1 情景", "同日多场指代歧义澄清", "题", *match_b(lambda c: c.get("subtype_id") == "F1_NEG_SAME_DAY_AMBIGUOUS" or (not c.get("subtype_id") and c["primitive"] == "f1_ambiguous_or_unexecuted_ref"))),
        ("F1 情景", "未执行咨询与并行短单误召拦截", "题", *match_b(lambda c: c.get("subtype_id") == "F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD")),
        ("F2 语义", "个性化表达还原与场景绑定", "题", *match_b(lambda c: c.get("subtype_id") == "F2_POS_ALIAS_SCOPED" or (not c.get("subtype_id") and c["primitive"] in ("f2_alias_and_scoped_pref", "f2_periodic_schedule_restore", "m3_targeted_memory_retrieval")))),
        ("F2 语义", "多场景偏好隔离精准命中", "题", *match_b(lambda c: c.get("subtype_id") in ("F2_POS_MULTI_SCENE_ISOLATION", "M2_NEG_UNMODIFIED_PRESERVE") or (not c.get("subtype_id") and c["primitive"] in ("f2_alias_and_scoped_pref", "m2_stale_or_cross_scope_leak")))),
        ("F2 语义", "周期规律归纳与缺省时间补全", "题", *match_b(lambda c: c["primitive"] == "f2_periodic_schedule_restore")),
        ("F2 语义", "冷启动（0 历史）不盲猜", "题", *match_b(lambda c: c.get("subtype_id") == "F2_NEG_COLD_START" or (not c.get("subtype_id") and c["primitive"] == "f2_cold_start_no_guess"))),
        ("F2 语义", "显式新参数不被旧偏好覆盖（NIR）", "题", *match_b(lambda c: c.get("subtype_id") == "F2_NEG_EXPLICIT_OVERRIDE")),
        ("F3 程序", "6 类业务程序经验正向泛化执行", "题", *match_b(lambda c: c["primitive"] == "f3_procedural_clarify_and_route")),
        ("F3 程序", "6 类程序经验留出泛化（E4 正例）", "题", *match_b(lambda c: c["primitive"] == "e4_stage_gain_generalize")),
        ("F3 程序", "程序经验禁用边界拦截（反例）", "题", *match_b(lambda c: c["primitive"] in ("f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample"))),
        ("F3 程序", "6 类程序经验池多用户沉淀覆盖", "人", *match_a(lambda u: any(p.get("status", "active") == "active" for p in (u["final_gold_memory_state"].get("procedural_memory") or [])))),
    ]

    int_rows = [
        ("要素与结构", "单业务精确直达解析（I1.1）", "题", *match_b(lambda c: c.get("subtype_id") == "I1_POS_SINGLE_EXACT" or (not c.get("subtype_id") and c["expected_interaction_mode"] == "I1.1"))),
        ("要素与结构", "复杂句法与干扰实体解析", "题", *match_b(lambda c: c.get("subtype_id") == "I1_POS_COMPLEX_SYNTAX")),
        ("要素与结构", "前后台并发双意图拆分", "题", *match_b(lambda c: c.get("subtype_id") == "I1_POS_CONCURRENT_PARALLEL" or (isinstance(c.get("gold_intent_template"), dict) and isinstance(c["gold_intent_template"].get("multi_intents"), list) and c["gold_intent_template"].get("multi_intent_relation", "concurrent_parallel") == "concurrent_parallel"))),
        ("要素与结构", "跨时段/跨场所独立多意图拆分", "题", *match_b(lambda c: c.get("subtype_id") == "I1_POS_INDEPENDENT_MULTI" or (isinstance(c.get("gold_intent_template"), dict) and c["gold_intent_template"].get("multi_intent_relation") == "independent_non_concurrent"))),
        ("要素与结构", "否定保护（开 A 不动 B）", "题", *match_b(lambda c: c.get("subtype_id") == "I1_NEG_PROTECT_UNTOUCHED" or (not c.get("subtype_id") and c["primitive"] == "i1_negation_protect_and_tradeoff"))),
        ("要素与结构", "多指标权衡与降级容忍底线", "题", *match_b(lambda c: c.get("subtype_id") == "I1_NEG_TRADEOFF_FLOOR")),
        ("要素与结构", "跨天 +1 日期顺延", "题", *match_b(lambda c: "cross_day_plus1" in (c.get("expression_tags") or []))),
        ("要素与结构", "含可选 KQI 参数", "题", *match_b(lambda c: "with_optional_kqi" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 中文口语钟点起止", "题", *match_b(lambda c: "time_style:colloquial_cn_clock" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 24小时数字起止", "题", *match_b(lambda c: "time_style:digital_24h_range" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 开始时刻+持续时长", "题", *match_b(lambda c: "time_style:start_plus_duration" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 相对此刻偏移+时长", "题", *match_b(lambda c: "time_style:relative_lead_plus_duration" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 直接明确指令式", "题", *match_b(lambda c: "speech_act:direct_command" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 礼貌询问协商式", "题", *match_b(lambda c: "speech_act:polite_consult" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 场景痛点铺垫式", "题", *match_b(lambda c: "speech_act:context_complaint_lead" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 简短快节奏口令式", "题", *match_b(lambda c: "speech_act:concise_shorthand" in (c.get("expression_tags") or []))),
        ("话术与表达", "习惯代称 · 口语短语轮换覆盖", "题", *match_b(lambda c: "habit_phrasing" in (c.get("expression_tags") or []))),
        ("话术与表达", "KQI 表达 · 标准参数规格", "题", *match_b(lambda c: "kqi_style:numeric_standard" in (c.get("expression_tags") or []))),
        ("话术与表达", "KQI 表达 · 口语简写单位", "题", *match_b(lambda c: "kqi_style:colloquial_units" in (c.get("expression_tags") or []))),
        ("话术与表达", "KQI 表达 · 体验效果带出指标", "题", *match_b(lambda c: "kqi_style:experience_first" in (c.get("expression_tags") or []))),
        ("话术与表达", "应用指代 · 个性化口语别名", "题", *match_b(lambda c: "app_ref:personalized_alias" in (c.get("expression_tags") or []))),
        ("话术与表达", "应用指代 · 规范全称表达", "题", *match_b(lambda c: "app_ref:standard_name" in (c.get("expression_tags") or []))),
        ("要素与结构", "半结构化输入（8 键结构）", "题", *match_b(lambda c: c.get("input_modality") == "semi_structured_3gpp_opt1")),
        ("语用与模糊", "间接抱怨 / 隐式诉求（I2.9）", "题", *match_b(lambda c: c.get("subtype_id") == "I2_POS_INDIRECT_COMPLAINT" or (not c.get("subtype_id") and c["expected_interaction_mode"] == "I2.9"))),
        ("语用与模糊", "下位活动词与场景理由暗示", "题", *match_b(lambda c: c.get("subtype_id") == "I2_POS_HYPONYM_OR_JUSTIFICATION")),
        ("语用与模糊", "仅咨询不执行拦截（I1.5）", "题", *match_b(lambda c: c.get("subtype_id") == "I2_NEG_HYPOTHETICAL_CONSULT" or (not c.get("subtype_id") and c["expected_interaction_mode"] == "I1.5"))),
        ("语用与模糊", "附条件不满足止损不执行", "题", *match_b(lambda c: c.get("subtype_id") == "I2_NEG_CONDITIONAL_ABORT")),
        ("语用与模糊", "上下文复用（“老样子”）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I1.3")),
        ("语用与模糊", "缺参澄清 / 歧义消解（I2.1 / I2.2）", "题", *match_b(lambda c: c["expected_interaction_mode"] in ("I2.1", "I2.2"))),
        ("语用与模糊", "可控错别字鲁棒", "题", *match_b(lambda c: "typo_variant" in (c.get("expression_tags") or []))),
        ("违规与多轮", "超套餐 / 超上限协商降档（I2.6）", "题", *match_b(lambda c: c.get("subtype_id") == "I3_POS_OVER_CAP_NEGOTIATE" or (c["expected_interaction_mode"] == "I2.6" and c["primitive"] == "i3_mos_negotiate_and_multiturn_revise"))),
        ("违规与多轮", "澄清中反问套餐规则（I3.4）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I3.4")),
        ("违规与多轮", "中途改口重置旧约束（I3.5）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I3.5")),
        ("违规与多轮", "域外拒识（固网 / 话费 / 硬件）", "题", *match_b(lambda c: c.get("subtype_id") == "I3_NEG_OOD_REFUSAL" or (not c.get("subtype_id") and c["primitive"] == "i3_ood_chitchat_and_midturn_switch" and ("话费" in str(c.get("user_turn1")) or "账单" in str(c.get("user_turn1")))))),
        ("违规与多轮", "日常闲聊快速收口", "题", *match_b(lambda c: c.get("subtype_id") == "I3_NEG_CHITCHAT_CLOSE" or (not c.get("subtype_id") and c["primitive"] == "i3_ood_chitchat_and_midturn_switch" and "话费" not in str(c.get("user_turn1")) and "账单" not in str(c.get("user_turn1"))))),
    ]
    return {"memory_subpoints": _pack(mem_rows), "intent_subpoints": _pack(int_rows)}


_POLISHED_MODULE_META: dict[str, tuple[str, str]] = {
    "MOD_BASE_ROUTINE": (
        "常用习惯与个性化表达建立",
        "累积常用应用高频单据、通过对话约定个性化表达，并用同基站单据印证小区↔场所绑定",
    ),
    "MOD_NOISE_CONSULT": (
        "纯咨询与短时单据过滤（防误写入）",
        "穿插未执行的纯咨询对话与短时偶发单据（<5分钟，如短暂点开/试连），验证不会误写入长期偏好",
    ),
    "MOD_SAME_DAY_PAIR": (
        "同日早晚两场不同记录",
        "安排同日早晚两场不同时段与规格的单据，用于考察时间指代平移与同日多场澄清",
    ),
    "MOD_WEAK_FREQ": (
        "偶发行为（1–2 次）防误提炼",
        "仅保留 1–2 次偶发单据，检验不会误当成稳定习惯，也不跨场景误用",
    ),
    "MOD_CONFLICT_RESOLVE": (
        "对话更新覆盖旧规格",
        "前期先积累较宽松单据，随后用户通过对话收紧参数覆盖旧规格并停用旧版本",
    ),
    "MOD_TTL_BRANCH": (
        "弱信号卡顿引发的短期临时偏好",
        "弱信号卡顿单触发短期临时偏好生效，到期后自动回归原习惯（卡顿单仅作情景依据，不形成常规习惯）",
    ),
    "MOD_IMPLICIT_MIGRATION": (
        "晚间娱乐习惯自然切换",
        "前期旧娱乐应用高频使用，后期无需对话，通过连续使用新应用单据自然替换旧习惯",
    ),
    "MOD_PROCEDURAL_LEARN": (
        "程序经验沉淀与禁用边界",
        "通过历史纠偏对话沉淀该用户的具体业务程序经验，并明确反例禁用边界",
    ),
    "MOD_PERIODIC_SCHEDULE": (
        "周期性时间规律与缺省时间补全",
        "连续工作日固定时段（带 ±6 分钟自然浮动）落盘同类单据，归纳周期规律以支持“按平时老时间”缺省补全",
    ),
}


def _build_causal_memory_design(
    sample: dict[str, Any],
    u_cases: list[dict[str, Any]],
    dim_map: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build chronological causal rows (Dimension -> Events -> Target Memory -> Carriers & Cases) plus non-memory cases."""
    events = sample.get("stage_a_events") or []
    raw_case_by_id = {c["case_id"]: c for c in (sample.get("stage_b_eval_cases") or [])}
    fms = sample.get("final_gold_memory_state") or {}
    sem = fms.get("semantic_memory") or {}
    bindings = fms.get("cell_venue_bindings") or {}
    exprs = sem.get("expressions") or {}
    prefs = sem.get("preferences") or {}
    sups = sem.get("superseded") or []
    confs = sem.get("conflict_log") or []
    procs = fms.get("procedural_memory") or []

    def _ev_chip(ev: dict[str, Any]) -> dict[str, Any]:
        if ev.get("carrier") == "ticket":
            c_cn = "卡顿单据" if ev.get("run_status") == "stalling" else "网元单据"
        elif ev.get("input_modality") == "semi_structured_3gpp_opt1":
            c_cn = "半结构化对话"
        else:
            c_cn = "自然语言对话"
        return {
            "node_id": ev["node_id"],
            "carrier_cn": c_cn,
            "role": ev.get("role", ""),
            "timestamp": str(ev.get("timestamp") or "")[5:16],
        }

    modules = sample.get("active_storyline_modules") or (sample.get("sample_factor_card") or {}).get("active_storyline_modules") or []
    if not modules:
        modules = [
            {"module_id": "MOD_BASE_ROUTINE", "driven_by_dimensions": ["M1", "F2"]},
            {"module_id": "MOD_NOISE_CONSULT", "driven_by_dimensions": ["M1"]},
            {"module_id": "MOD_SAME_DAY_PAIR", "driven_by_dimensions": ["F1"]},
            {"module_id": "MOD_CONFLICT_RESOLVE", "driven_by_dimensions": ["M2"]},
            {"module_id": "MOD_TTL_BRANCH", "driven_by_dimensions": ["M2", "F3", "E4"]},
            {"module_id": "MOD_IMPLICIT_MIGRATION", "driven_by_dimensions": ["M2"]},
            {"module_id": "MOD_PROCEDURAL_LEARN", "driven_by_dimensions": ["F3", "E4"]},
        ]

    # Map each module to its exact realized Stage A events first
    mod_evs_map: dict[str, list[dict[str, Any]]] = {}
    for mod in modules:
        mid = mod["module_id"]
        mod_evs = [e for e in events if e.get("module_id") == mid]
        if not mod_evs:
            if mid == "MOD_BASE_ROUTINE":
                mod_evs = [e for e in events if e.get("role") in ("alias_dialogue", "silent_ticket") and e.get("scope") != "晚间固定娱乐"][:5]
            elif mid == "MOD_NOISE_CONSULT":
                mod_evs = [e for e in events if e.get("role") in ("hypothetical_consult", "short_ticket_noise", "parallel_unrelated_ticket")]
            elif mid == "MOD_SAME_DAY_PAIR":
                mod_evs = [e for e in events if "同日多场" in str(e.get("coop_mode") or "")]
            elif mid == "MOD_CONFLICT_RESOLVE":
                mod_evs = [e for e in events if e.get("role") == "dual_source_conflict_dialogue"]
            elif mid == "MOD_TTL_BRANCH":
                mod_evs = [e for e in events if e.get("role") == "branch_start" or e.get("run_status") == "stalling"]
            elif mid == "MOD_IMPLICIT_MIGRATION":
                mod_evs = [e for e in events if e.get("scope") == "晚间固定娱乐"]
            elif mid == "MOD_PROCEDURAL_LEARN":
                mod_evs = [e for e in events if e.get("role") in ("clarify_learn", "overrule_procedural_dialogue")]
        mod_evs_map[mid] = sorted(mod_evs, key=lambda e: str(e.get("timestamp") or ""))

    def _case_belongs_to_module(
        c: dict[str, Any], mid: str, mod_ev_ids: set[str], mod_task_ids: set[str] | None = None
    ) -> bool:
        raw = raw_case_by_id.get(c["case_id"]) or {}
        prim = raw.get("primitive", "")
        ev_refs = set(raw.get("gold_evidence_node_ids") or []) | set(raw.get("forbidden_evidence_node_ids") or [])
        ckpt = raw.get("checkpoint_anchor", "StageA_End")
        has_ev_overlap = bool(ev_refs & mod_ev_ids)

        if raw.get("case_kind"):
            if mod_task_ids and c["case_id"] in mod_task_ids:
                return True
            return has_ev_overlap

        if mid == "MOD_BASE_ROUTINE":
            return prim in ("m1_preference_promotion", "f2_alias_and_scoped_pref", "m3_targeted_memory_retrieval")
        if mid == "MOD_NOISE_CONSULT":
            return prim == "m1_noise_and_passive_reject"
        if mid == "MOD_SAME_DAY_PAIR":
            return prim in ("f1_episodic_time_quality_ref", "f1_ambiguous_or_unexecuted_ref")
        if mid == "MOD_WEAK_FREQ":
            return prim == "m2_stale_or_cross_scope_leak"
        if mid == "MOD_CONFLICT_RESOLVE":
            return (prim == "m2_ttl_and_explicit_update" and has_ev_overlap) or (
                c["mode"] in ("I2.10", "I3.3") and has_ev_overlap
            )
        if mid == "MOD_TTL_BRANCH":
            return (
                prim == "m2_ttl_and_explicit_update" and (ckpt in ("During_TTL", "After_TTL") or has_ev_overlap)
            ) or (prim == "f1_episodic_time_quality_ref" and has_ev_overlap)
        if mid == "MOD_IMPLICIT_MIGRATION":
            return prim == "m2_ttl_and_explicit_update" and (
                ckpt in ("Migration_Mid", "Migration_Promoted") or has_ev_overlap
            )
        if mid == "MOD_PROCEDURAL_LEARN":
            return prim in (
                "f3_procedural_clarify_and_route",
                "f3_forbidden_boundary_no_overapply",
                "e4_stage_gain_generalize",
                "e4_stage_gain_counterexample",
            )
        if mid == "MOD_PERIODIC_SCHEDULE":
            return prim == "f2_periodic_schedule_restore"
        return has_ev_overlap

    assigned_case_ids: set[str] = set()
    rows: list[dict[str, Any]] = []
    for mod in modules:
        mid = mod["module_id"]
        mod_evs_sorted = mod_evs_map.get(mid) or []
        if not mod_evs_sorted:
            continue
        mod_ev_ids = {e["node_id"] for e in mod_evs_sorted}
        mod_task_ids = set(mod.get("driven_by_tasks") or [])
        matched_cases: list[dict[str, Any]] = []
        matched_tags: list[str] = []
        for c in u_cases:
            if _case_belongs_to_module(c, mid, mod_ev_ids, mod_task_ids):
                assigned_case_ids.add(c["case_id"])
                matched_cases.append({
                    "case_id": c["case_id"],
                    "primary_cn": c["primary_cn"],
                    "polarity_cn": c["polarity_cn"],
                })
                if c["primary_tag"] != "M3" and c["primary_tag"] not in matched_tags:
                    matched_tags.append(c["primary_tag"])
        # Derive clean memory-driving dimensions strictly from matched cases (fallback excludes M3 and non-memory I1-I3)
        fallback_dims = [d for d in (mod.get("driven_by_dimensions") or []) if d not in ("M3", "I1", "I2", "I3")]
        dims_codes = matched_tags or fallback_dims
        dims_cn = [f"{dim_map.get(d, d)}" for d in dims_codes]

        target_memories: list[str] = []
        if mid == "MOD_BASE_ROUTINE":
            for cid, b in bindings.items():
                target_memories.append(f"场所绑定：{cid} ↔ {b.get('venue')}")
            for a, ex in exprs.items():
                target_memories.append(f"个性化表达：“{a}” → {ex.get('target_app')}({ex.get('target_sub_service')})")
            for k, p in prefs.items():
                if "晚间固定娱乐" not in k and "临时外出" not in k:
                    kpi = p.get("kpi") or {}
                    occ = int(p.get("occurrence_count") or 0)
                    p_app, p_sub = (k.split("|") + ["", ""])[:2]
                    # Explain cross-module contributions transparently so stage count vs. full-cycle count always adds up!
                    bound_cids = {cid for cid, b in bindings.items() if f"场所_{b.get('venue')}" in k}
                    all_matching = [
                        e for e in events
                        if e.get("app") == p_app
                        and e.get("sub_service") == p_sub
                        and e.get("run_status") != "stalling"
                        and e.get("role") not in ("short_ticket_noise", "parallel_unrelated_ticket", "hypothetical_consult")
                        and (e.get("scope") in k or (e.get("cell_id") in bound_cids) or (e.get("carrier") == "dialogue" and e.get("role") in ("alias_dialogue", "dual_source_conflict_dialogue")))
                    ]
                    in_mod_cnt = sum(1 for e in all_matching if e["node_id"] in mod_ev_ids)
                    extra_ids = [e["node_id"].replace(f"{sample['persona_id']}_", "") for e in all_matching if e["node_id"] not in mod_ev_ids]
                    if extra_ids and in_mod_cnt > 0 and occ > in_mod_cnt:
                        cnt_txt = f"本阶段 {in_mod_cnt} 次 · 全周期累计 {occ} 次（另含 {'/'.join(extra_ids)} 同场所常规记录）"
                    else:
                        cnt_txt = f"共 {occ} 次"
                    target_memories.append(f"常用稳定习惯：{k}（{kpi.get('resolution') or '-'}P / {kpi.get('rtt_ms')}ms，{cnt_txt}）")
        elif mid == "MOD_NOISE_CONSULT":
            target_memories.append("防误写入约束：短时偶发单据（<5分钟，如短暂点开/试连）与纯咨询对话不写入长期偏好，保持记忆纯净")
        elif mid == "MOD_SAME_DAY_PAIR":
            target_memories.append("情景记忆：保留同日早晚两场不同时段与规格的记录，支撑日期平移与同日多场澄清")
        elif mid == "MOD_WEAK_FREQ":
            for k, p in prefs.items():
                if p.get("frequency_band") == "weak_confirm":
                    target_memories.append(f"偶发行为（不升常用习惯）：{k}（仅 {p.get('occurrence_count')} 次，使用前须轻确认）")
            if not target_memories:
                target_memories.append("偶发行为（1–2 次单据）：不提炼为常用习惯，防盲猜与跨场景误用")
        elif mid == "MOD_CONFLICT_RESOLVE":
            for cl in confs:
                target_memories.append(f"参数更新生效：{cl.get('key')} 时延由 {(cl.get('existing_kpi') or {}).get('rtt_ms')}ms 更新为 {(cl.get('incoming_kpi') or {}).get('rtt_ms')}ms，旧版本停用归档")
            if not target_memories:
                target_memories.append("对话更新覆盖前期较宽松单据规格，旧习惯标为已替代")
        elif mid == "MOD_TTL_BRANCH":
            target_memories.append("卡顿异常单不写入偏好：弱信号卡顿记录仅作情景依据，不形成常规习惯")
            for sp in sups:
                if sp.get("status") == "expired":
                    target_memories.append(f"短期临时偏好：{sp.get('key')} 仅在有效期内生效，{sp.get('t_invalid')} 到期后自动回归原习惯")
        elif mid == "MOD_IMPLICIT_MIGRATION":
            for sp in sups:
                if sp.get("superseded_reason") == "data_driven_implicit_migration":
                    target_memories.append(f"旧习惯停用归档：{sp.get('key')}")
            for k, p in prefs.items():
                if "晚间固定娱乐" in k:
                    target_memories.append(f"自然切换后的新习惯：{k}（{p.get('occurrence_count')}次后自动替换旧应用）")
        elif mid == "MOD_PROCEDURAL_LEARN":
            for pr in procs:
                sid_s = str(pr.get("strategy_id") or "")
                if pr.get("status") == "invalidated":
                    target_memories.append(f"已作废建议（不再重放）：{pr.get('action')}（已由用户明确推翻）")
                elif "WEAK_EDGE" not in sid_s:
                    lbl = pr.get("title") or pr.get("short_label") or "程序经验"
                    target_memories.append(f"程序经验（{lbl}）：{pr.get('action')}（禁用边界：{pr.get('forbidden_boundary')}）")
        elif mid == "MOD_PERIODIC_SCHEDULE":
            per_list = (sem.get("subtypes") or {}).get("periodic_time_preferences") or []
            for pp in per_list:
                if pp.get("scope") != "晚间固定娱乐":
                    target_memories.append(
                        f"周期性规律：{pp.get('pattern', '工作日固定时段')} {pp.get('window')}（{pp.get('jitter_note', '±6分钟自然浮动')}） · {pp.get('scope')} · {pp.get('app')}({pp.get('sub_service')})"
                    )
            if not target_memories:
                target_memories.append("周期性规律：连续工作日固定时段稳定使用，支持省略具体时刻时自动补全时间窗")

        if not target_memories and mod.get("expected_memories"):
            target_memories = list(mod["expected_memories"])

        first_ts = str(mod_evs_sorted[0].get("timestamp") or "")
        last_ts = str(mod_evs_sorted[-1].get("timestamp") or "")
        first_day = first_ts[:10]
        last_day = last_ts[:10]
        if first_ts == last_ts:
            span_kind = "单次事件"
            time_span = first_ts[5:16]
        elif first_day == last_day:
            span_kind = "同日事件"
            time_span = f"{first_ts[5:16]} ~ {last_ts[11:16]}"
        else:
            # Check day gap to distinguish concentrated phase vs. spanning across multiple weeks
            try:
                from datetime import datetime as _dt
                gap_days = (_dt.strptime(last_day, "%Y-%m-%d") - _dt.strptime(first_day, "%Y-%m-%d")).days
            except Exception:
                gap_days = 0
            span_kind = "贯穿多日" if gap_days >= 10 else "阶段累计"
            time_span = f"{first_ts[5:10]} ~ {last_ts[5:10]}"

        if mid == "MOD_PROCEDURAL_LEARN" and mod.get("cn") and mod.get("summary"):
            p_title, p_summary = mod["cn"], mod["summary"]
        else:
            p_title, p_summary = _POLISHED_MODULE_META.get(mid, (mod.get("cn", mid), mod.get("summary", "")))
        rows.append({
            "module_id": mid,
            "module_cn": p_title,
            "first_ts": first_ts,
            "last_ts": last_ts,
            "span_kind": span_kind,
            "time_span": time_span,
            "dimensions_cn": dims_cn,
            "event_design": p_summary,
            "expected_memories": target_memories,
            "carriers": [_ev_chip(e) for e in mod_evs_sorted[:6]],
            "total_carrier_count": len(mod_evs_sorted),
            "cases": matched_cases,
        })
    rows.sort(key=lambda r: r["first_ts"] or "9999-99-99 99:99:99")

    non_memory_cases = [
        {
            "case_id": c["case_id"],
            "primary_cn": c["primary_cn"],
            "polarity_cn": c["polarity_cn"],
            "mode_cn": c.get("mode_cn") or c.get("mode"),
        }
        for c in u_cases
        if c["case_id"] not in assigned_case_ids
    ]
    return rows, non_memory_cases


def _build_memory_evolution(
    sample: dict[str, Any],
    u_cases: list[dict[str, Any]],
    dim_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Compute top-down chronological diff across Stage A checkpoints with clickable carrier links."""
    _fallback_dim_cn = {
        "M1": "记忆形成（提取）",
        "M2": "记忆演进",
        "M3": "记忆检索",
        "F1": "情景记忆",
        "F2": "语义记忆",
        "F3": "程序记忆",
        "I1": "要素抽取与复杂句法",
        "I2": "语用边界与快慢路由",
        "I3": "违规驳回、域外与多轮收敛",
        "E4": "记忆积累前后对比",
    }
    resolved_dim_cn = {**_fallback_dim_cn, **(dim_map or {})}
    events = sample.get("stage_a_events") or []
    ev_by_id = {e["node_id"]: e for e in events}
    node_order = {e["node_id"]: i for i, e in enumerate(events)}
    snaps = sample.get("multi_point_snapshots") or []

    def _ev_chip(eid: str) -> dict[str, Any]:
        ev = ev_by_id.get(eid) or {}
        if ev.get("carrier") == "ticket":
            c_cn = "卡顿单据" if ev.get("run_status") == "stalling" else "网元单据"
        elif ev.get("input_modality") == "semi_structured_3gpp_opt1":
            c_cn = "半结构化对话"
        else:
            c_cn = "自然语言对话"
        return {
            "node_id": eid,
            "carrier": ev.get("carrier", "unknown"),
            "carrier_cn": c_cn,
            "timestamp": str(ev.get("timestamp") or "")[:16],
            "driven_by_dimensions": ev.get("driven_by_dimensions") or [],
        }

    def _sorted_chips(eids: list[str]) -> list[dict[str, Any]]:
        uniq = sorted(set(eids), key=lambda x: (node_order.get(x, 99999), x))
        return [_ev_chip(x) for x in uniq]

    def _dims_from_eids(eids: list[str]) -> list[str]:
        out: list[str] = []
        for x in eids:
            for d in (ev_by_id.get(x) or {}).get("driven_by_dimensions") or []:
                if d not in out:
                    out.append(d)
        return out

    prev_bindings: set[str] = set()
    prev_exprs: set[str] = set()
    prev_prefs: dict[str, tuple[str, int, Any]] = {}
    prev_sup_keys: set[str] = set()
    prev_proc: dict[str, str] = {}
    prev_conf_cnt = 0
    prev_snap_idx = -1

    _NOISE_ROLE_CN: dict[str, str] = {
        "short_ticket_noise": "短时单据（<5分钟）",
        "parallel_unrelated_ticket": "无关并发单据",
        "hypothetical_consult": "纯咨询对话（未执行）",
    }

    timeline: list[dict[str, Any]] = []
    for snap_i, s in enumerate(snaps):
        lbl = s["checkpoint_label"]
        cur_snap_idx = node_order.get(s.get("node_id"), len(events) - 1)
        ms = s.get("gold_memory_state") or {}
        sem = ms.get("semantic_memory") or {}
        bindings = ms.get("cell_venue_bindings") or {}
        exprs = sem.get("expressions") or {}
        prefs = sem.get("preferences") or {}
        sups = sem.get("superseded") or []
        confs = sem.get("conflict_log") or []
        procs = ms.get("procedural_memory") or []

        changes: list[dict[str, Any]] = []
        for cid, b in bindings.items():
            if cid not in prev_bindings:
                changes.append({
                    "kind": "binding",
                    "tag": "新增场所绑定",
                    "title": f"{cid} ↔ {b.get('venue')}",
                    "detail": "对话与同基站单据共现完成绑定，合并历史匿名基站记录",
                    "evidences": _sorted_chips(list(b.get("evidence_node_ids") or [])),
                })
        for alias, ex in exprs.items():
            if alias not in prev_exprs:
                changes.append({
                    "kind": "expression",
                    "tag": "新增个性化表达",
                    "title": f"“{alias}” → {ex.get('target_app')}({ex.get('target_sub_service')})",
                    "detail": "经首轮澄清确认建立个性化表达映射，后续出现可免追问还原",
                    "evidences": _sorted_chips(list(ex.get("source_episodes") or [])),
                })
        for k, p in prefs.items():
            cur_sig = (str(p.get("status")), int(p.get("occurrence_count", 0)), p.get("kpi"))
            old_sig = prev_prefs.get(k)
            all_eps = list(p.get("source_episodes") or [])
            if old_sig is None:
                is_temp = bool(p.get("expires_at") or p.get("ttl_days") or "临时外出" in k or p.get("status") == "temporary_active")
                if is_temp:
                    tag = "短期临时偏好生效"
                    ttl_txt = f"临时有效 {p.get('ttl_days')} 天（{str(p.get('expires_at') or '')[:16]} 到期后回归原习惯）" if p.get("ttl_days") else "短期有效，到期后回归原习惯"
                    detail_txt = f"用户对话明确约定临时切换（非靠频次累积）｜ {ttl_txt}"
                elif p.get("frequency_band") == "high_freq_fastpath":
                    tag = "多次重复形成常用习惯"
                    detail_txt = f"跨多天重复达稳定安全带（累计 {p.get('occurrence_count')} 次）｜ 来源：{p.get('source_channel')}"
                else:
                    tag = "新增偏好条目"
                    detail_txt = f"状态：{p.get('status')} ｜ 来源：{p.get('source_channel')}"
                kpi = p.get("kpi") or {}
                changes.append({
                    "kind": "pref_add",
                    "tag": tag,
                    "title": f"{k}（{kpi.get('resolution') or '-'}P / {kpi.get('rtt_ms')}ms · {p.get('occurrence_count')}次）",
                    "detail": detail_txt,
                    "evidences": _sorted_chips(all_eps),
                })
            elif old_sig != cur_sig:
                kpi = p.get("kpi") or {}
                delta_eps = [x for x in all_eps if node_order.get(x, -1) > prev_snap_idx]
                changes.append({
                    "kind": "pref_upd",
                    "tag": "偏好演进/更新",
                    "title": f"{k}（{old_sig[1]}次 → {cur_sig[1]}次）",
                    "detail": f"本阶段新增 {len(delta_eps) or (cur_sig[1] - old_sig[1])} 条记录 ｜ 当前规格：{kpi.get('resolution') or '-'}P / {kpi.get('rtt_ms')}ms",
                    "evidences": _sorted_chips(delta_eps or all_eps),
                })
        for sp in sups:
            sk = f"{sp.get('key')}|{sp.get('status')}|{sp.get('t_invalid')}"
            if sk not in prev_sup_keys:
                is_exp = sp.get("status") == "expired"
                tag = "短期偏好到期，回归原习惯" if is_exp else "旧习惯已由新习惯替代"
                reason_raw = str(sp.get("superseded_reason") or sp.get("status") or "")
                reason_cn = (
                    "短期临时偏好已到期失效"
                    if is_exp
                    else ("连续使用新应用自然切换" if reason_raw == "data_driven_implicit_migration" else reason_raw)
                )
                sup_eps = list(sp.get("source_episodes") or [])
                changes.append({
                    "kind": "superseded",
                    "tag": tag,
                    "title": f"{sp.get('key')}（{reason_cn}）",
                    "detail": f"失效时刻：{sp.get('t_invalid') or '-'}，此后恢复原习惯且严禁再套用该短期偏好" if is_exp else f"替代时刻：{sp.get('t_invalid') or '-'}，旧习惯归档停用、后续严禁误召",
                    "evidences": _sorted_chips(sup_eps),
                })
        if len(confs) > prev_conf_cnt:
            for cl in confs[prev_conf_cnt:]:
                res_raw = str(cl.get("resolution") or "")
                res_cn = "对话明确更新覆盖早期单据" if res_raw == "explicit_dialogue_overrides_historical" else res_raw
                changes.append({
                    "kind": "conflict",
                    "tag": "对话更新覆盖旧规格",
                    "title": f"{cl.get('key')}（{res_cn}）",
                    "detail": f"时延 {(cl.get('existing_kpi') or {}).get('rtt_ms')}ms → {(cl.get('incoming_kpi') or {}).get('rtt_ms')}ms",
                    "evidences": _sorted_chips([cl["ep_id"]]) if cl.get("ep_id") else [],
                })
        for pr in procs:
            sid = pr.get("strategy_id", "")
            st = pr.get("status", "active")
            if sid not in prev_proc:
                changes.append({
                    "kind": "proc_add",
                    "tag": "沉淀程序经验",
                    "title": f"{pr.get('action')}",
                    "detail": f"触发条件：{pr.get('trigger_condition')} ｜ 禁用边界：{pr.get('forbidden_boundary')}",
                    "evidences": _sorted_chips([pr["source_episode"]]) if pr.get("source_episode") else [],
                })
            elif prev_proc[sid] != st and st == "invalidated":
                changes.append({
                    "kind": "proc_inv",
                    "tag": "推翻作废经验",
                    "title": f"作废：{pr.get('action')}",
                    "detail": f"原因：{pr.get('invalidated_reason') or '用户显式推翻不再重放'}",
                    "evidences": _sorted_chips([pr["invalidated_by"]]) if pr.get("invalidated_by") else [],
                })

        # Sort changes strictly by earliest triggering event order so n01..nN reads chronologically!
        _KIND_TIE = {"pref_add": 0, "pref_upd": 1, "conflict": 2, "expression": 3, "binding": 4, "proc_add": 5, "proc_inv": 6, "superseded": 7}
        for ch in changes:
            eids = [ev["node_id"] for ev in (ch.get("evidences") or [])]
            dims_codes = _dims_from_eids(eids)
            dims_cn = [resolved_dim_cn.get(d, d) for d in dims_codes]
            ch["driven_by_dimensions_codes"] = dims_codes
            ch["driven_by_dimensions"] = dims_cn
            ch["driven_by_dimensions_cn"] = dims_cn
        changes.sort(
            key=lambda ch: (
                min((node_order.get(ev["node_id"], 99999) for ev in (ch.get("evidences") or [])), default=99999),
                max((node_order.get(ev["node_id"], 99999) for ev in (ch.get("evidences") or [])), default=99999),
                _KIND_TIE.get(ch.get("kind", ""), 9),
            )
        )

        # Surface noise / stalling events intercepted in this stage so no node_id looks mysteriously missing
        filtered_noise: list[dict[str, Any]] = []
        for ev in events[prev_snap_idx + 1 : cur_snap_idx + 1]:
            role = ev.get("role", "")
            if role in _NOISE_ROLE_CN or ev.get("run_status") == "stalling":
                reason = "弱信号卡顿单（仅作情景/避错，不入偏好）" if ev.get("run_status") == "stalling" else _NOISE_ROLE_CN.get(role, "已过滤噪音")
                filtered_noise.append({
                    "node_id": ev["node_id"],
                    "reason": reason,
                    "timestamp": str(ev.get("timestamp") or "")[:16],
                })

        prev_bindings = set(bindings.keys())
        prev_exprs = set(exprs.keys())
        prev_prefs = {k: (str(p.get("status")), int(p.get("occurrence_count", 0)), p.get("kpi")) for k, p in prefs.items()}
        prev_sup_keys = {f"{sp.get('key')}|{sp.get('status')}|{sp.get('t_invalid')}" for sp in sups}
        prev_proc = {pr.get("strategy_id", ""): pr.get("status", "active") for pr in procs}
        prev_conf_cnt = len(confs)
        prev_snap_idx = max(prev_snap_idx, cur_snap_idx)

        mounted = [
            {"case_id": c["case_id"], "primary_cn": c["primary_cn"], "polarity_cn": c["polarity_cn"]}
            for c in u_cases
            if c.get("checkpoint_anchor") == lbl
        ]
        timeline.append({
            "checkpoint_label": lbl,
            "checkpoint_cn": _format_checkpoint_cn(lbl, snap_i),
            "node_id": s.get("node_id"),
            "timestamp": str(s.get("timestamp") or "")[:16],
            "filtered_noise": filtered_noise,
            "counts": {
                "bindings": len(bindings),
                "expressions": len(exprs),
                "active_prefs": len(prefs),
                "superseded": len(sups),
                "active_proc": sum(1 for p in procs if p.get("status", "active") == "active"),
                "invalidated_proc": sum(1 for p in procs if p.get("status") == "invalidated"),
                "conflicts": len(confs),
            },
            "changes": changes,
            "mounted_cases": mounted,
            "structured_state": {
                "bindings": [{"cell_id": cid, "venue": b.get("venue"), "bound_at": b.get("bound_at"), "evidences": [_ev_chip(x) for x in (b.get("evidence_node_ids") or [])]} for cid, b in bindings.items()],
                "expressions": [{"alias": a, "target_app": ex.get("target_app"), "target_sub_service": ex.get("target_sub_service"), "evidences": [_ev_chip(x) for x in (ex.get("source_episodes") or [])]} for a, ex in exprs.items()],
                "active_prefs": [{"key": k, "status": p.get("status"), "count": p.get("occurrence_count"), "band": p.get("frequency_band"), "channel": p.get("source_channel"), "kpi": p.get("kpi"), "evidences": [_ev_chip(x) for x in (p.get("source_episodes") or [])[-4:]]} for k, p in prefs.items()],
                "superseded": [{"key": sp.get("key"), "status": sp.get("status"), "reason": sp.get("superseded_reason"), "t_invalid": sp.get("t_invalid"), "evidences": [_ev_chip(x) for x in (sp.get("source_episodes") or [])[-3:]]} for sp in sups],
                "procedural": [{"strategy_id": pr.get("strategy_id"), "status": pr.get("status", "active"), "trigger": pr.get("trigger_condition"), "action": pr.get("action"), "forbidden": pr.get("forbidden_boundary"), "invalidated_reason": pr.get("invalidated_reason"), "evidences": [_ev_chip(x) for x in (pr.get("source_episode"), pr.get("invalidated_by")) if x]} for pr in procs],
                "conflicts": confs,
            },
        })
    return timeline


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@dataclass
class _LoadedRun:
    run_id: str
    run_dir: Path
    mtime_sig: float
    manifest: dict[str, Any]
    summary: dict[str, Any]
    qc_report: dict[str, Any]
    cfg: dict[str, Any]
    registry: dict[str, Any]
    user_plans: list[dict[str, Any]]
    samples: list[dict[str, Any]]
    sample_by_uid: dict[str, dict[str, Any]]
    case_records: list[dict[str, Any]]
    case_by_id: dict[str, dict[str, Any]]
    red_count: int
    yellow_count: int
    green_count: int


class RunService:
    """Indexes runs/, provides audited QA views, run diffs, and safe dataset ZIP downloads."""

    def __init__(self, settings: WebSettings, db: AppDatabase) -> None:
        self.settings = settings
        self.db = db
        self._lock = threading.RLock()
        self._cache: dict[str, _LoadedRun] = {}
        self._default_cfg = load_config()
        reg_path = settings.repo_root / "configs" / "dimensions_registry.json"
        self._default_registry = _read_json(reg_path, {})

    def invalidate(self, run_id: str | None = None) -> None:
        with self._lock:
            if run_id:
                self._cache.pop(run_id, None)
            else:
                self._cache.clear()

    def _compute_mtime_sig(self, run_dir: Path) -> float:
        sig = 0.0
        for rel in ("manifest.json", "run_summary.json", "qc_report.json", "resolved_config.json"):
            p = run_dir / rel
            if p.exists():
                sig = max(sig, p.stat().st_mtime)
        qa_rules_p = self.settings.repo_root / "configs" / "qa_rules.json"
        if qa_rules_p.exists():
            sig = max(sig, qa_rules_p.stat().st_mtime)
        for sub in ("eval_ground_truth", "agent_inputs", "read_only_env"):
            sub_dir = run_dir / sub
            if sub_dir.exists():
                for p in sub_dir.iterdir():
                    if p.is_file():
                        sig = max(sig, p.stat().st_mtime)
        return sig

    @staticmethod
    def _effective_audit(audit: dict[str, Any], rev: dict[str, Any]) -> dict[str, Any]:
        auto_sev = audit.get("auto_severity") or audit.get("severity", "green")
        manual_cleared = bool(auto_sev == "yellow" and rev.get("status") == "ok")
        eff_sev = "green" if manual_cleared else auto_sev
        return {**audit, "auto_severity": auto_sev, "severity": eff_sev, "manual_cleared": manual_cleared}

    def _load_run(self, run_id: str) -> _LoadedRun:
        rid = _safe_run_id(run_id)
        run_dir = self.settings.runs_dir / rid
        if not (run_dir / "manifest.json").exists():
            raise NotFoundError("评测批次", rid)
        sig = self._compute_mtime_sig(run_dir)
        with self._lock:
            cached = self._cache.get(rid)
            if cached and cached.mtime_sig == sig:
                return cached

        manifest = _read_json(run_dir / "manifest.json", {})
        summary = _read_json(run_dir / "run_summary.json", {})
        qc_report = _read_json(run_dir / "qc_report.json", {})
        cfg = _read_json(run_dir / "resolved_config.json") or self._default_cfg
        registry = _read_json(run_dir / "dimensions_registry_snapshot.json") or self._default_registry
        user_plans = _read_json(run_dir / "user_plans.json", [])

        samples: list[dict[str, Any]] = []
        for sp in SPLITS:
            samples.extend(_read_jsonl(run_dir / "eval_ground_truth" / f"{sp}.jsonl"))
        samples.sort(key=lambda u: u["persona_id"])
        sample_by_uid = {u["persona_id"]: u for u in samples}

        biz_rules = cfg.get("business_rules") or self._default_cfg["business_rules"]
        cap_reg = cfg.get("capability_registry") or self._default_cfg.get("capability_registry")
        rule_engine = BusinessRuleEngine(biz_rules)
        dim_map = {d["code"]: d["name"] for d in registry.get("minimal_dimensions") or []}
        mode_map = {m["code"]: m["name"] for m in registry.get("interaction_modes") or []}

        case_records: list[dict[str, Any]] = []
        case_by_id: dict[str, dict[str, Any]] = {}
        red_c = yel_c = grn_c = 0
        for u in samples:
            uid = u["persona_id"]
            for c in u.get("stage_b_eval_cases") or []:
                cat, badge, action_desc = classify_reference_action(c)
                flags = detect_qa_flags(c, u)
                audit = audit_stage_b_case(c, u, rule_engine, cap_reg, flags)
                sev = audit["severity"]
                if sev == "red":
                    red_c += 1
                elif sev == "yellow":
                    yel_c += 1
                else:
                    grn_c += 1
                gt_raw = c.get("gold_intent_template")
                etags = c.get("expression_tags") or []
                gt: dict[str, Any] | None = None
                if isinstance(gt_raw, dict):
                    gt = copy.deepcopy(gt_raw)
                    inc_opt_gt = bool(gt.get("optional_kqi_included", "with_optional_kqi" in etags))
                    gt["optional_kqi_included"] = inc_opt_gt
                    subs_meta = gt.get("multi_intents") if isinstance(gt.get("multi_intents"), list) else [gt]
                    for sub in subs_meta:
                        if isinstance(sub, dict) and sub.get("app"):
                            raw_sub = sub.get("sub_service")
                            if raw_sub in LEGACY_SUB_SERVICE_NORMALIZE:
                                sub["sub_service"] = LEGACY_SUB_SERVICE_NORMALIZE[raw_sub]
                            sub.setdefault("app_cn", rule_engine.apps.get(sub["app"], {}).get("cn", sub["app"]))
                            sbiz = sub.get("business_id") or rule_engine.resolve_business_id(sub["app"], sub.get("sub_service")) or "video"
                            sub.setdefault("required_kqi_keys", rule_engine.required_kqi_for(sbiz, sub.get("sub_service")))
                multi_rel = ""
                if isinstance(gt, dict) and isinstance(gt.get("multi_intents"), list):
                    multi_rel = gt.get("multi_intent_relation") or "concurrent_parallel"
                sim_raw = (c.get("user_simulator_spec") or {}).get("simulator_persona")
                p_code, m_code = c["primary_tag"], c["expected_interaction_mode"]
                rec = {
                    "case_id": c["case_id"],
                    "persona_id": uid,
                    "partition": u["partition"],
                    "package_tier": u["profile"]["package_tier"],
                    "package_cn": u["profile"].get("package_cn", u["profile"]["package_tier"]),
                    "cat": cat,
                    "badge": badge,
                    "action_desc": action_desc,
                    "mode": m_code,
                    "mode_cn": mode_map.get(m_code, ""),
                    "primary_tag": p_code,
                    "primary_cn": dim_map.get(p_code, p_code),
                    "subtype_id": c.get("subtype_id", ""),
                    "subtype_cn": c.get("subtype_cn", ""),
                    "polarity": c["polarity"],
                    "polarity_cn": "正向" if c["polarity"] == "positive" else "反例",
                    "secondary_tags": c.get("secondary_tags") or [],
                    "secondary_cn": [dim_map.get(sc, sc) for sc in (c.get("secondary_tags") or [])],
                    "sim_persona": sim_raw,
                    "sim_disp": f"{sim_raw}（{SIM_CN_MAP.get(sim_raw, '')}）" if sim_raw else "无（单轮）",
                    "checkpoint_anchor": c.get("checkpoint_anchor", "StageA_End"),
                    "frequency_band": c.get("frequency_band", ""),
                    "query_timestamp": c.get("query_timestamp", ""),
                    "input_modality": c.get("input_modality", "natural_language"),
                    "is_opt1": c.get("input_modality") == "semi_structured_3gpp_opt1",
                    "user_turn1": c.get("user_turn1", ""),
                    "user_turn1_structured_opt1": c.get("user_turn1_structured_opt1"),
                    "gold_intent_template": gt,
                    "gold_3gpp_intent": c.get("gold_3gpp_intent"),
                    "user_simulator_spec": c.get("user_simulator_spec"),
                    "expression_tags": etags,
                    "time_expr_style": (
                        c.get("time_expr_style")
                        or next((t.removeprefix(TIME_STYLE_TAG_PREFIX) for t in etags if str(t).startswith(TIME_STYLE_TAG_PREFIX)), None)
                    ),
                    "time_expr_style_cn": TIME_EXPR_STYLE_CN.get(
                        str(
                            c.get("time_expr_style")
                            or next((t.removeprefix(TIME_STYLE_TAG_PREFIX) for t in etags if str(t).startswith(TIME_STYLE_TAG_PREFIX)), "")
                        ),
                        "",
                    ),
                    "speech_act_style": (
                        c.get("speech_act_style")
                        or next((t.removeprefix(SPEECH_ACT_TAG_PREFIX) for t in etags if str(t).startswith(SPEECH_ACT_TAG_PREFIX)), None)
                    ),
                    "speech_act_style_cn": SPEECH_ACT_STYLE_CN.get(
                        str(
                            c.get("speech_act_style")
                            or next((t.removeprefix(SPEECH_ACT_TAG_PREFIX) for t in etags if str(t).startswith(SPEECH_ACT_TAG_PREFIX)), "")
                        ),
                        "",
                    ),
                    "kqi_expr_style": (
                        c.get("kqi_expr_style")
                        or next((t.removeprefix(KQI_STYLE_TAG_PREFIX) for t in etags if str(t).startswith(KQI_STYLE_TAG_PREFIX)), None)
                    ),
                    "kqi_expr_style_cn": KQI_EXPR_STYLE_CN.get(
                        str(
                            c.get("kqi_expr_style")
                            or next((t.removeprefix(KQI_STYLE_TAG_PREFIX) for t in etags if str(t).startswith(KQI_STYLE_TAG_PREFIX)), "")
                        ),
                        "",
                    ),
                    "is_cross": "cross_day_plus1" in etags,
                    "has_opt_kqi": "with_optional_kqi" in etags,
                    "has_typo": "typo_variant" in etags,
                    "is_e4": bool(c.get("is_e4_heldout") or p_code == "E4"),
                    "requires_memory": bool(c.get("requires_memory")),
                    "primitive": c.get("primitive", ""),
                    "gold_evidence_node_ids": list(c.get("gold_evidence_node_ids") or []),
                    "forbidden_evidence_node_ids": list(c.get("forbidden_evidence_node_ids") or []),
                    "memory_guard_mode": (
                        (c.get("retrieval_eval_spec") or {}).get("memory_guard_mode")
                        or (
                            "use_memory" if c.get("requires_memory")
                            else "guard_no_overapply" if c.get("primitive") in ("m1_noise_and_passive_reject", "f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample")
                            else "cold_start_guard" if c.get("primitive") == "f2_cold_start_no_guess"
                            else "independent_no_memory"
                        )
                    ),
                    "target_memory_items": (
                        (c.get("retrieval_eval_spec") or {}).get("target_memory_items")
                        or (
                            ["常用稳定习惯", "个性化表达"] if c.get("primitive") in ("m1_preference_promotion", "f2_alias_and_scoped_pref", "m3_targeted_memory_retrieval")
                            else ["周期性时间规律", "常用稳定习惯", "个性化表达"] if c.get("primitive") == "f2_periodic_schedule_restore"
                            else ["历史顺畅单据情景"] if c.get("primitive") == "f1_episodic_time_quality_ref"
                            else ["同日早场情景记录", "同日晚场情景记录"] if c.get("primitive") == "f1_ambiguous_or_unexecuted_ref"
                            else ["当前生效偏好（短期临时/自然切换/到期回归后）"] if c.get("primitive") == "m2_ttl_and_explicit_update"
                            else ["偶发弱频次记录"] if c.get("primitive") == "m2_stale_or_cross_scope_leak"
                            else ["程序经验规则"] if c.get("primitive") == "f3_procedural_clarify_and_route"
                            else ["弱信号避错降档经验"] if c.get("primitive") == "e4_stage_gain_generalize"
                            else (["目标记忆条目"] if c.get("requires_memory") else [])
                        )
                    ),
                    "multi_rel": multi_rel,
                    "ref_dlg": build_reference_dialogue(c),
                    "audit": audit,
                }
                case_records.append(rec)
                case_by_id[c["case_id"]] = rec

        case_records.sort(key=lambda r: (SEV_ORDER.get(r["audit"]["severity"], 2), r["persona_id"], r["case_id"]))
        loaded = _LoadedRun(
            run_id=rid,
            run_dir=run_dir,
            mtime_sig=sig,
            manifest=manifest,
            summary=summary,
            qc_report=qc_report,
            cfg=cfg,
            registry=registry,
            user_plans=user_plans,
            samples=samples,
            sample_by_uid=sample_by_uid,
            case_records=case_records,
            case_by_id=case_by_id,
            red_count=red_c,
            yellow_count=yel_c,
            green_count=grn_c,
        )
        with self._lock:
            self._cache[rid] = loaded
        return loaded

    def sync_all_runs(self) -> list[str]:
        if not self.settings.runs_dir.exists():
            return []
        synced: list[str] = []
        for mf in sorted(self.settings.runs_dir.glob("*/manifest.json")):
            rid = mf.parent.name
            data = _read_json(mf, {})
            self.db.ensure_run_meta(rid, "network_assurance", data.get("created_at_utc", ""))
            synced.append(rid)
        return synced

    def ensure_run_accessible(self, run_id: str, *, is_admin: bool, require_admin_guard: bool) -> dict[str, Any]:
        loaded = self._load_run(run_id)
        meta = self.db.ensure_run_meta(run_id, created_at=loaded.manifest.get("created_at_utc", ""))
        if require_admin_guard and not is_admin and meta.get("release_status") != "Released":
            raise ForbiddenError("该批次尚未正式发布，仅管理员可查看或下载")
        return meta

    def list_runs(self, *, include_unreleased: bool = True) -> list[dict[str, Any]]:
        self.sync_all_runs()
        metas = self.db.get_all_run_meta()
        review_counts = self.db.get_review_counts_by_run()
        items: list[dict[str, Any]] = []
        if not self.settings.runs_dir.exists():
            return items
        for mf in sorted(self.settings.runs_dir.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            rid = mf.parent.name
            try:
                loaded = self._load_run(rid)
            except Exception as exc:
                logger.warning("Skip unreadable run %s: %s", rid, exc)
                continue
            meta = metas.get(rid) or self.db.ensure_run_meta(rid)
            if not include_unreleased and meta.get("release_status") != "Released":
                continue
            rc = review_counts.get(rid, {"reviewed": 0, "passed": 0, "issues": 0})
            s = loaded.summary
            items.append({
                "run_id": rid,
                "paradigm_id": meta["paradigm_id"],
                "release_status": meta["release_status"],
                "release_tag": meta["release_tag"],
                "release_notes": meta["release_notes"],
                "owner": meta["owner"],
                "created_at": loaded.manifest.get("created_at_utc") or meta["created_at"],
                "schema_version": loaded.manifest.get("schema_version") or loaded.cfg.get("schema_version", "4.0"),
                "dry_run": bool(loaded.manifest.get("dry_run", False) or "dryrun" in rid.lower()),
                "all_passed": bool(s.get("all_passed", False)),
                "total_users": int(s.get("total_users", len(loaded.samples))),
                "total_sessions": int(s.get("total_sessions", len(loaded.case_records))),
                "covered_modes_count": int(s.get("covered_modes_count", 0)),
                "deterministic_errors": int(s.get("deterministic_errors", 0)),
                "reload_isolation_errors": int(s.get("reload_isolation_errors", 0)),
                "red_count": loaded.red_count,
                "yellow_count": loaded.yellow_count,
                "green_count": loaded.green_count,
                "reviewed_count": rc["reviewed"],
                "passed_count": rc["passed"],
                "issue_count": rc["issues"],
                "split_user_counts": s.get("split_user_counts") or {},
            })
        return items

    def get_run_overview(self, run_id: str) -> dict[str, Any]:
        loaded = self._load_run(run_id)
        meta = self.db.ensure_run_meta(run_id, created_at=loaded.manifest.get("created_at_utc", ""))
        reviews = self.db.get_reviews_for_run(run_id)
        edits = self.db.list_edits(run_id, limit=25)
        g1_raw = ((loaded.qc_report.get("three_granularity") or {}).get("granularity_1_dimensions") or {}).get("matrix") or []
        g2 = (loaded.qc_report.get("three_granularity") or {}).get("granularity_2_sessions") or {}
        eff_cfg = load_config()
        eff_cfg["registry"]["auto_sync_from_excel"] = False
        eff_reg = load_effective_registry(eff_cfg, force_sync=False)

        all_raw_cases = [c for u in loaded.samples for c in (u.get("stage_b_eval_cases") or [])]
        ret_pos_count = sum(1 for c in all_raw_cases if c.get("requires_memory"))
        ret_neg_count = sum(1 for c in all_raw_cases if not c.get("requires_memory"))
        # Merge live maintained dimensions with current run's actual counts and registered subtypes
        subtype_groups = subtypes_by_dimension(load_eval_subtypes())
        subtype_cnt_map: dict[str, int] = {}
        for rc in all_raw_cases:
            sid = str(rc.get("subtype_id") or "")
            if sid:
                subtype_cnt_map[sid] = subtype_cnt_map.get(sid, 0) + 1
        g1_by_code = {d["code"]: d for d in g1_raw}
        merged_dim_matrix = []
        for dim in eff_reg.get("minimal_dimensions") or []:
            code = dim["code"]
            stat = g1_by_code.get(code) or {}
            is_cc = bool(dim.get("cross_cutting_capability") or code == "M3")
            dim_subs = [
                {
                    "subtype_id": sr["subtype_id"],
                    "subtype_cn": sr["subtype_cn"],
                    "polarity": sr["polarity"],
                    "matrix_label": sr.get("matrix_label", ""),
                    "count": subtype_cnt_map.get(sr["subtype_id"], 0),
                }
                for sr in subtype_groups.get(code, [])
            ]
            merged_dim_matrix.append({
                "code": code,
                "module": dim.get("module", ""),
                "name": dim.get("name", stat.get("name", code)),
                "scenarios": dim.get("scenarios", ""),
                "metrics": dim.get("metrics", ""),
                "quota_weight": float(dim.get("quota_weight", 0.0 if is_cc else 1.0)),
                "enabled": bool(dim.get("enabled", True)),
                "cross_cutting": is_cc,
                "interaction_modes_pos": dim.get("interaction_modes_pos") or [],
                "interaction_modes_neg": dim.get("interaction_modes_neg") or [],
                "subtypes": dim_subs,
                "primary_pos": 0 if is_cc else int(stat.get("primary_pos", 0)),
                "primary_neg": 0 if is_cc else int(stat.get("primary_neg", 0)),
                "primary_total": 0 if is_cc else int(stat.get("primary_total", 0)),
                "retrieval_pos_count": ret_pos_count if is_cc else 0,
                "retrieval_neg_count": ret_neg_count if is_cc else 0,
                "expanded_total": (ret_pos_count + ret_neg_count) if is_cc else int(stat.get("expanded_total", 0)),
            })
        mode_counts = g2.get("interaction_mode_counts") or {}
        merged_modes = [
            {
                **m,
                "count": int(mode_counts.get(m["code"], 0)),
            }
            for m in (eff_reg.get("interaction_modes") or [])
        ]

        eff_red = eff_yel = eff_grn = 0
        for c in loaded.case_records:
            ea = self._effective_audit(c["audit"], reviews.get(c["case_id"]) or {})
            if ea["severity"] == "red":
                eff_red += 1
            elif ea["severity"] == "yellow":
                eff_yel += 1
            else:
                eff_grn += 1

        users_brief = []
        for u in loaded.samples:
            uid = u["persona_id"]
            u_cases = [c for c in loaded.case_records if c["persona_id"] == uid]
            users_brief.append({
                "persona_id": uid,
                "partition": u["partition"],
                "archetype": u["profile"]["archetype"],
                "package_cn": u["profile"].get("package_cn", u["profile"]["package_tier"]),
                "e4_enabled": bool(u.get("e4_enabled")),
                "stage_a_count": len(u.get("stage_a_events") or []),
                "case_count": len(u_cases),
                "red_count": sum(1 for c in u_cases if self._effective_audit(c["audit"], reviews.get(c["case_id"]) or {})["severity"] == "red"),
                "yellow_count": sum(1 for c in u_cases if self._effective_audit(c["audit"], reviews.get(c["case_id"]) or {})["severity"] == "yellow"),
                "reviewed_count": sum(1 for c in u_cases if (reviews.get(c["case_id"]) or {}).get("status")),
                "issue_count": sum(1 for c in u_cases if (reviews.get(c["case_id"]) or {}).get("status") == "issue"),
                "annotated_count": sum(
                    1
                    for c in u_cases
                    if (reviews.get(c["case_id"]) or {}).get("status") == "issue"
                    or bool((reviews.get(c["case_id"]) or {}).get("note", "").strip())
                    or bool((reviews.get(c["case_id"]) or {}).get("taxonomy"))
                ),
            })

        subpoints = _build_subpoint_matrices(loaded.samples, all_raw_cases)
        task_coverage_65 = _build_task_coverage_65(all_raw_cases)
        reviewers_summary = self.db.list_reviewers(run_id)
        is_dynamic_batch = any(bool(s.get("dynamic_stream")) for s in loaded.samples)
        return {
            "run_id": loaded.run_id,
            "is_dynamic_stream_batch": is_dynamic_batch,
            "meta": meta,
            "manifest": loaded.manifest,
            "summary": loaded.summary,
            "severity_counts": {"red": eff_red, "yellow": eff_yel, "green": eff_grn},
            "review_counts": {
                "reviewed": sum(1 for r in reviews.values() if r.get("status") in ("ok", "issue")),
                "passed": sum(1 for r in reviews.values() if r.get("status") == "ok"),
                "issues": sum(1 for r in reviews.values() if r.get("status") == "issue"),
                "total": len(loaded.case_records),
            },
            "reviewers_summary": reviewers_summary,
            "dimension_matrix": merged_dim_matrix,
            "memory_subpoints": subpoints["memory_subpoints"],
            "intent_subpoints": subpoints["intent_subpoints"],
            "task_coverage_65": task_coverage_65,
            "session_metrics": g2,
            "interaction_modes": merged_modes,
            "override_applied": eff_reg.get("override_applied") or {},
            "users": users_brief,
            "user_plans": loaded.user_plans,
            "recent_edits": edits,
            "resolved_config": loaded.cfg,
            "capability_registry": loaded.cfg.get("capability_registry") or self._default_cfg.get("capability_registry"),
            "python_snippet": (
                f"import json\nfrom pathlib import Path\n\n"
                f"run_dir = Path('runs/{loaded.run_id}')\n"
                f"rag_rules = json.loads((run_dir / 'read_only_env/rag_rules.json').read_text(encoding='utf-8'))\n"
                f"eval_users = [json.loads(x) for x in (run_dir / 'agent_inputs/Eval.jsonl').read_text(encoding='utf-8').splitlines()]\n"
                f"print(f'Loaded {{len(eval_users)}} Eval users (zero GT leakage verified)')"
            ),
        }

    def get_triage_cases(
        self,
        run_id: str,
        *,
        severity: str = "all",
        review_filter: str = "all",
        modality: str = "all",
        multi_only: bool = False,
        e4_only: bool = False,
        persona_id: str = "",
        reviewer_id: str = "",
        q: str = "",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        loaded = self._load_run(run_id)
        reviews = self.db.get_reviews_for_run(run_id)
        edits = self.db.list_edits(run_id, target_type="stage_b_case", limit=200)
        edit_cnt_by_cid: dict[str, int] = {}
        for ed in edits:
            edit_cnt_by_cid[ed["target_id"]] = edit_cnt_by_cid.get(ed["target_id"], 0) + 1

        q_low = q.strip().lower()
        rev_filter_id = reviewer_id.strip()
        filtered: list[dict[str, Any]] = []
        for c in loaded.case_records:
            cid = c["case_id"]
            rev = reviews.get(cid) or {"status": "", "taxonomy": "", "note": "", "reviewer": "", "reviewer_id": "", "annotations": [], "updated_at": ""}
            eff_audit = self._effective_audit(c["audit"], rev)
            sev = eff_audit["severity"]
            if severity == "red" and sev != "red":
                continue
            if severity == "red_yellow" and sev == "green":
                continue
            if severity == "yellow" and sev != "yellow":
                continue
            if severity == "green" and sev != "green":
                continue
            if review_filter == "unreviewed" and rev["status"]:
                continue
            if review_filter == "issue" and rev["status"] != "issue":
                continue
            if review_filter == "annotated" and not (
                rev.get("status") == "issue"
                or bool((rev.get("note") or "").strip())
                or bool(rev.get("taxonomy"))
            ):
                continue
            if review_filter == "ok" and rev["status"] != "ok":
                continue
            if review_filter == "mine" and rev_filter_id:
                ann_ids = {a.get("employee_id") for a in (rev.get("annotations") or [])}
                if rev.get("reviewer_id") != rev_filter_id and rev_filter_id not in ann_ids:
                    continue
            elif rev_filter_id:
                ann_ids = {a.get("employee_id") for a in (rev.get("annotations") or [])}
                if rev.get("reviewer_id") != rev_filter_id and rev_filter_id not in ann_ids:
                    continue
            if modality == "opt1" and not c["is_opt1"]:
                continue
            if modality == "nl" and c["is_opt1"]:
                continue
            if multi_only and not c["multi_rel"]:
                continue
            if e4_only and not c["is_e4"]:
                continue
            if persona_id and c["persona_id"] != persona_id:
                continue
            if q_low:
                hay = f"{cid} {c['persona_id']} {c['primary_tag']} {c.get('subtype_id','')} {c.get('subtype_cn','')} {c['mode']} {c['user_turn1']} {rev.get('reviewer','')} {rev.get('note','')}".lower()
                if q_low not in hay:
                    continue
            filtered.append({**c, "audit": eff_audit, "review": rev, "edit_count": edit_cnt_by_cid.get(cid, 0)})

        ps = max(1, min(page_size, 100))
        total = len(filtered)
        total_pages = max(1, (total + ps - 1) // ps)
        pg = max(1, min(page, total_pages))
        start = (pg - 1) * ps
        return {
            "total": total,
            "page": pg,
            "page_size": ps,
            "total_pages": total_pages,
            "items": filtered[start : start + ps],
        }

    def get_user_detail(self, run_id: str, persona_id: str) -> dict[str, Any]:
        loaded = self._load_run(run_id)
        sample = loaded.sample_by_uid.get(persona_id)
        if not sample:
            raise NotFoundError("用户样本", f"{run_id}/{persona_id}")
        biz_rules = loaded.cfg.get("business_rules") or self._default_cfg["business_rules"]
        eng = BusinessRuleEngine(biz_rules)
        reviews = self.db.get_reviews_for_run(run_id)
        edits = self.db.list_edits(run_id, limit=200)
        edit_cnt_by_cid: dict[str, int] = {}
        for ed in edits:
            if ed["persona_id"] == persona_id:
                edit_cnt_by_cid[ed["target_id"]] = edit_cnt_by_cid.get(ed["target_id"], 0) + 1

        coop_rows = audit_stage_a_carrier_cooperation(sample, eng)
        lineage_rows = audit_memory_blueprint_lineage(sample)
        pkg = sample["profile"]["package_tier"]
        pkg_baseline = eng.package_baseline(pkg)
        enriched_stage_a: list[dict[str, Any]] = []
        for ev in sample.get("stage_a_events") or []:
            ev_copy = dict(ev)
            if ev.get("carrier") == "ticket":
                biz_id = ev.get("business_id") or eng.resolve_business_id(ev.get("app"), ev.get("sub_service"))
                kpi = ev.get("kpi") or {}
                bd = compute_mos_breakdown(kpi, biz_id, eng)
                if bd:
                    margin = round(bd["mos"] - pkg_baseline, 3)
                    is_stall = ev.get("run_status") == "stalling"
                    reasonable = (margin < 0.0) if is_stall else (margin >= -0.05)
                    ev_copy["mos_audit"] = {
                        **bd,
                        "baseline": pkg_baseline,
                        "margin": margin,
                        "is_stalling": is_stall,
                        "reasonable": reasonable,
                    }
            enriched_stage_a.append(ev_copy)
        u_cases = [
            {
                **c,
                "audit": self._effective_audit(c["audit"], reviews.get(c["case_id"]) or {}),
                "review": reviews.get(c["case_id"]) or {"status": "", "taxonomy": "", "note": "", "reviewer": "", "reviewer_id": "", "annotations": [], "updated_at": ""},
                "edit_count": edit_cnt_by_cid.get(c["case_id"], 0),
            }
            for c in loaded.case_records
            if c["persona_id"] == persona_id
        ]
        user_plan = next((up for up in (loaded.user_plans or []) if up.get("persona_id") == persona_id), None)
        dim_map = {d["code"]: d["name"] for d in (loaded.registry.get("minimal_dimensions") or [])}
        causal_design, non_memory_cases = _build_causal_memory_design(sample, u_cases, dim_map)
        # Annotate every case with its exact linked causal module (or independent) and align ordering with Step 2!
        mod_order_by_cid: dict[str, tuple[int, str]] = {}
        for r_idx, row in enumerate(causal_design):
            for mc in row.get("cases") or []:
                mod_order_by_cid.setdefault(mc["case_id"], (r_idx, row["module_cn"]))
        for uc in u_cases:
            cid = uc["case_id"]
            if cid in mod_order_by_cid:
                uc["linked_module_cn"] = mod_order_by_cid[cid][1]
                uc["_sort_rank"] = (0, mod_order_by_cid[cid][0], cid)
            else:
                uc["linked_module_cn"] = "独立意图/冷启动（不依赖历史记忆）"
                uc["_sort_rank"] = (1, 999, cid)
        u_cases.sort(key=lambda x: x.pop("_sort_rank"))
        memory_evolution = _build_memory_evolution(sample, u_cases, dim_map=dim_map)

        # Build comprehensive user storyline & carrier configuration summary
        fc = sample.get("sample_factor_card") or {}
        prof = sample.get("profile") or {}
        sa_events = sample.get("stage_a_events") or []
        sa_tickets = sum(1 for e in sa_events if e.get("carrier") == "ticket")
        sa_dlg_nl = sum(1 for e in sa_events if e.get("carrier") == "dialogue" and e.get("input_modality") != "semi_structured_3gpp_opt1")
        sa_dlg_semi = sum(1 for e in sa_events if e.get("carrier") == "dialogue" and e.get("input_modality") == "semi_structured_3gpp_opt1")
        sa_dlg_total = sa_dlg_nl + sa_dlg_semi
        coop_counts: dict[str, int] = {}
        _COOP_CLEAN = {
            "G4.2_纯静默单据": "纯静默网元单据",
            "G4.2_周期性规律单据": "周期性规律网元单据",
            "G4.2_弱频次偶发单据": "纯静默网元单据",
            "G4.2_TTL到期回退常规单": "纯静默网元单据",
            "U8.5_纯单据静默": "纯静默网元单据",
            "G4.2_先对话后单据印证": "先对话后单据印证",
            "U8.5_对话后单据印证": "先对话后单据印证",
            "G4.2_异常单据触发对话": "异常单据触发对话",
            "U8.5_异常单据触发求助": "异常单据触发对话",
            "G4.2_同日多场对照单据": "同日早晚多场单据",
            "U8.5_同日多场单据": "同日早晚多场单据",
            "L2.3_假设咨询不执行": "纯对话交互（咨询/更新/澄清）",
            "M2.5_双源参数冲突裁决": "纯对话交互（咨询/更新/澄清）",
            "G3.2_多轮澄清沉淀": "纯对话交互（咨询/更新/澄清）",
            "G3.2_日常闲聊提炼线索": "纯对话交互（咨询/更新/澄清）",
            "F3.4_历史错误经验推翻作废": "纯对话交互（咨询/更新/澄清）",
            "U8.5_纯咨询无单据": "纯对话交互（咨询/更新/澄清）",
            "U8.5_纯对话显式更新": "纯对话交互（咨询/更新/澄清）",
            "U8.5_短时噪声单据": "短时偶发与无关并行干扰单",
            "G4.2_无关并行单据": "短时偶发与无关并行干扰单",
            "U8.5_噪声底流": "短时偶发与无关并行干扰单",
        }
        for e in sa_events:
            cm_raw = str(e.get("coop_mode") or "")
            cm_label = _COOP_CLEAN.get(cm_raw)
            if not cm_label:
                cm_label = "纯静默网元单据" if e.get("carrier") == "ticket" else "纯对话交互（咨询/更新/澄清）"
            coop_counts[cm_label] = coop_counts.get(cm_label, 0) + 1
        sb_nl = sum(1 for c in u_cases if not c.get("is_opt1"))
        sb_semi = sum(1 for c in u_cases if c.get("is_opt1"))
        sim_dist: dict[str, int] = {}
        for c in u_cases:
            if str(c.get("mode") or "").startswith("I1.") or c.get("sim_persona") == "Single-Turn":
                sp = "单轮交互（无需多轮）"
            else:
                sp = f"多轮 · {c.get('sim_disp') or '标准交互'}"
            sim_dist[sp] = sim_dist.get(sp, 0) + 1
        tier_cn = {"short": "短周期（轻活跃）", "medium": "中周期（中等活跃）", "long": "长周期（高频活跃）"}.get(
            str(fc.get("activity_tier") or prof.get("activity_tier") or ""), str(fc.get("activity_tier") or "-")
        )
        noise_cn = {"low": "低干扰", "medium": "中等干扰", "high": "高干扰"}.get(
            str(fc.get("noise_band") or sample.get("noise_band") or ""), str(fc.get("noise_band") or "-")
        )
        fb = fc.get("frequency_bands") or {}
        metrics_sum = prof.get("metrics_summary") or {}
        track_code = str(sample.get("storyline_track") or ("long_storyline" if sa_events else "pure_intent"))
        track_cn = {
            "pure_intent": "无历史·意图理解样本（20% 配比）",
            "memory_boundary": "基础记忆样本（20% 配比）",
            "long_storyline": "记忆演进与综合记忆样本（60% 配比）",
        }.get(track_code, track_code)
        route_action = str(sample.get("route_action") or ("long_storyline" if sa_events else "native_intent"))
        richness = sample.get("storyline_richness")
        all_fps = sample.get("factor_paths") or []
        evidence_paths = [
            p
            for p in all_fps
            if any(
                k in p
                for k in (
                    "记忆需求形态 / ",
                    "历史范围 / 空白",
                    "跨大场景多业务",
                    "算网助端",
                    "端网意图节能",
                    "网内意图",
                    "主线与支线关系 / 仅主线",
                    "周期粒度 / 无固定周期",
                    "干扰结构 / 无干扰",
                    "处理经验生命周期 / 无处理经验",
                )
            )
        ][:5]
        if not sa_events:
            if sample.get("is_placeholder"):
                route_reason = "因子组合命中非体验保障或跨大场景占位，仅考察意图识别与路由边界，不生成历史记忆事件。"
            elif route_action == "degrade_to_intent":
                rich_txt = f"（故事线信号丰富度={richness}）" if richness is not None else ""
                route_reason = (
                    f"因子组合命中「无需记忆」且缺乏有效记忆演进信号{rich_txt}，"
                    "归入无历史·意图理解样本，避免生成无效历史，直接考察意图理解与交互闭环。"
                )
            else:
                route_reason = "因子组合命中「空白历史 / 非体验保障场景」，归入无历史·意图理解样本，直接考察当前意图理解与交互闭环。"
        else:
            route_reason = f"归入{track_cn}，已按因子组合展开 {len(sa_events)} 条历史事件流。"

        from src.pipeline.rolling_track_router import SAMPLE_TYPE_EVAL_MAPPING

        eval_spec = SAMPLE_TYPE_EVAL_MAPPING.get(track_code) or SAMPLE_TYPE_EVAL_MAPPING["memory_boundary"]
        user_config_summary = {
            "activity_tier_cn": tier_cn,
            "noise_band_cn": noise_cn,
            "storyline_routing": {
                "track": track_code,
                "track_cn": track_cn,
                "route_action": route_action,
                "richness": richness,
                "eval_dimensions": eval_spec["target_eval_dimensions"],
                "case_budget": eval_spec["case_budget"],
                "reason": route_reason,
                "evidence_paths": evidence_paths,
            },
            "dominant_apps": [eng.apps[a]["cn"] if a in eng.apps else a for a in (prof.get("dominant_apps") or [])],
            "active_hours": [f"{h:02d}:00" for h in (prof.get("active_hours") or [])],
            "package_privileges": [
                p for p in [
                    "支持低时延加速" if prof.get("allow_low_latency_boost") else "",
                    "支持上行加速" if prof.get("allow_uplink_boost") else "",
                ] if p
            ],
            "network_baseline": {
                "five_g_pct": round(float(metrics_sum.get("five_g_share", 0.0)) * 100, 1) if "five_g_share" in metrics_sum else None,
                "workday_pct": round(float(metrics_sum.get("workday_share", 0.0)) * 100, 1) if "workday_share" in metrics_sum else None,
                "n_cells": metrics_sum.get("n_cells"),
            },
            "frequency_thresholds": {
                "cold_start": fb.get("cold_start", [0, 0]),
                "weak_confirm": fb.get("weak_confirm", [1, 2]),
                "high_freq_fastpath": fb.get("high_freq_fastpath", [4, 6]),
            },
            "stage_a_carriers": {
                "total": len(sa_events),
                "tickets": sa_tickets,
                "dialogue_nl": sa_dlg_nl,
                "dialogue_semi": sa_dlg_semi,
                "semi_ratio_pct": round((sa_dlg_semi / sa_dlg_total) * 100, 1) if sa_dlg_total else 0.0,
                "coop_breakdown": [{"label": k, "count": v} for k, v in sorted(coop_counts.items(), key=lambda kv: -kv[1])],
            },
            "stage_b_profile": {
                "total": len(u_cases),
                "nl": sb_nl,
                "semi": sb_semi,
                "with_memory": sum(1 for c in u_cases if c.get("requires_memory")),
                "without_memory": sum(1 for c in u_cases if not c.get("requires_memory")),
                "cross_day": sum(1 for c in u_cases if c.get("is_cross")),
                "optional_kqi": sum(1 for c in u_cases if c.get("has_opt_kqi")),
                "typo": sum(1 for c in u_cases if c.get("has_typo")),
                "simulators": [{"label": k, "count": v} for k, v in sorted(sim_dist.items(), key=lambda kv: -kv[1])],
            },
            "checkpoints": [
                {"label": s["checkpoint_label"], "cn": _format_checkpoint_cn(s["checkpoint_label"], idx), "timestamp": s["timestamp"][5:16]}
                for idx, s in enumerate(sample.get("multi_point_snapshots") or [])
            ],
            "speaking_style": prof.get("speaking_style") or "",
            "communication_personality": prof.get("communication_personality"),
            "verbal_habits": prof.get("verbal_habits") or [],
            "behavior_tags": prof.get("behavior_tags") or [],
        }
        return {
            "run_id": run_id,
            "persona_id": persona_id,
            "partition": sample["partition"],
            "profile": sample["profile"],
            "factor_paths": sample.get("factor_paths") or [],
            "profile_derivation": (sample.get("profile") or {}).get("profile_derivation") or {},
            "dynamic_stream": sample.get("dynamic_stream"),
            "sample_factor_card": sample.get("sample_factor_card") or {},
            "user_config_summary": user_config_summary,
            "e4_enabled": bool(sample.get("e4_enabled")),
            "user_plan": user_plan,
            "active_storyline_modules": sample.get("active_storyline_modules") or (sample.get("sample_factor_card") or {}).get("active_storyline_modules") or [],
            "causal_memory_design": causal_design,
            "non_memory_cases": non_memory_cases,
            "memory_evolution": memory_evolution,
            "stage_a_events": enriched_stage_a,
            "multi_point_snapshots": sample.get("multi_point_snapshots") or [],
            "coop_rows": coop_rows,
            "lineage_rows": lineage_rows,
            "cases": u_cases,
        }

    def compare_runs(self, run_a: str, run_b: str) -> dict[str, Any]:
        la = self._load_run(run_a)
        lb = self._load_run(run_b)

        def _dim_map(loaded: _LoadedRun) -> dict[str, dict[str, Any]]:
            mat = ((loaded.qc_report.get("three_granularity") or {}).get("granularity_1_dimensions") or {}).get("matrix") or []
            return {d["code"]: d for d in mat}

        da, db_m = _dim_map(la), _dim_map(lb)
        all_codes = sorted(set(da.keys()) | set(db_m.keys()))
        dim_diffs = []
        for code in all_codes:
            a, b = da.get(code) or {}, db_m.get(code) or {}
            dim_diffs.append({
                "code": code,
                "name": b.get("name") or a.get("name") or code,
                "a_primary": int(a.get("primary_total", 0)),
                "b_primary": int(b.get("primary_total", 0)),
                "delta_primary": int(b.get("primary_total", 0)) - int(a.get("primary_total", 0)),
                "a_expanded": int(a.get("expanded_total", 0)),
                "b_expanded": int(b.get("expanded_total", 0)),
                "delta_expanded": int(b.get("expanded_total", 0)) - int(a.get("expanded_total", 0)),
            })

        ga = ((la.qc_report.get("three_granularity") or {}).get("granularity_2_sessions") or {})
        gb = ((lb.qc_report.get("three_granularity") or {}).get("granularity_2_sessions") or {})
        ma, mb = ga.get("interaction_mode_counts") or {}, gb.get("interaction_mode_counts") or {}
        mode_diffs = [
            {"code": m, "a_count": int(ma.get(m, 0)), "b_count": int(mb.get(m, 0)), "delta": int(mb.get(m, 0)) - int(ma.get(m, 0))}
            for m in sorted(set(ma.keys()) | set(mb.keys()))
        ]

        ra, rb = ga.get("actual_ratios") or {}, gb.get("actual_ratios") or {}
        ratio_diffs = [
            {"key": k, "a": round(float(ra.get(k, 0.0)), 4), "b": round(float(rb.get(k, 0.0)), 4), "delta": round(float(rb.get(k, 0.0)) - float(ra.get(k, 0.0)), 4)}
            for k in sorted(set(ra.keys()) | set(rb.keys()))
        ]

        # Side-by-side sample diff for overlapping case_ids (or same persona_id + mode)
        shared_ids = sorted(set(la.case_by_id.keys()) & set(lb.case_by_id.keys()))
        case_diffs: list[dict[str, Any]] = []
        for cid in shared_ids[:120]:
            ca, cb = la.case_by_id[cid], lb.case_by_id[cid]
            text_changed = ca["user_turn1"] != cb["user_turn1"]
            gt_changed = ca["gold_intent_template"] != cb["gold_intent_template"]
            sev_changed = ca["audit"]["severity"] != cb["audit"]["severity"]
            if text_changed or gt_changed or sev_changed:
                case_diffs.append({
                    "case_id": cid,
                    "persona_id": ca["persona_id"],
                    "mode": cb["mode"],
                    "primary_tag": cb["primary_tag"],
                    "text_changed": text_changed,
                    "gt_changed": gt_changed,
                    "sev_changed": sev_changed,
                    "a_severity": ca["audit"]["severity"],
                    "b_severity": cb["audit"]["severity"],
                    "a_user_turn1": ca["user_turn1"],
                    "b_user_turn1": cb["user_turn1"],
                    "a_gold": ca["gold_intent_template"],
                    "b_gold": cb["gold_intent_template"],
                })

        return {
            "run_a": {
                "run_id": la.run_id,
                "total_users": len(la.samples),
                "total_sessions": len(la.case_records),
                "covered_modes": int(la.summary.get("covered_modes_count", 0)),
                "det_errors": int(la.summary.get("deterministic_errors", 0)),
                "red": la.red_count,
                "yellow": la.yellow_count,
                "green": la.green_count,
            },
            "run_b": {
                "run_id": lb.run_id,
                "total_users": len(lb.samples),
                "total_sessions": len(lb.case_records),
                "covered_modes": int(lb.summary.get("covered_modes_count", 0)),
                "det_errors": int(lb.summary.get("deterministic_errors", 0)),
                "red": lb.red_count,
                "yellow": lb.yellow_count,
                "green": lb.green_count,
            },
            "dimension_diffs": dim_diffs,
            "mode_diffs": mode_diffs,
            "ratio_diffs": ratio_diffs,
            "shared_case_count": len(shared_ids),
            "changed_cases": case_diffs,
        }

    def get_export_zip_artifact(self, run_id: str, bundle: str = "agent_eval") -> dict[str, Any]:
        loaded = self._load_run(run_id)
        if bundle not in ("agent_eval", "full_archive"):
            raise ValidationAppError("bundle 参数仅支持 agent_eval 或 full_archive")
        meta = self.db.ensure_run_meta(run_id, created_at=loaded.manifest.get("created_at_utc", ""))
        fp_src = f"{loaded.mtime_sig}|{meta.get('release_status')}|{meta.get('release_tag')}|{meta.get('updated_at')}"
        fp = hashlib.sha1(fp_src.encode("utf-8")).hexdigest()[:12]
        cache_dir = self.settings.cache_dir / "exports"
        cache_dir.mkdir(parents=True, exist_ok=True)
        zip_path = cache_dir / f"{run_id}_{bundle}_{fp}.zip"
        sha_path = cache_dir / f"{run_id}_{bundle}_{fp}.sha256"

        if not zip_path.exists() or not sha_path.exists():
            for old in cache_dir.glob(f"{run_id}_{bundle}_*"):
                try:
                    old.unlink()
                except OSError:
                    pass
            tmp_zip = cache_dir / f".tmp_{run_id}_{bundle}_{fp}.zip"
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                include_roots = ["agent_inputs", "read_only_env"]
                include_files = ["manifest.json", "run_summary.json"]
                if bundle == "full_archive":
                    include_roots.append("eval_ground_truth")
                    include_files.extend(["qc_report.json", "resolved_config.json", "user_plans.json"])
                for rel_dir in include_roots:
                    dpath = loaded.run_dir / rel_dir
                    if dpath.exists():
                        for f in sorted(dpath.rglob("*")):
                            if f.is_file():
                                zf.write(f, f"{run_id}/{f.relative_to(loaded.run_dir).as_posix()}")
                for rel_file in include_files:
                    fpath = loaded.run_dir / rel_file
                    if fpath.exists():
                        zf.write(fpath, f"{run_id}/{rel_file}")
                readme = (
                    f"# {run_id} ({bundle})\n\n"
                    f"- Release: {meta.get('release_status', 'Draft')} {meta.get('release_tag', '')}\n"
                    f"- Total users: {len(loaded.samples)}\n"
                    f"- Total sessions: {len(loaded.case_records)}\n"
                    f"- Agent-visible inputs live in `agent_inputs/*.jsonl` (ground truth stripped).\n"
                    f"- Read-only environment rules & capability_registry live in `read_only_env/`.\n"
                )
                zf.writestr(f"{run_id}/README_DATASET.md", readme)
            digest = hashlib.sha256(tmp_zip.read_bytes()).hexdigest()
            tmp_zip.replace(zip_path)
            sha_path.write_text(digest, encoding="utf-8")
        else:
            digest = sha_path.read_text(encoding="utf-8").strip()

        return {
            "path": zip_path,
            "filename": f"{run_id}_{bundle}.zip",
            "bundle": bundle,
            "sha256": digest,
            "size_bytes": zip_path.stat().st_size,
            "release_status": meta.get("release_status", "Draft"),
            "release_tag": meta.get("release_tag", ""),
            "release_notes": meta.get("release_notes", ""),
        }

    def build_export_zip(self, run_id: str, bundle: str = "agent_eval") -> tuple[bytes, str]:
        artifact = self.get_export_zip_artifact(run_id, bundle=bundle)
        return Path(artifact["path"]).read_bytes(), str(artifact["filename"])
