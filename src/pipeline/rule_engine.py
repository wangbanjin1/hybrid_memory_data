"""Game-solving-aligned business rule engine + 3GPP 6G Intent Option 2 builder (V3.1).

Key V3.1 changes:
- Removed artificial `max_mos_allowance` upper cap; package limits are evaluated strictly by
  objective entitlement boundaries (max_resolution_by_business, allow_low_latency_boost, allow_uplink_boost).
- MosModel (`P1-P5`) performs its true job: ensuring every smooth ticket & legal GT meets `mos >= baseline`.
- Adjacent 1-step resolution downgrade (`next_lower_resolution`) for weak-coverage procedural lessons.
- Standardized 3GPP 6G Intent Option 2 builder for Ground Truth output.
"""

from __future__ import annotations

import copy
import math
from typing import Any

from .traffic_direction import direction_policy


def _clip(x: float, lo: float = 1.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, x))


def bitrate_score(bitrate_kbps: float) -> float:
    return 5.0 / (1.0 + math.exp(-bitrate_kbps / 928.984))


def resolution_score(resolution: float) -> float:
    return 5.0 / (1.0 + math.exp(-resolution / 410.0))


def rtt_score(rtt_ms: float) -> float:
    return 4.0 * math.exp(-0.0035 * rtt_ms) + 1.0


def loss_score(loss_ratio: float) -> float:
    return 4.0 * math.exp(-180.94 * loss_ratio) + 1.0


def stall_score(stall_ratio: float) -> float:
    return 5.0 - 4.0 * stall_ratio


def initial_buffer_score(buffer_ms: float) -> float:
    return 4.0 * math.exp(-0.0003 * buffer_ms) + 1.0


