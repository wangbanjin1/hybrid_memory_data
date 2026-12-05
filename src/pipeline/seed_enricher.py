"""Rule + optional LLM hybrid persona enrichment with strong archetype-app-venue coupling."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.prompts.enrichment_prompts import PERSONA_ENRICH_SYSTEM

logger = logging.getLogger(__name__)

BANNED_STYLE_TOKENS: tuple[str, ...] = ("家人们", "上链接", "老铁", "46000", "mos", "kqi", "kbps")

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
        "primary_apps": ["tencentmeeting", "dingtalk_meeting", "weixin_voip", "baidupan_file"],
        "venues": ["科技园三楼小会议室", "异地出差驻地酒店", "城际高铁二等座车厢"],
        "style": "干练直接、看重时间节点，习惯把常用配置简称为老样子",
        "habits": ["稳着点", "别掉链子", "老样子"],
        "forbidden": ["恳请您", "尊敬的客服", "感谢您的支持"],
        "aliases": {"tencentmeeting": "腾会", "dingtalk_meeting": "钉钉会"},
    },
    {
        "archetype": "程序员",
        "primary_apps": ["bilibili_vod", "tencentmeeting", "baidupan_file", "youku_vod"],
        "venues": ["居家书房工位", "研发楼开放办公区", "晚高峰地铁车厢"],
        "style": "务实简洁，习惯直说画质和流畅度诉求，偶尔吐槽卡顿",
        "habits": ["别卡就行", "稳住", "按之前那套"],
        "forbidden": ["亲爱的助手", "请问能否协助", "万分感谢"],
        "aliases": {"bilibili_vod": "小破站", "baidupan_file": "网盘"},
    },
    {
        "archetype": "电商主播",
        "primary_apps": ["douyin_live", "huya_live", "weixin_voip", "baidupan_file"],
        "venues": ["居家直播间", "临街咖啡厅临时机位", "会展中心活动展台"],
        "style": "语速紧凑口语化，非常在意画面卡顿和掉线，提问直接干脆",
        "habits": ["千万别卡", "掉帧要命", "保稳一点"],
        "forbidden": ["综上所述", "敬请协助", "特此申请"],
        "aliases": {"douyin_live": "抖播", "huya_live": "虎牙台"},
    },
    {
        "archetype": "手游竞技玩家",
        "primary_apps": ["wangzherongyao_game", "sanjiaozhouxingdong_game", "tencent_start_cloudgame", "bilibili_vod"],
        "venues": ["卧室书桌", "客厅沙发", "朋友聚会包间"],
        "style": "直爽随意，极度在意延迟跳红和丢包，懒得说多余客套话",
        "habits": ["别跳460", "稳住延迟", "开黑"],
        "forbidden": ["烦请贵司", "诚挚感谢", "据此"],
        "aliases": {"wangzherongyao_game": "王者", "sanjiaozhouxingdong_game": "三角洲"},
    },
    {
        "archetype": "自媒体创作者",
        "primary_apps": ["huya_live", "bilibili_vod", "baidupan_file", "douyin_live"],
        "venues": ["工作室剪辑台", "户外探店咖啡馆", "高铁候车厅"],
        "style": "表达自然生动、场景切换多，常同时挂传素材和视频任务",
        "habits": ["顺便挂着", "别断流", "传素材"],
        "forbidden": ["现向您提出", "请予以保障", "敬礼"],
        "aliases": {"bilibili_vod": "B站", "baidupan_file": "网盘"},
    },
    {
        "archetype": "远程自由职业者",
        "primary_apps": ["dingtalk_meeting", "weixin_voip", "youku_vod", "tencentmeeting"],
        "venues": ["临街咖啡厅角落", "家里阳台书桌", "共享办公隔间"],
        "style": "随和口语化，时间弹性大，常在咖啡厅和家里切换工作与追剧",
        "habits": ["帮我盯着点", "顺畅就行", "换个地儿"],
        "forbidden": ["兹申请", "烦请处理", "谨上"],
        "aliases": {"youku_vod": "酷酷", "weixin_voip": "微信通话"},
    },
]


PERSONA_CATALOG_PATH = Path(__file__).resolve().parents[2] / "configs" / "persona_catalog.json"


def load_persona_catalog(path: Path | None = None) -> dict[str, Any]:
    """Load extensible archetype, behavior tag, and personalized expression libraries from JSON."""
    p = path or PERSONA_CATALOG_PATH
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("archetypes"):
                return data
        except Exception as exc:
            logger.warning("Failed to load persona_catalog.json (%s), falling back to built-in defaults", exc)
    return {
        "schema_version": "1.0",
        "archetypes": ARCHETYPE_PROFILES,
        "behavior_tags": [],
        "personalized_expression_pool": [],
    }


def _det_index(seed_id: str, salt: str, modulo: int) -> int:
    digest = hashlib.sha256(f"{seed_id}:{salt}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % modulo


def _infer_package_tier(seed: dict[str, Any], idx: int, total_users: int = 6) -> str:
    """Assign balanced normal / vip / super_vip tiers anchored on activity quantile & 5G share."""
    tier = seed.get("activity_tier", "medium")
    q = float(seed.get("activity_quantile", 0.5))
    # Guarantee all 3 tiers appear even in small 6-user batches while respecting activity rank
    if total_users <= 9:
        slot = idx % 3
        if slot == 0:
            return "normal"
        if slot == 1:
            return "vip"
        return "super_vip"
    if tier == "long" or q >= 0.72:
        return "super_vip"
    if tier == "short" or q <= 0.34:
        return "normal"
    return "vip"


def _observed_canonical_apps(seed: dict[str, Any], valid_apps: set[str]) -> list[str]:
    freq = seed.get("app_behavior", {}).get("frequent_apps") or {}
    mapped: list[str] = []
    for raw_app, _ in sorted(freq.items(), key=lambda kv: kv[1], reverse=True):
        c = RAW_APP_TO_CANONICAL.get(raw_app)
        if c and c in valid_apps and c not in mapped:
            mapped.append(c)
    return mapped


def _infer_archetype_template(
    seed: dict[str, Any],
    idx: int,
    observed_apps: list[str],
    catalog_archetypes: list[dict[str, Any]],
    used_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Select diverse archetype matching observed apps while penalizing repeats across the batch."""
    pool = [a for a in catalog_archetypes if a.get("enabled", True)] or ARCHETYPE_PROFILES
    ms = seed["metrics_summary"]
    obs_set = set(observed_apps)
    used = used_counts or {}

    def _score(cand: dict[str, Any], pos: int) -> tuple[float, int]:
        overlap = len(obs_set & set(cand.get("primary_apps") or []))
        bonus = 0.0
        arch = cand.get("archetype", "")
        if ms.get("ul_share", 0.0) >= 0.30 and any(k in arch for k in ("主播", "剪辑", "博主")):
            bonus += 1.5
        if any(a in obs_set for a in ("wangzherongyao_game", "sanjiaozhouxingdong_game", "tencent_start_cloudgame")) and "手游" in arch:
            bonus += 1.5
        if ms.get("n_cells", 0) >= 6 and ms.get("workday_share", 0.0) >= 0.7 and any(k in arch for k in ("商务", "金融", "销售")):
            bonus += 1.0
        # Strong diversity penalty so small batches never repeat the same archetype unnecessarily
        repeat_penalty = used.get(arch, 0) * 4.0
        tie_break = _det_index(seed["seed_id"], f"arch:{pos}:{idx}", 100)
        return (overlap + bonus - repeat_penalty, tie_break)

    best = max(enumerate(pool), key=lambda kv: _score(kv[1], kv[0]))[1]
    return best


