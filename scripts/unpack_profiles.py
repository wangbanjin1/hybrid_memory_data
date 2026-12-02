"""Losslessly unpack compact.json into normalized 4-dimension user profiles."""

from __future__ import annotations

import argparse
import copy
import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.config import REPO_ROOT
from src.pipeline.logging_setup import configure_logging

logger = logging.getLogger(__name__)

COMMON_PREFIX = "dim_"
STALL_PROXY_KEYS = ("stall_ratio", "stall_total_s", "qoe_median")

DIMENSION_DESCRIPTIONS: dict[str, str] = {
    "dim_a_identity": "身份标识：用户唯一标识",
    "dim_b_app_behavior": "应用行为：应用类别构成、常用应用、会话强度",
    "dim_c_spatio_temporal": "时空行为：活跃时段、小区驻留、流量与依赖度",
    "dim_d_network_exp": "网络体验：制式、信号、时延、码率、卡顿、带宽",
}

FIELD_ORDER: dict[str, tuple[str, ...]] = {
    "dim_a_identity": ("user_id",),
    "dim_b_app_behavior": (
        "app_usage_profile",
        "frequent_apps",
        "app_session_stats",
        "weighted_duration",
    ),
    "dim_c_spatio_temporal": (
        "active_hours",
        "busy_hour",
        "dependency",
        "data_consumption",
        "pkg_size",
        "mobility",
        "recurrent_cells",
        "up_down_ratio",
        "volume_total",
        "workday_vs_weekend",
    ),
    "dim_d_network_exp": (
        "rat_preference",
        "signal_edge",
        "loss_profile",
        "latency_profile",
        "bitrate_median",
        "resolution_mode",
        "service_delay",
        "stall_proxy",
        "bandwidth_env",
        "bandwidth_ul_dl_ratio",
        "bandwidth_peak_avg_diff",
        "delay_ul_dl_diff",
        "delay_ul_dl_ratio",
    ),
}


def decode_value_inner(value: Any, keys: list[str]) -> Any:
    """Recursively decode compact [key_idx, val] lists back into dicts."""
    if isinstance(value, list):
        return {keys[k]: decode_value_inner(x, keys) for k, x in value}
    return value


def decode_value(value: list[list[Any]], keys: list[str]) -> dict[str, Any]:
    """Decode a top-level compact object representation."""
    return {keys[k]: decode_value_inner(x, keys) for k, x in value}


