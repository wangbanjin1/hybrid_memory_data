"""Rule + optional LLM hybrid persona enrichment with per-user disk caching."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.prompts.enrichment_prompts import PERSONA_ENRICH_SYSTEM

logger = logging.getLogger(__name__)

RAW_APP_TO_CANONICAL: dict[str, str] = {
    "youku_vod": "youku_vod",
    "bilibili_vod": "bilibili_vod",
    "douyin_svod": "douyin_live",
    "douyin_watch": "douyin_live",
    "douyin_live": "douyin_live",
    "kuaishou_svod": "douyin_live",
    "huya_live": "huya_live",
    "tencentmeeting": "tencentmeeting",
    "dingtalk": "dingtalk_meeting",
    "wangzherongyao": "wangzherongyao_game",
    "game": "wangzherongyao_game",
    "weixin": "weixin_voip",
    "baidupan": "baidupan_file",
}

ARCHETYPE_PROFILES: list[dict[str, Any]] = [
    {
        "archetype": "商务差旅人士",
        "primary_apps": ["tencentmeeting", "dingtalk_meeting", "weixin_voip"],
        "venues": ["科技园独立会议室", "异地出差驻地酒店", "高铁二等座车厢"],
        "style": "干练直接、重时间节点，习惯把常用配置简称为老样子",
        "habits": ["稳着点", "别掉链子", "老样子"],
        "forbidden": ["恳请您", "尊敬的客服", "感谢您的支持"],
        "aliases": {"tencentmeeting": "腾会", "dingtalk_meeting": "钉钉会"},
    },
    {
        "archetype": "程序员",
        "primary_apps": ["bilibili_vod", "youku_vod", "baidupan_file", "tencentmeeting"],
        "venues": ["居家书房工位", "研发楼开放办公区", "晚高峰地铁车厢"],
        "style": "务实讲参数，偏好直接说清画质和时延要求，偶尔吐槽卡顿",
        "habits": ["别卡就行", "稳住", "拉满"],
        "forbidden": ["亲爱的助手", "请问能否协助", "万分感谢"],
        "aliases": {"bilibili_vod": "小破站", "baidupan_file": "网盘"},
    },
    {
        "archetype": "电商主播",
        "primary_apps": ["douyin_live", "huya_live", "weixin_voip"],
        "venues": ["居家直播间", "临街咖啡厅临时机位", "会展中心活动展台"],
        "style": "语速紧凑口语化，高度敏感画面卡顿和掉线，常混用开播和看播",
        "habits": ["千万别卡", "掉帧要命", "保稳一点"],
        "forbidden": ["综上所述", "敬请协助", "特此申请"],
        "aliases": {"douyin_live": "抖播", "huya_live": "虎牙台"},
    },
    {
        "archetype": "手游竞技玩家",
        "primary_apps": ["wangzherongyao_game", "sanjiaozhouxingdong_game", "tencent_start_cloudgame"],
        "venues": ["卧室电竞桌", "朋友聚会客厅", "午休茶水间"],
        "style": "直爽随意，极度在意延迟跳红和丢包，不关心无关参数",
        "habits": ["别跳460", "稳住延迟", "开黑"],
        "forbidden": ["烦请贵司", "诚挚感谢", "据此"],
        "aliases": {"wangzherongyao_game": "王者", "sanjiaozhouxingdong_game": "三角洲"},
    },
    {
        "archetype": "自媒体创作者",
        "primary_apps": ["huya_live", "bilibili_vod", "baidupan_file", "douyin_live"],
        "venues": ["工作室剪辑台", "户外探店街头", "高铁候车厅"],
        "style": "表达生动、场景切换频繁，常同时挂上传和观看两个任务",
        "habits": ["顺便挂着", "别断流", "传素材"],
        "forbidden": ["现向您提出", "请予以保障", "敬礼"],
        "aliases": {"bilibili_vod": "B站", "baidupan_file": "大盘"},
    },
    {
        "archetype": "远程自由职业者",
        "primary_apps": ["dingtalk_meeting", "weixin_voip", "youku_vod", "tencentmeeting"],
        "venues": ["临街咖啡厅角落", "家里阳台书桌", "共享办公隔间"],
        "style": "随和口语化，时间弹性大，常在咖啡厅和家里切换工作娱乐",
        "habits": ["帮我盯着点", "顺畅就行", "换个地儿"],
        "forbidden": ["兹申请", "烦请处理", "谨上"],
        "aliases": {"youku_vod": "酷酷", "weixin_voip": "微通"},
    },
]


def _det_index(seed_id: str, salt: str, modulo: int) -> int:
    digest = hashlib.sha256(f"{seed_id}:{salt}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % modulo


def _infer_package_tier(seed: dict[str, Any], idx: int) -> str:
    """Assign normal / vip / super_vip anchored on observed session activity & 5G share."""
    tier = seed.get("activity_tier", "medium")
    five_g = seed["metrics_summary"]["five_g_share"]
    if tier == "long" or (five_g >= 0.95 and idx % 3 == 0):
        return "super_vip"
    if tier == "medium" or five_g >= 0.85:
        return "vip"
    return "normal"


def _infer_archetype_template(seed: dict[str, Any], idx: int) -> dict[str, Any]:
    ms = seed["metrics_summary"]
    freq_apps = seed.get("app_behavior", {}).get("frequent_apps") or {}
    if ms["ul_share"] >= 0.35:
        return ARCHETYPE_PROFILES[2]  # 电商主播
    if ms["n_cells"] >= 8 and ms["workday_share"] >= 0.7:
        return ARCHETYPE_PROFILES[0]  # 商务差旅人士
    if any("game" in k or "wangzhe" in k for k in freq_apps):
        return ARCHETYPE_PROFILES[3]  # 手游竞技玩家
    return ARCHETYPE_PROFILES[idx % len(ARCHETYPE_PROFILES)]


def _extract_canonical_apps(seed: dict[str, Any], tpl: dict[str, Any], valid_apps: set[str]) -> list[str]:
    freq = seed.get("app_behavior", {}).get("frequent_apps") or {}
    mapped: list[str] = []
    for raw_app, _ in sorted(freq.items(), key=lambda kv: kv[1], reverse=True):
        c = RAW_APP_TO_CANONICAL.get(raw_app)
        if c and c in valid_apps and c not in mapped:
            mapped.append(c)
    for fallback_app in tpl["primary_apps"]:
        if fallback_app in valid_apps and fallback_app not in mapped:
            mapped.append(fallback_app)
    return mapped[:4]


def _extract_cell_ids(seed: dict[str, Any]) -> list[str]:
    pairs = seed.get("spatio_temporal", {}).get("recurrent_cells", {}).get("pairs") or {}
    cells: list[str] = []
    for pair_key in pairs:
        cid = str(pair_key).split("|")[0]
        if cid and cid not in cells:
            cells.append(cid)
    base_num = 40380 + _det_index(seed["seed_id"], "cell", 500)
    while len(cells) < 3:
        cells.append(f"46000{base_num + len(cells)}A")
    return cells[:3]


def _extract_active_hours(seed: dict[str, Any]) -> list[int]:
    hours_map = seed.get("spatio_temporal", {}).get("active_hours") or {}
    hours = sorted(
        (int(h) for h in hours_map.keys() if str(h).isdigit()),
        key=lambda h: float(hours_map.get(str(h), 0.0)),
        reverse=True,
    )
    return hours[:3] if hours else [9, 14, 20]


def enrich_seed_deterministic(
    seed: dict[str, Any],
    user_idx: int,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Build deterministic rule-anchored persona shell without backfilling unobserved nulls."""
    valid_apps = set(cfg["business_rules"]["app_catalog"].keys())
    tpl = _infer_archetype_template(seed, user_idx)
    pkg_tier = _infer_package_tier(seed, user_idx)
    pkg_info = cfg["business_rules"]["packages"][pkg_tier]
    mos_cfg = cfg["business_rules"]["mos"]

    apps = _extract_canonical_apps(seed, tpl, valid_apps)
    cells = _extract_cell_ids(seed)
    venues = list(tpl["venues"])
    loc_map = {cells[i]: venues[i % len(venues)] for i in range(len(cells))}

    aliases: dict[str, str] = {}
    for app_id in apps:
        if app_id in tpl["aliases"]:
            aliases[app_id] = tpl["aliases"][app_id]
        else:
            cn = cfg["business_rules"]["app_catalog"][app_id]["cn"]
            aliases[app_id] = cn[:2] + "那边" if len(cn) > 2 else f"常用{cn}"

    return {
        "persona_id": f"USER_{user_idx + 1:03d}",
        "source_seed_id": seed["seed_id"],
        "source_user_id": seed["source_user_id"],
        "activity_tier": seed["activity_tier"],
        "activity_quantile": seed["activity_quantile"],
        "archetype": tpl["archetype"],
        "package_tier": pkg_tier,
        "package_cn": pkg_info["cn"],
        "mos_target": mos_cfg["target_by_package"][pkg_tier],
        "mos_baseline": mos_cfg["baseline_by_package"][pkg_tier],
        "max_mos_allowance": pkg_info["max_mos_allowance"],
        "dominant_apps": apps,
        "active_hours": _extract_active_hours(seed),
        "cell_ids": cells,
        "location_mapping_hidden": loc_map,
        "speaking_style": tpl["style"],
        "verbal_habits": list(tpl["habits"]),
        "forbidden_phrases": list(tpl["forbidden"]),
        "private_aliases": aliases,
        "unobserved_dims": list(seed["audit"]["unobserved_dims"]),
        "metrics_summary": dict(seed["metrics_summary"]),
        "observed_window": dict(seed["observed_window"]),
        "enrichment_source": "deterministic_rules",
    }