def _match_behavior_tags(
    seed: dict[str, Any],
    pkg_tier: str,
    apps: list[str],
    active_hours: list[int],
    catalog_tags: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach 2-4 concrete behavior tags (e.g. 夜猫子, 低时延强敏感, 套餐边界谨慎派) from persona_catalog.json."""
    enabled_tags = [t for t in catalog_tags if t.get("enabled", True)]
    by_id = {t["id"]: t for t in enabled_tags if t.get("id")}
    ms = seed.get("metrics_summary") or {}
    picked: list[dict[str, Any]] = []

    def _add(tid: str) -> None:
        if tid in by_id and all(x["id"] != tid for x in picked):
            picked.append({"id": tid, "name": by_id[tid]["name"], "category": by_id[tid].get("category", ""), "prompt_effect": by_id[tid].get("prompt_effect", "")})

    if any(h in (22, 23, 0, 1, 2) for h in active_hours):
        _add("night_owl")
    if ms.get("n_cells", 0) >= 4:
        _add("commuter_hopper")
    if ms.get("sessions_with_loss", 0) > 0 or any("game" in a for a in apps):
        _add("latency_perfectionist")
    if pkg_tier == "normal":
        _add("budget_conscious")
    elif pkg_tier in ("vip", "super_vip") and any("vod" in a for a in apps):
        _add("quality_enthusiast")
    if "baidupan_file" in apps and len(apps) >= 2:
        _add("multitask_parallel")
    if float(ms.get("workday_share", 0.0)) >= 0.8:
        _add("workday_heavy")
    elif float(ms.get("workday_share", 1.0)) < 0.65:
        _add("weekend_binge")
    if ms.get("ul_share", 0.0) >= 0.25 or any("live" in a for a in apps):
        _add("uplink_heavy")
    if not picked and enabled_tags:
        _add(enabled_tags[_det_index(seed["seed_id"], "tag_fb", len(enabled_tags))]["id"])
    return picked[:4]


def _pick_expression_from_pool(
    app_id: str,
    seed_id: str,
    tpl: dict[str, Any],
    expr_pool: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> str:
    for item in expr_pool:
        if item.get("enabled", True) and item.get("target_type") == "app" and item.get("target_id") == app_id:
            choices = [str(x).strip() for x in (item.get("expressions") or []) if str(x).strip()]
            if choices:
                return choices[_det_index(seed_id, f"expr:{app_id}", len(choices))]
    if app_id in (tpl.get("aliases") or {}):
        return tpl["aliases"][app_id]
    cn = cfg["business_rules"]["app_catalog"][app_id]["cn"]
    return cn[:2] + "那边" if len(cn) > 2 else f"常用{cn}"


def _select_coupled_apps(observed_apps: list[str], tpl: dict[str, Any], valid_apps: set[str]) -> list[str]:
    """Keep observed apps that align with the archetype first, then pad from archetype primary_apps."""
    tpl_set = set(tpl["primary_apps"])
    chosen: list[str] = []
    for app_id in observed_apps:
        if app_id in tpl_set and app_id in valid_apps and app_id not in chosen:
            chosen.append(app_id)
    for app_id in tpl["primary_apps"]:
        if app_id in valid_apps and app_id not in chosen:
            chosen.append(app_id)
    for app_id in observed_apps:
        if app_id in valid_apps and app_id not in chosen:
            chosen.append(app_id)
    return chosen[:4]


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
    *,
    total_users: int = 6,
    catalog: dict[str, Any] | None = None,
    used_archetype_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Build deterministic rule-anchored persona shell from extensible persona_catalog.json."""
    cat = catalog or load_persona_catalog()
    valid_apps = set(cfg["business_rules"]["app_catalog"].keys())
    observed_apps = _observed_canonical_apps(seed, valid_apps)
    tpl = _infer_archetype_template(seed, user_idx, observed_apps, cat.get("archetypes") or ARCHETYPE_PROFILES, used_archetype_counts)
    pkg_tier = _infer_package_tier(seed, user_idx, total_users=total_users)
    pkg_info = cfg["business_rules"]["packages"][pkg_tier]
    mos_cfg = cfg["business_rules"]["mos"]

    apps = _select_coupled_apps(observed_apps, tpl, valid_apps)
    cells = _extract_cell_ids(seed)
    active_hours = _extract_active_hours(seed)
    venues = list(tpl["venues"])
    loc_map = {cells[i]: venues[i % len(venues)] for i in range(len(cells))}

    expr_pool = cat.get("personalized_expression_pool") or []
    aliases: dict[str, str] = {}
    for app_id in apps:
        aliases[app_id] = _pick_expression_from_pool(app_id, seed["seed_id"], tpl, expr_pool, cfg)

    behavior_tags = _match_behavior_tags(seed, pkg_tier, apps, active_hours, cat.get("behavior_tags") or [])
    comm_pool = cat.get("communication_personalities") or [
        {"id": "Precise", "label": "干练精确配合型", "behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位"},
        {"id": "Partial-Vague", "label": "随性挤牙膏型", "behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问"},
        {"id": "Refusal", "label": "省心甩手型", "behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认"},
        {"id": "Off-Focus", "label": "爱吐槽跑题型", "behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失"},
        {"id": "Contradictory", "label": "急躁易变型", "behavior": "中途容易改口变更画质或时间，最终以改口后的新条件为准"},
    ]
    comm_personality = dict(comm_pool[user_idx % len(comm_pool)])

    return {
        "persona_id": f"USER_{user_idx + 1:03d}",
        "source_seed_id": seed["seed_id"],
        "source_user_id": seed["source_user_id"],
        "activity_tier": seed["activity_tier"],
        "activity_quantile": seed["activity_quantile"],
        "archetype": tpl["archetype"],
        "archetype_id": tpl.get("id", tpl["archetype"]),
        "communication_personality": comm_personality,
        "behavior_tags": behavior_tags,
        "package_tier": pkg_tier,
        "package_cn": pkg_info["cn"],
        "mos_target": mos_cfg["target_by_package"][pkg_tier],
        "mos_baseline": mos_cfg["baseline_by_package"][pkg_tier],
        "allow_low_latency_boost": bool(pkg_info.get("allow_low_latency_boost", False)),
        "allow_uplink_boost": bool(pkg_info.get("allow_uplink_boost", False)),
        "dominant_apps": apps,
        "active_hours": active_hours,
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
    """Enrich all seeds via extensible persona_catalog + diversity balancing + optional cached LLM customization."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    catalog = load_persona_catalog()
    use_llm = bool(cfg["llm"]["enabled"] and cfg["llm"]["enrich_with_llm"] and llm_client is not None)
    personas: list[dict[str, Any]] = []
    used_archetypes: dict[str, int] = {}
    total_users = len(seeds)

    for idx, seed in enumerate(seeds):
        persona = enrich_seed_deterministic(
            seed, idx, cfg, total_users=total_users, catalog=catalog, used_archetype_counts=used_archetypes
        )
        used_archetypes[persona["archetype"]] = used_archetypes.get(persona["archetype"], 0) + 1
        if use_llm:
            cache_file = cache_dir / f"enrich_v4_{seed['seed_id']}_{persona['archetype_id']}.json"
            if cfg["llm"].get("enable_cache", True) and cache_file.exists():
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if _valid_enrichment_json(cached):
                    _merge_llm_enrichment(persona, cached)
            else:
                payload = {
                    "persona_id": persona["persona_id"],
                    "archetype": persona["archetype"],
                    "behavior_tags": [t["name"] for t in (persona.get("behavior_tags") or [])],
                    "tag_effects": [t["prompt_effect"] for t in (persona.get("behavior_tags") or []) if t.get("prompt_effect")],
                    "dominant_apps": {
                        a: {
                            "cn": cfg["business_rules"]["app_catalog"][a]["cn"],
                            "sub_services": cfg["business_rules"]["app_catalog"][a]["sub_services"],
                        }
                        for a in persona["dominant_apps"]
                    },
                    "active_hours": persona["active_hours"],
                    "package_cn": persona["package_cn"],
                    "suggested_aliases": persona["private_aliases"],
                }
                res = llm_client.call_json_sync(
                    model=cfg["llm"]["generator_model"],
                    system=PERSONA_ENRICH_SYSTEM,
                    user=json.dumps(payload, ensure_ascii=False),
                    max_tokens=450,
                    tag=f"enrich_v4:{persona['persona_id']}",
                )
                if res and _valid_enrichment_json(res):
                    _merge_llm_enrichment(persona, res)
                    cache_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        personas.append(persona)

    logger.info("Enriched %d personas (llm_enabled=%s, archetypes=%s)", len(personas), use_llm, dict(used_archetypes))
    return personas


def _valid_enrichment_json(res: dict[str, Any]) -> bool:
    raw = json.dumps(res, ensure_ascii=False).lower()
    if any(tok in raw for tok in BANNED_STYLE_TOKENS):
        return False
    return bool(res.get("speaking_style") and isinstance(res.get("venues"), list) and len(res["venues"]) >= 2)


def _merge_llm_enrichment(persona: dict[str, Any], res: dict[str, Any]) -> None:
    persona["speaking_style"] = str(res["speaking_style"]).strip()
    if isinstance(res.get("verbal_habits"), list) and res["verbal_habits"]:
        cleaned = [str(x).strip() for x in res["verbal_habits"][:5] if not any(b in str(x) for b in BANNED_STYLE_TOKENS)]
        if cleaned:
            persona["verbal_habits"] = cleaned
    if isinstance(res.get("forbidden_phrases"), list) and res["forbidden_phrases"]:
        persona["forbidden_phrases"] = [str(x).strip() for x in res["forbidden_phrases"][:5]]
    if isinstance(res.get("private_aliases"), dict):
        for app_id, alias in res["private_aliases"].items():
            a_txt = str(alias).strip()
            if app_id in persona["dominant_apps"] and a_txt and not any(b in a_txt for b in BANNED_STYLE_TOKENS):
                # Never assign livestream-only alias to non-live apps
                if app_id not in ("douyin_live", "huya_live") and any(w in a_txt for w in ("开播", "推流", "直播")):
                    continue
                persona["private_aliases"][app_id] = a_txt
    venues = [str(v).strip() for v in (res.get("venues") or []) if str(v).strip()]
    if len(venues) >= len(persona["cell_ids"]):
        persona["location_mapping_hidden"] = {
            cid: venues[i] for i, cid in enumerate(persona["cell_ids"])
        }
    persona["enrichment_source"] = "hybrid_rule_and_llm"