class BusinessRuleEngine:
    """Deterministic validator, MOS baseline evaluator, and 3GPP Intent builder."""

    def __init__(self, business_rules: dict[str, Any]) -> None:
        self.rules = business_rules
        self.mos_cfg = business_rules["mos"]
        self.packages = business_rules["packages"]
        self.businesses = business_rules["businesses"]
        self.apps = business_rules["app_catalog"]

    def resolve_business_id(self, app_id: str, sub_service: str | None = None) -> str | None:
        app_spec = self.apps.get(app_id)
        if not app_spec:
            return None
        overrides = app_spec.get("sub_service_business_override") or {}
        if sub_service and sub_service in overrides:
            return overrides[sub_service]
        return app_spec["business_id"]

    def assurance_direction(self, business_id: str, requested: str = "未指定",
                            transfer: str | None = None) -> dict[str, Any]:
        """Resolve the recommended policy without changing package entitlements."""
        return direction_policy(self.businesses[business_id]["traffic_dir"], requested, transfer)

    def package_baseline(self, package_tier: str) -> float:
        return float(self.mos_cfg["baseline_by_package"][package_tier])

    def evaluate_mos(
        self,
        kqi: dict[str, Any],
        business_id: str,
        stream_phase: str = "steady",
    ) -> float | None:
        """Compute exact MOS score using P1-P5 formulas; returns None for non-key businesses."""
        biz = self.businesses.get(business_id)
        if not biz or not biz.get("is_key_business"):
            return None
        formula_profile = self.mos_cfg["mapping"][business_id]
        w1, w2, g1, g2 = self.mos_cfg["formula_groups"][formula_profile]

        bitrate = kqi.get("bitrate_kbps")
        if bitrate is None:
            bitrate = self._infer_bitrate(business_id, kqi.get("resolution"))
        q = 4.5 if formula_profile == "P5" else bitrate_score(float(bitrate))
        if formula_profile != "P5" and kqi.get("resolution") is not None:
            q = _clip(5.0 - 4.0 * (w1 * (5.0 - q) + w2 * (5.0 - resolution_score(float(kqi["resolution"])))))

        loss = kqi.get("loss_ratio")
        stall = kqi.get("stall_ratio")
        if loss is None and stall is None:
            loss = 0.001
        if loss is None:
            v = stall_score(float(stall))
        elif stall is None:
            v = loss_score(float(loss))
        else:
            v = _clip(5.0 - 4.0 * (g1 * (5.0 - loss_score(float(loss))) + g2 * (5.0 - stall_score(float(stall)))))

        if stream_phase == "initial" and formula_profile in ("P3", "P4") and kqi.get("buffer_ms") is not None:
            i_score = initial_buffer_score(float(kqi["buffer_ms"]))
        else:
            rtt = float(kqi.get("rtt_ms", 40.0))
            i_score = rtt_score(rtt)

        weights = self.mos_cfg["weights"]
        mos = weights["quality"] * q + weights["interaction"] * i_score + weights["view"] * v
        return round(_clip(mos), 3)

    def _infer_bitrate(self, business_id: str, resolution: int | None) -> float:
        profiles = self.businesses[business_id].get("media_profiles") or []
        for res, br in profiles:
            if res == resolution:
                return float(br)
        return float(profiles[-1][1]) if profiles else 1500.0

    def next_lower_resolution(self, business_id: str, current_res: int | None) -> int | None:
        """Return adjacent 1-step lower legal resolution (e.g. 1080->720, 720->540/480)."""
        res_list = sorted(self.businesses[business_id].get("resolutions") or [])
        if not res_list or current_res is None:
            return current_res
        lower = [r for r in res_list if r < current_res]
        return lower[-1] if lower else res_list[0]

    def required_kqi_for(self, business_id: str, sub_service: str | None = None) -> list[str]:
        """Return category-specific required KQI keys (e.g., video=resolution+rtt_ms, game=rtt_ms+jitter_ms, short_video=buffer_ms+rtt_ms)."""
        biz = self.businesses.get(business_id) or {}
        by_sub = biz.get("required_kqi_by_sub_service") or {}
        if sub_service and sub_service in by_sub:
            return list(by_sub[sub_service])
        return list(biz.get("required_kqi") or [])

    def optional_kqi_for(self, business_id: str, sub_service: str | None = None) -> list[str]:
        """Return category-specific optional KQI keys excluding required keys."""
        biz = self.businesses.get(business_id) or {}
        req = set(self.required_kqi_for(business_id, sub_service))
        return [k for k in (biz.get("optional_kqi") or []) if k not in req]

    def validate_kqi(
        self,
        business_id: str,
        kqi: dict[str, Any],
        sub_service: str | None = None,
    ) -> list[str]:
        """Check business whitelist, per-category required KQI keys, and range_catalog bounds."""
        errors: list[str] = []
        biz = self.businesses.get(business_id)
        if not biz:
            return [f"UNKNOWN_BUSINESS:{business_id}"]

        req_keys = self.required_kqi_for(business_id, sub_service)
        for req in req_keys:
            if kqi.get(req) is None:
                errors.append(f"MISSING_REQUIRED_KQI:{business_id}.{req}")

        valid_res = [] if (sub_service == "语音通话") else (biz.get("resolutions") or [])
        res = kqi.get("resolution")
        if valid_res:
            if res is not None and res not in valid_res:
                errors.append(f"INVALID_RESOLUTION:{business_id}={res} not in {valid_res}")
        elif res is not None:
            errors.append(f"UNEXPECTED_RESOLUTION:{business_id} must have resolution=null")

        rtt = kqi.get("rtt_ms")
        if rtt is not None:
            _, _, _, hi = biz["latency_ms_bounds"]
            if not (0 <= float(rtt) <= hi):
                errors.append(f"RTT_OUT_OF_RANGE:{rtt} not in [0,{hi}]")

        loss = kqi.get("loss_ratio")
        if loss is not None:
            _, _, _, hi_loss = biz["loss_ratio_bounds"]
            if not (0.0 <= float(loss) <= hi_loss):
                errors.append(f"LOSS_OUT_OF_RANGE:{loss} not in [0,{hi_loss}]")

        stall = kqi.get("stall_ratio")
        if stall is not None and not (0.0 <= float(stall) <= 1.0):
            errors.append(f"STALL_OUT_OF_RANGE:{stall}")

        br = kqi.get("bitrate_kbps")
        if br is not None and not (0.0 < float(br) <= float(biz["bitrate_max_kbps"])):
            errors.append(f"BITRATE_OUT_OF_RANGE:{br} > {biz['bitrate_max_kbps']}")
        return errors

    def clean_rtt_options(self, business_id: str, package_tier: str) -> list[int]:
        """Return clean game_solving-aligned discrete latency upper bounds (ms) for a business & package."""
        allow_boost = bool(self.packages.get(package_tier, {}).get("allow_low_latency_boost", False))
        if business_id == "game":
            return [30, 50] if allow_boost else [50, 80]
        if business_id in ("video", "short_video"):
            return [60, 80] if allow_boost else [80, 100]
        if business_id == "download":
            return [60, 100]
        return [40, 50, 80] if allow_boost else [50, 80]

    def ensure_meets_baseline(
        self,
        package_tier: str,
        business_id: str,
        kqi: dict[str, Any],
        sub_service: str | None = None,
    ) -> dict[str, Any]:
        """Ensure a smooth/legal KQI respects package entitlement, per-category required KQI, clean RTT, AND `mos >= baseline`."""
        pkg = self.packages[package_tier]
        biz = self.businesses[business_id]
        cand = copy.deepcopy(kqi)
        valid_res = [] if sub_service == "语音通话" else sorted(biz.get("resolutions") or [])
        max_res = (pkg.get("max_resolution_by_business") or {}).get(business_id)
        if valid_res:
            allowed = [r for r in valid_res if max_res is None or r <= max_res]
            if cand.get("resolution") not in allowed:
                cand["resolution"] = allowed[-1] if allowed else valid_res[0]
            cand["bitrate_kbps"] = self._infer_bitrate(business_id, cand["resolution"])
        else:
            cand["resolution"] = None
            if business_id == "short_video":
                cand.setdefault("buffer_ms", 600.0)
                cand.setdefault("bitrate_kbps", 2500.0)
            elif business_id == "game":
                cand.setdefault("jitter_ms", 10.0)

        baseline = self.package_baseline(package_tier)
        if not biz.get("is_key_business"):
            return cand

        mos = self.evaluate_mos(cand, business_id) or 0.0
        if mos < baseline:
            for r_val in sorted(self.clean_rtt_options(business_id, package_tier)):
                if float(cand.get("rtt_ms", 100)) > r_val:
                    cand["rtt_ms"] = float(r_val)
                    mos = self.evaluate_mos(cand, business_id) or 0.0
                    if mos >= baseline:
                        return cand
            cand["loss_ratio"] = min(float(cand.get("loss_ratio", 0.001)), 0.0005)
            cand["stall_ratio"] = min(float(cand.get("stall_ratio", 0.01)), 0.005)
            mos = self.evaluate_mos(cand, business_id) or 0.0
            if mos < baseline and valid_res:
                allowed = [r for r in valid_res if max_res is None or r <= max_res]
                for r in allowed:
                    cand["resolution"] = r
                    cand["bitrate_kbps"] = self._infer_bitrate(business_id, r)
                    if (self.evaluate_mos(cand, business_id) or 0.0) >= baseline:
                        break
        return cand

    def check_package_compliance(
        self,
        package_tier: str,
        business_id: str,
        requested_kqi: dict[str, Any],
    ) -> dict[str, Any]:
        """Check business range + objective package entitlements (max resolution / boost packs) + MOS >= baseline."""
        pkg = self.packages[package_tier]
        reasons: list[str] = list(self.validate_kqi(business_id, requested_kqi))
        req_mos = self.evaluate_mos(requested_kqi, business_id) if not reasons else None
        max_res = (pkg.get("max_resolution_by_business") or {}).get(business_id)

        if max_res is not None and requested_kqi.get("resolution") is not None:
            if int(requested_kqi["resolution"]) > int(max_res):
                reasons.append(f"EXCEEDS_PACKAGE_MAX_RESOLUTION:{requested_kqi['resolution']}>{max_res}")
        if not pkg.get("allow_low_latency_boost", False) and requested_kqi.get("rtt_ms") is not None:
            if float(requested_kqi["rtt_ms"]) < 25.0:
                reasons.append("REQUIRES_LOW_LATENCY_BOOST_ENTITLEMENT")

        alt_kqi = (
            self.suggest_in_tier_kqi(package_tier, business_id, requested_kqi)
            if reasons
            else self.ensure_meets_baseline(package_tier, business_id, requested_kqi)
        )
        return {
            "compliant": len(reasons) == 0,
            "reasons": reasons,
            "requested_mos": req_mos,
            "package_mos_baseline": self.package_baseline(package_tier),
            "suggested_kqi": alt_kqi,
            "suggested_mos": self.evaluate_mos(alt_kqi, business_id),
        }

    def suggest_in_tier_kqi(
        self,
        package_tier: str,
        business_id: str,
        requested_kqi: dict[str, Any],
    ) -> dict[str, Any]:
        """Compute highest legal in-tier KQI alternative that respects entitlements and meets MOS >= baseline."""
        pkg = self.packages[package_tier]
        biz = self.businesses[business_id]
        cand = copy.deepcopy(requested_kqi)
        valid_res = sorted(biz.get("resolutions") or [])
        max_res = (pkg.get("max_resolution_by_business") or {}).get(business_id)
        if valid_res:
            allowed = [r for r in valid_res if max_res is None or r <= max_res]
            cand["resolution"] = allowed[-1] if allowed else valid_res[0]
            cand["bitrate_kbps"] = self._infer_bitrate(business_id, cand["resolution"])
        else:
            cand["resolution"] = None

        lo_rtt, good_rtt, _, hi_rtt = biz["latency_ms_bounds"]
        min_rtt = lo_rtt if pkg.get("allow_low_latency_boost", False) else max(25.0, float(lo_rtt))
        cand["rtt_ms"] = round(max(min_rtt, min(float(cand.get("rtt_ms", good_rtt)), float(good_rtt))), 1)
        cand["loss_ratio"] = min(float(cand.get("loss_ratio", 0.001)), float(biz["loss_ratio_bounds"][1]))
        cand["stall_ratio"] = min(float(cand.get("stall_ratio", 0.01)), 0.02)
        return self.ensure_meets_baseline(package_tier, business_id, cand)

    def build_3gpp_intent_option2(
        self,
        intent_id: str,
        issuer_id: str,
        app_id: str,
        sub_service: str,
        start_time: str,
        end_time: str,
        duration_min: int,
        kqi: dict[str, Any],
        priority: int = 2,
        location_area: str | None = None,
        allocation_mode: str = "CN_dynamic",
        target_date: str | None = None,
        *,
        include_optional: bool = True,
    ) -> dict[str, Any]:
        """Construct standardized 3GPP 6G Intent Option 2 Ground Truth structure."""
        biz_id = self.resolve_business_id(app_id, sub_service) or "video"
        app_cn = self.apps.get(app_id, {}).get("cn", app_id)
        req_keys = set(self.required_kqi_for(biz_id, sub_service))
        allowed_keys = None if include_optional else req_keys
        target: dict[str, Any] = {}
        if kqi.get("resolution") is not None and (allowed_keys is None or "resolution" in allowed_keys):
            target["resolution_p"] = int(kqi["resolution"])
        if kqi.get("rtt_ms") is not None and (allowed_keys is None or "rtt_ms" in allowed_keys):
            target["max_rtt_ms"] = float(kqi["rtt_ms"])
        if kqi.get("loss_ratio") is not None and (allowed_keys is None or "loss_ratio" in allowed_keys):
            target["max_loss_ratio"] = float(kqi["loss_ratio"])
        if kqi.get("bitrate_kbps") is not None and (allowed_keys is None or "bitrate_kbps" in allowed_keys):
            target["min_bitrate_kbps"] = float(kqi["bitrate_kbps"])
        if kqi.get("stall_ratio") is not None and (allowed_keys is None or "stall_ratio" in allowed_keys):
            target["max_stall_ratio"] = float(kqi["stall_ratio"])
        if kqi.get("buffer_ms") is not None and (allowed_keys is None or "buffer_ms" in allowed_keys):
            target["max_initial_buffer_ms"] = float(kqi["buffer_ms"])
        if kqi.get("jitter_ms") is not None and (allowed_keys is None or "jitter_ms" in allowed_keys):
            target["max_jitter_ms"] = float(kqi["jitter_ms"])

        constraint: dict[str, Any] = {
            "start_time": start_time,
            "end_time": end_time,
            "duration_min": duration_min,
        }
        if target_date:
            constraint["target_date"] = target_date

        return {
            "intent_standard": "3GPP_6G_Intent_Option2",
            "intent_id_allocation": allocation_mode,
            "metadata": {
                "intent_id": intent_id,
                "issuer_owner": f"UE:{issuer_id}",
                "intent_priority": priority,
            },
            "classification": {
                "intent_type": f"experience_assurance.{biz_id}",
            },
            "semantics": {
                "intent_description": f"Assure {app_cn} ({sub_service}) QoE within {target_date or ''} {start_time}-{end_time}".strip(),
                "object": {
                    "ue_id": issuer_id,
                    "app_id": app_id,
                    "sub_service": sub_service,
                    "geographic_area": location_area or "ue_current_serving_area",
                },
            },
            "execution": {
                "constraint": constraint,
                "target": target,
            },
        }

    def export_rag_rules_document(
        self,
        capability_registry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Export frozen read-only RAG business rules for Stage B evaluation mounting."""
        mos_map = self.mos_cfg["mapping"]
        doc = {
            "schema_version": "4.0",
            "source_alignment": "game_solving_v1_and_3gpp_intent",
            "packages": self.packages,
            "mos_baselines": {
                "target_by_package": self.mos_cfg["target_by_package"],
                "baseline_by_package": self.mos_cfg["baseline_by_package"],
                "formula_mapping": mos_map,
            },
            "whitelist_businesses": {
                bid: {
                    "cn": b["cn"],
                    "is_key_business": b["is_key_business"],
                    "traffic_dir": b["traffic_dir"],
                    "required_kqi": b["required_kqi"],
                    "required_kqi_by_sub_service": b.get("required_kqi_by_sub_service") or {},
                    "optional_kqi": b["optional_kqi"],
                    "resolutions": b["resolutions"],
                    "latency_ms_bounds": b["latency_ms_bounds"],
                    "loss_ratio_bounds": b["loss_ratio_bounds"],
                }
                for bid, b in self.businesses.items()
            },
            "whitelist_apps": {
                aid: {
                    "cn": a["cn"],
                    "business_id": a["business_id"],
                    "category": a.get("category"),
                    "sub_services": a["sub_services"],
                }
                for aid, a in self.apps.items()
            },
            "ticket_quality_judgment_rules": {
                "source": "game_solving/simulation_generator/range_catalog.py (per-business good/average/poor bands)",
                "description": "Raw EXP tickets contain only objective telemetry (no pre-labeled run_status). Agents judge smooth vs stalling per business category.",
                "short_noise_rule": "duration_min < 5 -> short-duration noise, exclude from long-term preference memory",
                "common_poor_thresholds": {
                    "loss_ratio": {"good": "<=0.0015", "average": "(0.0015, 0.005]", "poor_stalling": ">0.005"},
                    "stall_ratio": {"formula": "stalling_duration_s / (duration_min * 60)", "good": "<=0.10", "average": "(0.10, 0.30]", "poor_stalling": ">0.30"},
                },
                "per_business_thresholds": {
                    "game": {"rtt_ms": {"good": "<=50", "average": "(50, 100]", "poor_stalling": ">100"}, "jitter_ms": {"good": "<=10", "average": "(10, 20]", "poor_stalling": ">20"}, "mos_group": mos_map.get("game", "P5")},
                    "video": {"rtt_ms": {"good": "<=100", "average": "(100, 200]", "poor_stalling": ">200"}, "initial_buffer_ms": {"good": "<=1000", "average": "(1000, 2000]", "poor_stalling": ">2000"}, "mos_group": mos_map.get("video", "P3")},
                    "short_video": {"rtt_ms": {"good": "<=80", "average": "(80, 180]", "poor_stalling": ">180"}, "initial_buffer_ms": {"good": "<=800", "average": "(800, 1500]", "poor_stalling": ">1500"}, "mos_group": mos_map.get("short_video", "P3")},
                    "openlive": {"rtt_ms": {"good": "<=80", "average": "(80, 150]", "poor_stalling": ">150"}, "bitrate_mbps_max": 6, "mos_group": mos_map.get("openlive", "P2")},
                    "cloudgame": {"rtt_ms": {"good": "<=80", "average": "(80, 150]", "poor_stalling": ">150"}, "bitrate_mbps_max": 20, "mos_group": mos_map.get("cloudgame", "P1")},
                    "meeting": {"rtt_ms": {"good": "<=80", "average": "(80, 150]", "poor_stalling": ">150"}, "bitrate_mbps_max": 6, "mos_group": mos_map.get("meeting", "P4")},
                    "voip": {"rtt_ms": {"good": "<=80", "average": "(80, 150]", "poor_stalling": ">150"}, "bitrate_mbps_max": 6, "mos_group": mos_map.get("voip", "P1")},
                },
                "degradation_judgment": "Any ticket hitting poor_stalling on its business thresholds (or weak-signal passive coverage drop with elevated rtt/stalling) is degraded/stalling and must not be treated as voluntary user preference.",
            },
        }
        if capability_registry:
            doc["capability_registry"] = capability_registry
        return doc
