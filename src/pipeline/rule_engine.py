"""Game-solving-aligned business rule engine: 6+2 businesses, KQI bounds, P1-P5 MOS model."""

from __future__ import annotations

import copy
import math
from typing import Any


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
    """Deterministic validator & MOS evaluator mirroring D:/game_solving business rules."""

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
            rtt = float(kqi.get("rtt_ms", 60.0))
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

    def validate_kqi(self, business_id: str, kqi: dict[str, Any]) -> list[str]:
        """Check business whitelist, required KQI keys, and range_catalog bounds."""
        errors: list[str] = []
        biz = self.businesses.get(business_id)
        if not biz:
            return [f"UNKNOWN_BUSINESS:{business_id}"]

        for req in biz.get("required_kqi") or []:
            if kqi.get(req) is None:
                errors.append(f"MISSING_REQUIRED_KQI:{business_id}.{req}")

        valid_res = biz.get("resolutions") or []
        res = kqi.get("resolution")
        if valid_res:
            if res is not None and res not in valid_res:
                errors.append(f"INVALID_RESOLUTION:{business_id}={res} not in {valid_res}")
        elif res is not None:
            errors.append(f"UNEXPECTED_RESOLUTION:{business_id} must have resolution=null")

        rtt = kqi.get("rtt_ms")
        if rtt is not None:
            lo, _, _, hi = biz["latency_ms_bounds"]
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

    def check_package_compliance(
        self,
        package_tier: str,
        business_id: str,
        requested_kqi: dict[str, Any],
    ) -> dict[str, Any]:
        """Verify whether requested KQI complies with package resolution/MOS allowance; suggest alternative."""
        pkg = self.packages[package_tier]
        biz = self.businesses[business_id]
        kqi_errors = self.validate_kqi(business_id, requested_kqi)
        req_mos = self.evaluate_mos(requested_kqi, business_id) if not kqi_errors else None
        max_res = (pkg.get("max_resolution_by_business") or {}).get(business_id)
        max_mos = float(pkg["max_mos_allowance"])

        reasons: list[str] = list(kqi_errors)
        if max_res is not None and requested_kqi.get("resolution") is not None:
            if int(requested_kqi["resolution"]) > int(max_res):
                reasons.append(f"EXCEEDS_PACKAGE_MAX_RESOLUTION:{requested_kqi['resolution']}>{max_res}")
        if req_mos is not None and req_mos > max_mos + 1e-6:
            reasons.append(f"EXCEEDS_PACKAGE_MAX_MOS:{req_mos}>{max_mos}")

        alt_kqi = self.suggest_in_tier_kqi(package_tier, business_id, requested_kqi) if reasons else copy.deepcopy(requested_kqi)
        return {
            "compliant": len(reasons) == 0,
            "reasons": reasons,
            "requested_mos": req_mos,
            "package_mos_baseline": self.mos_cfg["baseline_by_package"][package_tier],
            "package_max_mos_allowance": max_mos,
            "suggested_kqi": alt_kqi,
            "suggested_mos": self.evaluate_mos(alt_kqi, business_id),
        }

    def suggest_in_tier_kqi(
        self,
        package_tier: str,
        business_id: str,
        requested_kqi: dict[str, Any],
    ) -> dict[str, Any]:
        """Deterministically compute highest legal in-tier KQI alternative."""
        pkg = self.packages[package_tier]
        biz = self.businesses[business_id]
        cand = copy.deepcopy(requested_kqi)
        valid_res = sorted(biz.get("resolutions") or [])
        max_res = (pkg.get("max_resolution_by_business") or {}).get(business_id)
        if valid_res:
            allowed = [r for r in valid_res if max_res is None or r <= max_res]
            target_res = allowed[-1] if allowed else valid_res[0]
            cand["resolution"] = target_res
            cand["bitrate_kbps"] = self._infer_bitrate(business_id, target_res)
        else:
            cand["resolution"] = None

        lo_rtt, good_rtt, mid_rtt, hi_rtt = biz["latency_ms_bounds"]
        if cand.get("rtt_ms") is not None:
            cand["rtt_ms"] = max(lo_rtt, min(float(cand["rtt_ms"]), hi_rtt))
        if cand.get("loss_ratio") is not None:
            cand["loss_ratio"] = min(float(cand["loss_ratio"]), biz["loss_ratio_bounds"][-1])

        max_mos = float(pkg["max_mos_allowance"])
        mos = self.evaluate_mos(cand, business_id)
        if mos is not None and mos > max_mos:
            cand["rtt_ms"] = max(float(cand.get("rtt_ms", good_rtt)), float(mid_rtt))
            cand["loss_ratio"] = max(float(cand.get("loss_ratio", 0.001)), 0.004)
            if valid_res and len(valid_res) > 1:
                idx = valid_res.index(cand["resolution"])
                while idx > 0 and (self.evaluate_mos(cand, business_id) or 0.0) > max_mos:
                    idx -= 1
                    cand["resolution"] = valid_res[idx]
                    cand["bitrate_kbps"] = self._infer_bitrate(business_id, cand["resolution"])
            # Step rtt_ms and stall_ratio gently within legal bounds if MOS still exceeds package allowance.
            for rtt_step, stall_step in ((mid_rtt * 1.4, 0.08), (hi_rtt * 0.85, 0.15), (hi_rtt * 0.95, 0.25)):
                if (self.evaluate_mos(cand, business_id) or 0.0) <= max_mos:
                    break
                cand["rtt_ms"] = round(min(float(hi_rtt), float(rtt_step)), 1)
                cand["stall_ratio"] = round(max(float(cand.get("stall_ratio", 0.0)), stall_step), 3)
        return cand

    def export_rag_rules_document(self) -> dict[str, Any]:
        """Export frozen read-only RAG business rules for Stage B evaluation mounting."""
        return {
            "schema_version": "3.0",
            "source_alignment": "game_solving_v1",
            "packages": self.packages,
            "mos_baselines": {
                "target_by_package": self.mos_cfg["target_by_package"],
                "baseline_by_package": self.mos_cfg["baseline_by_package"],
                "formula_mapping": self.mos_cfg["mapping"],
            },
            "whitelist_businesses": {
                bid: {
                    "cn": b["cn"],
                    "is_key_business": b["is_key_business"],
                    "traffic_dir": b["traffic_dir"],
                    "required_kqi": b["required_kqi"],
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
                    "sub_services": a["sub_services"],
                }
                for aid, a in self.apps.items()
            },
        }
