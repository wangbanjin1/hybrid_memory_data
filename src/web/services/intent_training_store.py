"""In-memory cached index and on-demand sample loader for intent training cohorts."""

from __future__ import annotations

import gzip
import json
import logging
import re
import threading
from dataclasses import dataclass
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
