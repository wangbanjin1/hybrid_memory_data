"""In-memory cached index and on-demand sample loader for intent training cohorts."""

from __future__ import annotations

import gzip
import io
import json
import logging
import re
import threading
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_BATCH_RE = re.compile(r"batch_[0-9]{8}_[0-9]{6}")


@dataclass(frozen=True)
class CachedTrainingCohort:
    etag: str
    index_json: bytes
    index_gzip: bytes
    samples_by_id: dict[str, dict[str, Any]]
    sample_order: tuple[str, ...]
    batch_id: str | None


class IntentTrainingStore:
    """Caches parsed training cohorts by (path, mtime_ns, size) for instant API responses."""

    def __init__(self, repo_root: Path) -> None:
        self._root = repo_root / "data" / "intent_training"
        self._lock = threading.Lock()
        self._cache: dict[Path, tuple[int, int, CachedTrainingCohort]] = {}

    def resolve_dir(self, batch: str = "network") -> Path | None:
        if batch == "network":
            return self._root if (self._root / "network.json").is_file() else None
        if _BATCH_RE.fullmatch(batch) and (self._root / batch / "network.json").is_file():
            return self._root / batch
        return None

    def list_batches(self) -> list[dict[str, Any]]:
        """List active and archived training batches with lightweight metadata."""
        if not self._root.is_dir():
            return []
        items: list[dict[str, Any]] = []
        seen_batch_ids: set[str] = set()

        def _describe(batch_key: str, folder: Path, is_active: bool) -> dict[str, Any] | None:
            json_path = folder / "network.json"
            jsonl_path = folder / "network.jsonl"
            manifest_path = folder / "manifest.json"
            if not json_path.is_file():
                return None
            stat = json_path.stat()
            updated_at = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            meta: dict[str, Any] = {}
            if manifest_path.is_file():
                try:
                    meta = json.loads(manifest_path.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}

            cohort = self.get_cohort(batch_key)
            if cohort is None:
                return None
            index_obj = json.loads(cohort.index_json.decode("utf-8"))
            samples = index_obj.get("samples") or []
            structures = Counter(s.get("structure", "未分类") for s in samples)
            batch_id = str(index_obj.get("batch_id") or meta.get("batch_id") or batch_key)
            return {
                "batch_key": batch_key,
                "batch_id": batch_id,
                "is_active": is_active,
                "category": "分级意图路由",
                "stage": index_obj.get("stage", ""),
                "model": index_obj.get("model", ""),
                "tokenizer": index_obj.get("tokenizer", ""),
                "sample_count": len(samples),
                "unique_combinations": (index_obj.get("quality") or {}).get("unique_combinations", 0),
                "structure_counts": dict(structures),
                "eval_max_similarity": ((index_obj.get("isolation") or {}).get("max_similarity") or {}).get("评测集"),
                "json_bytes": stat.st_size,
                "jsonl_bytes": jsonl_path.stat().st_size if jsonl_path.is_file() else 0,
                "has_jsonl": jsonl_path.is_file(),
                "updated_at": updated_at,
            }

        active_item = _describe("network", self._root, True)
        if active_item:
            items.append(active_item)
            seen_batch_ids.add(active_item["batch_id"])

        for sub in sorted(self._root.iterdir(), reverse=True):
            if not sub.is_dir() or not _BATCH_RE.fullmatch(sub.name):
                continue
            if sub.name in seen_batch_ids:
                continue
            desc = _describe(sub.name, sub, False)
            if desc:
                items.append(desc)
                seen_batch_ids.add(desc["batch_id"])
        return items

    def build_zip_bytes(self, batch: str = "network") -> tuple[str, bytes] | None:
        folder = self.resolve_dir(batch)
        if folder is None:
            return None
        cohort = self.get_cohort(batch)
        label = (cohort.batch_id if cohort and cohort.batch_id else batch)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fname in ("network.jsonl", "network.json", "manifest.json"):
                fpath = folder / fname
                if fpath.is_file():
                    zf.write(fpath, arcname=f"{label}/{fname}")
        return f"{label}.zip", buf.getvalue()

    def resolve_path(self, batch: str = "network") -> Path | None:
        if batch == "network":
            path = self._root / "network.json"
        elif _BATCH_RE.fullmatch(batch) and (self._root / batch / "manifest.json").is_file():
            path = self._root / batch / "network.json"
        else:
            return None
        return path if path.is_file() else None

    def get_cohort(self, batch: str = "network") -> CachedTrainingCohort | None:
        path = self.resolve_path(batch)
        if path is None:
            return None
        stat = path.stat()
        mtime_ns, size = stat.st_mtime_ns, stat.st_size
        with self._lock:
            hit = self._cache.get(path)
            if hit and hit[0] == mtime_ns and hit[1] == size:
                return hit[2]

        cohort = self._build_cohort(path, mtime_ns, size)
        with self._lock:
            self._cache[path] = (mtime_ns, size, cohort)
        logger.info(
            "Cached intent training index: batch=%s samples=%d index=%.1fKB gzip=%.1fKB",
            batch,
            len(cohort.samples_by_id),
            len(cohort.index_json) / 1024,
            len(cohort.index_gzip) / 1024,
        )
        return cohort

    def _build_cohort(self, path: Path, mtime_ns: int, size: int) -> CachedTrainingCohort:
        raw = json.loads(path.read_text(encoding="utf-8"))
        samples: list[dict[str, Any]] = raw.get("samples") or []
        by_id: dict[str, dict[str, Any]] = {}
        order: list[str] = []
        light_samples: list[dict[str, Any]] = []

        for s in samples:
            sid = str(s.get("id", ""))
            by_id[sid] = s
            order.append(sid)
            rel_labels = list(
                dict.fromkeys(
                    [lbl for r in s.get("relations") or [] for lbl in r.get("labels") or []]
                    + [sr.get("type", "") for sr in s.get("slot_relations") or [] if sr.get("type")]
                )
            )
            search_parts = [
                str(s.get("text", "")),
                sid,
                str(s.get("pattern", "")),
                *(str(x) for x in s.get("intent_labels") or []),
                *(str(x) for x in s.get("domains") or []),
                str(s.get("negative_layer") or ""),
                *(
                    str(v)
                    for i in s.get("intents") or []
                    for v in (i.get("scene"), i.get("entity_form"), i.get("constraint_mode"))
                    if v
                ),
                *(str(sl.get("type", "")) for sl in s.get("slots") or []),
            ]
            light_samples.append(
                {
                    "id": sid,
                    "text": s.get("text", ""),
                    "structure": s.get("structure", ""),
                    "domains": s.get("domains") or [],
                    "pattern": s.get("pattern", ""),
                    "intent_count": s.get("intent_count", 0),
                    "negative_layer": s.get("negative_layer"),
                    "negative_id": s.get("negative_id"),
                    "relation_labels": rel_labels,
                    "search_text": " ".join(search_parts).lower(),
                }
            )

        index_payload = {
            k: v for k, v in raw.items() if k != "samples"
        }
        index_payload["samples"] = light_samples
        index_json = json.dumps(index_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        index_gzip = gzip.compress(index_json, compresslevel=6)
        etag = f'"{size}-{mtime_ns}"'
        return CachedTrainingCohort(
            etag=etag,
            index_json=index_json,
            index_gzip=index_gzip,
            samples_by_id=by_id,
            sample_order=tuple(order),
            batch_id=raw.get("batch_id"),
        )