def enrich_personas(
    seeds: list[dict[str, Any]],
    cfg: dict[str, Any],
    cache_dir: Path,
    llm_client: Any | None = None,
) -> list[dict[str, Any]]:
    """Enrich all seeds via deterministic anchors + optional cached LLM style customization."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    use_llm = bool(cfg["llm"]["enabled"] and cfg["llm"]["enrich_with_llm"] and llm_client is not None)
    personas: list[dict[str, Any]] = []

    for idx, seed in enumerate(seeds):
        persona = enrich_seed_deterministic(seed, idx, cfg)
        if use_llm:
            cache_file = cache_dir / f"enrich_{seed['seed_id']}.json"
            if cfg["llm"].get("enable_cache", True) and cache_file.exists():
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                _merge_llm_enrichment(persona, cached)
            else:
                payload = {
                    "persona_id": persona["persona_id"],
                    "archetype": persona["archetype"],
                    "dominant_apps": {
                        a: cfg["business_rules"]["app_catalog"][a]["cn"] for a in persona["dominant_apps"]
                    },
                    "active_hours": persona["active_hours"],
                    "package_cn": persona["package_cn"],
                }
                res = llm_client.call_json_sync(
                    model=cfg["llm"]["generator_model"],
                    system=PERSONA_ENRICH_SYSTEM,
                    user=json.dumps(payload, ensure_ascii=False),
                    max_tokens=450,
                    tag=f"enrich:{persona['persona_id']}",
                )
                if res and _valid_enrichment_json(res):
                    _merge_llm_enrichment(persona, res)
                    cache_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        personas.append(persona)

    logger.info("Enriched %d personas (llm_enabled=%s)", len(personas), use_llm)
    return personas


def _valid_enrichment_json(res: dict[str, Any]) -> bool:
    raw = json.dumps(res, ensure_ascii=False)
    if "46000" in raw or "mos" in raw.lower():
        return False
    return bool(res.get("speaking_style") and isinstance(res.get("venues"), list) and len(res["venues"]) >= 2)


def _merge_llm_enrichment(persona: dict[str, Any], res: dict[str, Any]) -> None:
    persona["speaking_style"] = str(res["speaking_style"]).strip()
    if isinstance(res.get("verbal_habits"), list) and res["verbal_habits"]:
        persona["verbal_habits"] = [str(x).strip() for x in res["verbal_habits"][:5]]
    if isinstance(res.get("forbidden_phrases"), list) and res["forbidden_phrases"]:
        persona["forbidden_phrases"] = [str(x).strip() for x in res["forbidden_phrases"][:5]]
    if isinstance(res.get("private_aliases"), dict):
        for app_id, alias in res["private_aliases"].items():
            if app_id in persona["dominant_apps"] and str(alias).strip():
                persona["private_aliases"][app_id] = str(alias).strip()
    venues = [str(v).strip() for v in (res.get("venues") or []) if str(v).strip()]
    if len(venues) >= len(persona["cell_ids"]):
        persona["location_mapping_hidden"] = {
            cid: venues[i] for i, cid in enumerate(persona["cell_ids"])
        }
    persona["enrichment_source"] = "hybrid_rule_and_llm"