def unpack_compact_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Restore flat dot-keyed records from a dictionary-encoded compact payload."""
    dims = [COMMON_PREFIX + d for d in payload["dims"]]
    keys = payload["k"]
    values: list[Any] = []
    seen: dict[str, Any] = {}

    for idx, entry in enumerate(payload["v"]):
        if isinstance(entry, list):
            raw, tag = entry
            if tag not in seen:
                decoded = decode_value(raw, keys)
                expected = json.loads(tag)
                if decoded != expected:
                    raise ValueError(f"Lossless check failed at v[{idx}]")
                seen[tag] = decoded
            values.append(seen[tag])
        else:
            values.append(json.loads(entry))

    records: list[dict[str, Any]] = []
    for user_no, pairs in zip(payload["ui"], payload["c"], strict=True):
        rec: dict[str, Any] = {payload["uf"]: payload["u"][user_no]}
        for pair in pairs:
            field_no, value_no = pair.split(",")
            dim_idx, _, field = payload["f"][int(field_no)].partition(":")
            rec[f"{dims[int(dim_idx)]}.{field}"] = copy.deepcopy(values[int(value_no)])
        records.append(rec)
    return records


def _normalize_field_value(field: str, value: Any) -> Any:
    """Normalize wrapped pending metrics and fill missing stall_proxy keys."""
    if isinstance(value, dict) and "_source" in value and isinstance(value.get("value"), dict):
        flattened = dict(value["value"])
        flattened["_source"] = value["_source"]
        return flattened
    if field == "stall_proxy" and isinstance(value, dict):
        return {k: value.get(k) for k in STALL_PROXY_KEYS}
    return value


def normalize_flat_record(flat_rec: dict[str, Any]) -> dict[str, Any]:
    """Convert one flat dot-keyed profile into the 4-dimension nested schema."""
    grouped: dict[str, dict[str, Any]] = {dim: {} for dim in DIMENSION_DESCRIPTIONS}
    for full_key, val in flat_rec.items():
        dim, field = full_key.rsplit(".", 1)
        if dim not in grouped:
            grouped[dim] = {}
        grouped[dim][field] = _normalize_field_value(field, val)

    user_obj: dict[str, Any] = {"user_id": flat_rec["dim_a_identity.user_id"]}
    for dim, ordered_fields in FIELD_ORDER.items():
        raw_dim = grouped.get(dim, {})
        ordered_dim = {f: raw_dim[f] for f in ordered_fields if f in raw_dim}
        for extra_field, extra_val in raw_dim.items():
            if extra_field not in ordered_dim:
                ordered_dim[extra_field] = extra_val
        user_obj[dim] = ordered_dim

    sessions = user_obj["dim_b_app_behavior"].get("app_session_stats", {}).get("sessions")
    user_obj["meta"] = {"n_sessions": sessions}
    return user_obj


def build_user_profiles_document(flat_records: list[dict[str, Any]]) -> dict[str, Any]:
    """Wrap normalized user profiles with top-level schema metadata."""
    users = [normalize_flat_record(rec) for rec in flat_records]
    return {
        "schema_version": "1.0",
        "description": "从实际网元单据提取的用户画像集合（4 维 28 字段），由 compact.json 无损还原并按维度嵌套组织。",
        "user_count": len(users),
        "dimensions": DIMENSION_DESCRIPTIONS,
        "normalization": [
            "由 data/raw/compact.json 按字典编码规则无损还原全部用户记录，并校验解码结果与内嵌原文一致。",
            "扁平点号键（如 dim_c_spatio_temporal.mobility）拆为维度嵌套结构，字段顺序按语义重排。",
            "原 {value:{...}, _source} 包装的 4 个派生指标已拍平为 {...字段, _source}，其余指标保持平铺结构。",
            "stall_proxy 的 stall_ratio / stall_total_s / qoe_median 三键对全部用户补齐，缺失置 null。",
            "顶层 user_id 是 dim_a_identity.user_id 的便捷副本，二者一致。",
            "compact.json 中已省略 dim_a_identity.device_fingerprint 与 _meta；meta.n_sessions 由 app_session_stats.sessions 补齐。",
        ],
        "users": users,
    }


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Unpack compact.json into user_profiles.json.")
    parser.add_argument(
        "--input",
        type=Path,
        default=REPO_ROOT / "data" / "raw" / "compact.json",
        help="Path to dictionary-encoded compact.json.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "data" / "raw" / "user_profiles.json",
        help="Path to write normalized 4-dimension nested user profiles JSON.",
    )
    parser.add_argument(
        "--flat-output",
        type=Path,
        default=None,
        help="Optional path to also write raw flat dot-keyed restored JSON.",
    )
    return parser.parse_args()


def main() -> None:
    """Run lossless unpacking and normalization."""
    configure_logging()
    args = parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    flat_records = unpack_compact_payload(payload)
    logger.info("Unpacked %d flat records from %s", len(flat_records), args.input)

    if args.flat_output is not None:
        args.flat_output.parent.mkdir(parents=True, exist_ok=True)
        args.flat_output.write_text(
            json.dumps(flat_records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("Wrote flat restored JSON to %s", args.flat_output)

    doc = build_user_profiles_document(flat_records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info(
        "Wrote normalized %d-user profiles to %s (%d bytes)",
        doc["user_count"],
        args.output,
        args.output.stat().st_size,
    )


if __name__ == "__main__":
    main()
