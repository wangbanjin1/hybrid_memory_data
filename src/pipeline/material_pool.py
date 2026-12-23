"""Pluggable domain material pack for persona-free hierarchical sample instantiation.

Decouples domain-specific surface materials (app whitelist, KQI builders, venue-cell pairs,
3GPP Option-1 semi-structured form builders, and anti-collision unseen-app sampling) from the
abstract 5-stage planning layer, keyed deterministically by (combo_fingerprint, variant_seed).
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
from abc import ABC, abstractmethod
from datetime import date
from typing import Any

from src.pipeline.llm_generator import REQUIRED_3GPP_OPT1_KEYS, check_clean_text
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

# Planner short app key -> canonical configs/default.json app_catalog key
PLANNER_APP_TO_CATALOG: dict[str, str] = {
    "tencentmeeting": "tencentmeeting",
    "dingtalk_meeting": "dingtalk_meeting",
    "douyin": "douyin_live",
    "douyin_live": "douyin_live",
    "huya_live": "huya_live",
    "wangzherongyao": "wangzherongyao_game",
    "wangzherongyao_game": "wangzherongyao_game",
    "sanjiaozhouxingdong_game": "sanjiaozhouxingdong_game",
    "tencent_start_cloudgame": "tencent_start_cloudgame",
    "weixin": "weixin_voip",
    "weixin_voip": "weixin_voip",
    "bilibili": "bilibili_vod",
    "bilibili_vod": "bilibili_vod",
    "youku_vod": "youku_vod",
    "baidu_netdisk": "baidupan_file",
    "baidupan_file": "baidupan_file",
}

SUB_SERVICE_TO_BUSINESS: dict[str, str] = {
    "会议": "meeting",
    "开直播": "openlive",
    "看直播": "video",
    "视频": "video",
    "短视频": "short_video",
    "游戏": "game",
    "云游戏": "cloudgame",
    "视频通话": "voip",
    "语音通话": "voip",
    "大文件传输": "download",
    "网页浏览": "browsing",
}

VENUE_CELL_POOL: list[dict[str, str]] = [
    {"venue": "国贸写字楼会议室", "cell_id": "CELL_BJ_GM_0104", "scene_tag": "办公"},
    {"venue": "中关村园区办公区", "cell_id": "CELL_BJ_ZGC_0209", "scene_tag": "办公"},
    {"venue": "陆家嘴金融中心会议室", "cell_id": "CELL_SH_LJZ_0302", "scene_tag": "办公"},
    {"venue": "望京住宅区书房", "cell_id": "CELL_BJ_WJ_0412", "scene_tag": "居家"},
    {"venue": "南山科技园公寓客厅", "cell_id": "CELL_SZ_NS_0518", "scene_tag": "居家"},
    {"venue": "西湖区住宅卧室", "cell_id": "CELL_HZ_XH_0621", "scene_tag": "居家"},
    {"venue": "国家会议中心主会场", "cell_id": "CELL_BJ_NCC_0701", "scene_tag": "大型场馆"},
    {"venue": "上海世博展览馆二号厅", "cell_id": "CELL_SH_SB_0805", "scene_tag": "大型场馆"},
]

ANCHOR_DATE_POOL: list[str] = [
    "2026-06-30",
    "2026-07-24",
    "2026-08-31",
    "2026-09-18",
    "2026-10-31",
    "2026-11-20",
]

ALIAS_POOL: dict[str, list[str]] = {
    "meeting": ["周会专线", "部门大屏会", "常规办公会"],
    "openlive": ["晚间直播间", "清晰推流档", "高清开播档"],
    "video": ["追剧模式", "大屏观影档", "高清看片"],
    "game": ["开黑稳帧", "排位低时延", "团战稳网"],
    "cloudgame": ["云端高帧档", "手柄畅玩档", "高清云玩"],
    "voip": ["高清视频连线", "日常通话档", "清晰语音视频"],
    "download": ["大包快传", "素材同步档", "高速回传"],
}

TONE_POOL: list[str] = ["简洁直白", "口语偏急", "礼貌协商", "带场景背景"]

PACKAGE_CN: dict[str, str] = {
    "normal": "标准档",
    "vip": "黄金VIP档",
    "super_vip": "钻石SVIP档",
}


def validate_3gpp_opt1_payload(raw_text: str) -> list[str]:
    """Strictly validate a serialized 3GPP Option-1 8-field form (0 missing, 0 extra, 0 empty, clean text)."""
    errors: list[str] = []
    if not isinstance(raw_text, str) or not raw_text.strip():
        return ["3GPP_OPT1:empty_payload"]
    try:
        obj = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return [f"3GPP_OPT1:invalid_json:{exc.msg}"]
    if not isinstance(obj, dict):
        return ["3GPP_OPT1:not_json_object"]

    req_set = set(REQUIRED_3GPP_OPT1_KEYS)
    missing = [k for k in REQUIRED_3GPP_OPT1_KEYS if k not in obj]
    extra = sorted(set(obj.keys()) - req_set)
    empty = [k for k in REQUIRED_3GPP_OPT1_KEYS if k in obj and not str(obj[k]).strip()]
    if missing:
        errors.append(f"3GPP_OPT1:missing_keys:{missing}")
    if extra:
        errors.append(f"3GPP_OPT1:extra_keys:{extra}")
    if empty:
        errors.append(f"3GPP_OPT1:empty_values:{empty}")

    joined = " ".join(str(obj.get(k, "")) for k in REQUIRED_3GPP_OPT1_KEYS)
    txt_errs = check_clean_text(joined)
    errors.extend(f"3GPP_OPT1:clean_text:{e}" for e in txt_errs)
    return errors


class DomainMaterialPack(ABC):
    """Abstract interface for pluggable domain material packs (e.g., network assurance, edge compute)."""

    domain_id: str
    domain_cn: str

    @abstractmethod
    def resolve_catalog_app(self, planner_app: str, rule_engine: BusinessRuleEngine) -> str:
        """Map planner app key to domain whitelist identifier."""

    @abstractmethod
    def resolve_business_id(
        self, sub_service: str, catalog_app: str, rule_engine: BusinessRuleEngine
    ) -> str:
        """Map sub-service and app to domain business category."""

    @abstractmethod
    def build_compliant_kqi(
        self,
        rule_engine: BusinessRuleEngine,
        catalog_app: str,
        sub_service: str,
        package_tier: str,
        *,
        alt: bool = False,
    ) -> tuple[dict[str, Any], str]:
        """Build domain-compliant KQI parameters and human-readable Chinese label."""

    @abstractmethod
    def pick_variant_materials(
        self,
        combo_fingerprint: str,
        variant_seed: int = 0,
        *,
        explicit_anchor_date: str | None = None,
    ) -> dict[str, Any]:
        """Deterministically sample domain surface materials from (combo_fingerprint, variant_seed)."""

    @abstractmethod
    def pick_unseen_app(
        self,
        used_apps: set[str],
        combo_fingerprint: str,
        variant_seed: int,
        rule_engine: BusinessRuleEngine,
        *,
        exclude_apps: set[str] | None = None,
    ) -> tuple[str, str]:
        """Deterministically select an unseen (catalog_app, sub_service) avoiding collisions."""

    @abstractmethod
    def build_3gpp_opt1_form(
        self,
        *,
        intent_id: str,
        intent_type: str,
        intent_description: str,
        target_object: str,
        constraint: str,
        target: str,
        priority: str = "常规",
        issuer: str = "个人用户",
    ) -> dict[str, str]:
        """Build strict 3GPP Option-1 8-field semi-structured form dict."""


class NetworkAssuranceMaterialPack(DomainMaterialPack):
    """Network experience assurance domain material pack aligned to configs/default.json."""

    domain_id = "network_assurance"
    domain_cn = "移动网络体验保障"

    def resolve_catalog_app(self, planner_app: str, rule_engine: BusinessRuleEngine) -> str:
        mapped = PLANNER_APP_TO_CATALOG.get(planner_app, planner_app)
        if mapped not in rule_engine.apps:
            raise ValueError(f"应用标识 {planner_app} (映射={mapped}) 不在 BusinessRuleEngine 白名单内")
        return mapped

    def resolve_business_id(
        self, sub_service: str, catalog_app: str, rule_engine: BusinessRuleEngine
    ) -> str:
        app_info = rule_engine.apps[catalog_app]
        if sub_service not in app_info.get("sub_services", []):
            raise ValueError(
                f"子业务 {sub_service} 不属于应用 {catalog_app} 支持列表 {app_info.get('sub_services')}"
            )
        biz_id = SUB_SERVICE_TO_BUSINESS.get(sub_service)
        if not biz_id or biz_id not in rule_engine.businesses:
            raise ValueError(f"无法将子业务 {sub_service} 映射到合法业务大类")
        return biz_id

    def build_compliant_kqi(
        self,
        rule_engine: BusinessRuleEngine,
        catalog_app: str,
        sub_service: str,
        package_tier: str,
        *,
        alt: bool = False,
    ) -> tuple[dict[str, Any], str]:
        biz_id = self.resolve_business_id(sub_service, catalog_app, rule_engine)
        biz = rule_engine.businesses[biz_id]
        pkg = rule_engine.packages[package_tier]
        base_kqi = dict(rule_engine.apps[catalog_app].get("default_kqi") or {})

        cap_res = pkg["max_resolution_by_business"].get(biz_id)
        valid_res = [r for r in (biz.get("resolutions") or []) if cap_res is not None and r <= cap_res]
        if valid_res and sub_service != "语音通话":
            chosen_res = valid_res[-1] if not alt else (valid_res[-2] if len(valid_res) >= 2 else valid_res[0])
            base_kqi["resolution"] = chosen_res
        else:
            base_kqi["resolution"] = None

        rtt_opts = rule_engine.clean_rtt_options(biz_id, package_tier)
        if "rtt_ms" in base_kqi or "rtt_ms" in rule_engine.required_kqi_for(biz_id, sub_service):
            base_kqi["rtt_ms"] = rtt_opts[0] if not alt else rtt_opts[-1]
        if "jitter_ms" in rule_engine.required_kqi_for(biz_id, sub_service):
            base_kqi.setdefault("jitter_ms", 10 if not alt else 18)
        if "buffer_ms" in rule_engine.required_kqi_for(biz_id, sub_service):
            base_kqi.setdefault("buffer_ms", 800 if not alt else 1200)
        if biz_id == "download":
            max_br = int(biz["bitrate_max_kbps"])
            base_kqi["bitrate_kbps"] = min(12000, max_br) if not alt else min(8000, max_br)
        elif base_kqi.get("bitrate_kbps") is not None:
            max_br = int(biz["bitrate_max_kbps"])
            base_kqi["bitrate_kbps"] = min(int(base_kqi["bitrate_kbps"]), max_br)
            if alt and biz_id == "openlive":
                base_kqi["bitrate_kbps"] = max(2000, int(base_kqi["bitrate_kbps"] // 2))

        errs = rule_engine.validate_kqi(biz_id, base_kqi, sub_service)
        if errs:
            raise ValueError(f"构造的 KQI 未通过 BusinessRuleEngine 校验 ({catalog_app}/{sub_service}): {errs}")

        if base_kqi.get("resolution") is not None:
            label = f"分辨率{base_kqi['resolution']}P，时延不超过{base_kqi.get('rtt_ms', 50)}毫秒"
        elif biz_id == "game":
            label = f"往返时延不超过{base_kqi['rtt_ms']}毫秒，抖动不超过{base_kqi.get('jitter_ms', 10)}毫秒"
        elif biz_id == "download":
            label = f"传输速率{base_kqi['bitrate_kbps'] // 1000}兆每秒，时延不超过{base_kqi.get('rtt_ms', 60)}毫秒"
        else:
            label = f"时延不超过{base_kqi.get('rtt_ms', 50)}毫秒"
        return base_kqi, label

    def pick_variant_materials(
        self,
        combo_fingerprint: str,
        variant_seed: int = 0,
        *,
        explicit_anchor_date: str | None = None,
    ) -> dict[str, Any]:
        seed_int = int(
            hashlib.sha256(f"{self.domain_id}:{combo_fingerprint}:{variant_seed}".encode("utf-8")).hexdigest()[:12],
            16,
        )
        rng = random.Random(seed_int)

        anchor_str = explicit_anchor_date or rng.choice(ANCHOR_DATE_POOL)
        anchor_dt = date.fromisoformat(anchor_str)
        office_venues = [v for v in VENUE_CELL_POOL if v["scene_tag"] == "办公"]
        home_venues = [v for v in VENUE_CELL_POOL if v["scene_tag"] == "居家"]
        all_venues = list(VENUE_CELL_POOL)

        main_vc = rng.choice(office_venues)
        side_vc = rng.choice(home_venues)
        noise_candidates = [v for v in all_venues if v["cell_id"] not in {main_vc["cell_id"], side_vc["cell_id"]}]
        noise_vc = rng.choice(noise_candidates)

        aliases = {biz: rng.choice(opts) for biz, opts in ALIAS_POOL.items()}
        tone = rng.choice(TONE_POOL)
        return {
            "domain_id": self.domain_id,
            "domain_cn": self.domain_cn,
            "variant_seed": variant_seed,
            "anchor_date": anchor_dt.isoformat(),
            "main_venue_cell": main_vc,
            "side_venue_cell": side_vc,
            "noise_venue_cell": noise_vc,
            "aliases": aliases,
            "tone": tone,
        }

    def pick_unseen_app(
        self,
        used_apps: set[str],
        combo_fingerprint: str,
        variant_seed: int,
        rule_engine: BusinessRuleEngine,
        *,
        exclude_apps: set[str] | None = None,
    ) -> tuple[str, str]:
        blocked = {self.resolve_catalog_app(a, rule_engine) for a in used_apps if a in PLANNER_APP_TO_CATALOG or a in rule_engine.apps}
        if exclude_apps:
            blocked |= {
                self.resolve_catalog_app(a, rule_engine)
                for a in exclude_apps
                if a in PLANNER_APP_TO_CATALOG or a in rule_engine.apps
            }
        candidates = [
            (app_key, info["sub_services"][0])
            for app_key, info in sorted(rule_engine.apps.items())
            if app_key not in blocked and info.get("sub_services")
        ]
        if not candidates:
            # Fallback to any whitelist app not in used_apps alone
            used_only = {
                self.resolve_catalog_app(a, rule_engine)
                for a in used_apps
                if a in PLANNER_APP_TO_CATALOG or a in rule_engine.apps
            }
            candidates = [
                (app_key, info["sub_services"][0])
                for app_key, info in sorted(rule_engine.apps.items())
                if app_key not in used_only and info.get("sub_services")
            ]
        if not candidates:
            raise ValueError("领域白名单中无可用的未见应用")
        seed_int = int(
            hashlib.sha256(f"unseen:{combo_fingerprint}:{variant_seed}:{sorted(blocked)}".encode("utf-8")).hexdigest()[:12],
            16,
        )
        rng = random.Random(seed_int)
        return rng.choice(candidates)

    def build_3gpp_opt1_form(
        self,
        *,
        intent_id: str,
        intent_type: str,
        intent_description: str,
        target_object: str,
        constraint: str,
        target: str,
        priority: str = "常规",
        issuer: str = "个人用户",
    ) -> dict[str, str]:
        form = {
            "Intent ID": intent_id,
            "Issuer/Owner": issuer,
            "Intent Priority": priority,
            "Intent type": intent_type,
            "Intent Description": intent_description,
            "Object": target_object,
            "Constraint": constraint,
            "target": target,
        }
        # Guarantee exact 8-key ordering and non-empty values
        ordered = {k: str(form[k]).strip() for k in REQUIRED_3GPP_OPT1_KEYS}
        errs = validate_3gpp_opt1_payload(json.dumps(ordered, ensure_ascii=False))
        if errs:
            raise ValueError(f"生成的 3GPP Option-1 表单未通过 8 字段校验: {errs}")
        return ordered


DEFAULT_DOMAIN_PACK = NetworkAssuranceMaterialPack()


# Backwards-compatible functional wrappers delegating to DEFAULT_DOMAIN_PACK
def resolve_catalog_app(planner_app: str, rule_engine: BusinessRuleEngine) -> str:
    return DEFAULT_DOMAIN_PACK.resolve_catalog_app(planner_app, rule_engine)


def resolve_business_id(sub_service: str, catalog_app: str, rule_engine: BusinessRuleEngine) -> str:
    return DEFAULT_DOMAIN_PACK.resolve_business_id(sub_service, catalog_app, rule_engine)


def build_compliant_kqi(
    rule_engine: BusinessRuleEngine,
    catalog_app: str,
    sub_service: str,
    package_tier: str,
    *,
    alt: bool = False,
) -> tuple[dict[str, Any], str]:
    return DEFAULT_DOMAIN_PACK.build_compliant_kqi(
        rule_engine, catalog_app, sub_service, package_tier, alt=alt
    )


def pick_variant_materials(
    combo_fingerprint: str,
    variant_seed: int = 0,
    *,
    explicit_anchor_date: str | None = None,
) -> dict[str, Any]:
    return DEFAULT_DOMAIN_PACK.pick_variant_materials(
        combo_fingerprint, variant_seed, explicit_anchor_date=explicit_anchor_date
    )
