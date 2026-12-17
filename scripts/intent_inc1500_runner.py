"""Incremental 1,500-sample heterogeneous intent-expression distillation runner (resumable + pilot mode)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.prompts.intent_inc_prompts import OPEN_EXTRACT_SYSTEM, build_closed_match_prompt
from src.pipeline.config import load_config
from src.pipeline.expression_spec_sync import load_effective_expression_spec
from src.pipeline.llm_client import DashScopeClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("intent_inc1500")

EXT_ROOT = Path(r"D:\coding\external_benchmarks\intent_corpora")
TAU2_PATH = Path(r"D:\coding\sharing\papers\repos\tau2-bench\data\tau2\domains\telecom\tasks.json")
PRIOR_SELECTED = REPO_ROOT / "docs" / "意图表达实验" / "20261215_194205" / "selected.json"
OUT_ROOT = REPO_ROOT / "docs" / "意图表达实验" / "20261217_inc1500"

TELECOM_HANDLES = (
    "@sprintcare", "@atthelp", "@tmobilehelp", "@vzwsupport", "@verizonsupport",
    "@comcastcares", "@o2", "@vodafoneuk", "@bell_support", "@rogershelps",
)

QUOTA_PLAN: dict[str, int] = {
    "twcs_telecom": 350,
    "clarify_mt": 300,
    "fused_tact": 300,
    "c3_rut": 200,
    "ir_mobilecs": 250,
    "clinc150": 100,
}


def _norm_key(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", "", text.lower()).encode("utf-8")).hexdigest()


def _det_order(items: list[dict[str, Any]], salt: str) -> list[dict[str, Any]]:
    return sorted(items, key=lambda x: hashlib.sha256(f"{salt}:{x['id']}".encode("utf-8")).digest())


def _load_prior_hashes() -> set[str]:
    seen: set[str] = set()
    if PRIOR_SELECTED.exists():
        for r in json.loads(PRIOR_SELECTED.read_text(encoding="utf-8")):
            seen.add(_norm_key("｜".join(r.get("turns") or [])))
    return seen


def _load_clinc150(seen: set[str], limit: int) -> list[dict[str, Any]]:
    clinc_path = EXT_ROOT.parent / "B3_CLINC150" / "data_full.json"
    clinc_pool: list[dict[str, Any]] = []
    if clinc_path.exists():
        raw = json.loads(clinc_path.read_text(encoding="utf-8"))
        for split in ("test", "oos_test"):
            for idx, pair in enumerate(raw.get(split) or [], 1):
                txt = str(pair[0]).strip() if isinstance(pair, list) and pair else ""
                if len(txt) < 12:
                    continue
                nk = _norm_key(txt)
                if nk in seen:
                    continue
                seen.add(nk)
                clinc_pool.append({"id": f"clinc-{split}-{idx:04d}", "source": "clinc150", "turns": [txt]})
    return _det_order(clinc_pool, "clinc")[:limit]


def _load_twcs(seen: set[str], limit: int) -> list[dict[str, Any]]:
    path = EXT_ROOT / "TWCS" / "tw.csv"
    pool: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="ignore") as fh:
        for row in csv.DictReader(fh):
            if row.get("inbound") != "True" or row.get("in_response_to_tweet_id"):
                continue
            txt = str(row.get("text") or "").strip()
            low = txt.lower()
            if not any(h in low for h in TELECOM_HANDLES):
                continue
            clean = re.sub(r"^(?:@\w+\s+)+", "", txt).strip()
            clean = re.sub(r"https?://\S+", "", clean).strip()
            if len(clean) < 20:
                continue
            nk = _norm_key(clean)
            if nk in seen:
                continue
            seen.add(nk)
            pool.append({"id": f"twcs-{row.get('tweet_id')}", "source": "twcs_telecom", "turns": [clean]})
            if len(pool) >= limit * 4:
                break
    return _det_order(pool, "twcs")[:limit]


def _load_clarifymt(seen: set[str], limit: int) -> list[dict[str, Any]]:
    path = EXT_ROOT / "ClarifyMT-Bench" / "ClarifyMT-Bench" / "data" / "data.jsonl"
    pool: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh, 1):
            obj = json.loads(line)
            turns = [m["content"].strip() for m in (obj.get("conversation") or []) if m.get("role") == "user" and m.get("content")][:3]
            if not turns:
                continue
            nk = _norm_key("｜".join(turns))
            if nk in seen:
                continue
            seen.add(nk)
            pool.append({"id": f"cmt-{idx:04d}", "source": "clarify_mt", "turns": turns})
    return _det_order(pool, "cmt")[:limit]


def _load_fused_tact(seen: set[str], limit: int) -> list[dict[str, Any]]:
    half = limit // 2
    fc_raw = json.loads((EXT_ROOT / "FusedChat" / "data" / "fusedchat_lexicalized.json").read_text(encoding="utf-8"))
    fc_pool: list[dict[str, Any]] = []
    for k, v in fc_raw.items():
        log = v.get("log") or []
        turns = [log[i]["text"].strip() for i in range(0, min(len(log), 6), 2) if log[i].get("text")]
        if len(turns) < 2:
            continue
        nk = _norm_key("｜".join(turns))
        if nk in seen:
            continue
        seen.add(nk)
        fc_pool.append({"id": f"fc-{k}", "source": "fused_tact", "turns": turns})

    tact_pool: list[dict[str, Any]] = []
    with (EXT_ROOT / "TACT" / "hf" / "TACT_multiwoz" / "test.jsonl").open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh, 1):
            obj = json.loads(line)
            turns = [t["text"].strip() for t in (obj.get("generated_dialogue") or []) if t.get("speaker") == "USER" and t.get("text")][:3]
            if not turns:
                continue
            nk = _norm_key("｜".join(turns))
            if nk in seen:
                continue
            seen.add(nk)
            tact_pool.append({"id": f"tact-{idx:04d}", "source": "fused_tact", "turns": turns})
    return _det_order(fc_pool, "fc")[:half] + _det_order(tact_pool, "tact")[: (limit - half)]


def _load_c3_rut(seen: set[str], limit: int) -> list[dict[str, Any]]:
    c3_pool: list[dict[str, Any]] = []
    with (EXT_ROOT / "C3-Benchmark" / "c3_bench" / "bench_test" / "data" / "C3-Bench.jsonl").open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh, 1):
            obj = json.loads(line)
            msgs = obj.get("messages") or []
            turns = []
            for m in msgs:
                if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str) and m["content"].strip():
                    turns.append(m["content"].strip())
                elif isinstance(m, list):
                    for sub in m:
                        if isinstance(sub, dict) and sub.get("role") == "user" and isinstance(sub.get("content"), str) and sub["content"].strip():
                            turns.append(sub["content"].strip())
            turns = turns[:3]
            if not turns:
                continue
            nk = _norm_key("｜".join(turns))
            if nk in seen:
                continue
            seen.add(nk)
            c3_pool.append({"id": f"c3-{idx:04d}", "source": "c3_rut", "turns": turns})

    rut_pool: list[dict[str, Any]] = []
    with (EXT_ROOT / "RUT-Bench" / "partial_valid.jsonl").open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh, 1):
            obj = json.loads(line)
            if obj.get("variant") == "stable":
                continue
            turns = [t["user_message"].strip() for t in (obj.get("user_turns") or []) if t.get("user_message")][:3]
            if not turns:
                continue
            nk = _norm_key("｜".join(turns))
            if nk in seen:
                continue
            seen.add(nk)
            rut_pool.append({"id": f"rut-{idx:04d}", "source": "c3_rut", "turns": turns})

    rut_take = min(len(rut_pool), 60)
    return _det_order(c3_pool, "c3")[: (limit - rut_take)] + _det_order(rut_pool, "rut")[:rut_take]


def _load_ir_mobilecs(seen: set[str], limit: int) -> list[dict[str, Any]]:
    half = limit // 2
    ir_pool: list[dict[str, Any]] = []
    for fname in ("test_target_slot_value.jsonl", "train_target_slot_value.jsonl"):
        p = EXT_ROOT / "indirect-requests" / "hf" / fname
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as fh:
            for idx, line in enumerate(fh, 1):
                obj = json.loads(line)
                txt = str(obj.get("utterance") or "").strip()
                if len(txt) < 12:
                    continue
                nk = _norm_key(txt)
                if nk in seen:
                    continue
                seen.add(nk)
                ir_pool.append({"id": f"ir-{fname[:4]}-{idx:04d}", "source": "ir_mobilecs", "turns": [txt]})

    mcs_pool: list[dict[str, Any]] = []
    test_path = EXT_ROOT / "S2KG" / "response_gen" / "data" / "test.json"
    with test_path.open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh, 1):
            dlg = str(json.loads(line).get("dialogue") or "")
            if "用户:" not in dlg:
                continue
            seg = dlg.split("用户:")[-1].strip()
            seg = re.sub(r"\s+", "", seg)
            if len(seg) < 12:
                continue
            nk = _norm_key(seg)
            if nk in seen:
                continue
            seen.add(nk)
            mcs_pool.append({"id": f"mcs-test-{idx:04d}", "source": "ir_mobilecs", "turns": [seg]})
    return _det_order(ir_pool, "ir")[:half] + _det_order(mcs_pool, "mcs")[: (limit - half)]


def build_cohort(out_dir: Path) -> list[dict[str, Any]]:
    cohort_file = out_dir / "cohort_1500.json"
    if cohort_file.exists():
        return json.loads(cohort_file.read_text(encoding="utf-8"))
    seen = _load_prior_hashes()
    rows = (
        _load_twcs(seen, QUOTA_PLAN["twcs_telecom"])
        + _load_clarifymt(seen, QUOTA_PLAN["clarify_mt"])
        + _load_fused_tact(seen, QUOTA_PLAN["fused_tact"])
        + _load_c3_rut(seen, QUOTA_PLAN["c3_rut"])
        + _load_ir_mobilecs(seen, QUOTA_PLAN["ir_mobilecs"])
        + _load_clinc150(seen, QUOTA_PLAN["clinc150"])
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    cohort_file.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Built deduplicated cohort: %d samples (%s)", len(rows), dict(Counter(r["source"] for r in rows)))
    return rows


def _call_llm_json(
    client: DashScopeClient,
    model: str,
    system_prompt: str,
    payload_obj: dict[str, Any],
    cache_path: Path,
) -> dict[str, Any]:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload_obj, ensure_ascii=False)},
        ],
        "temperature": 0,
        "max_tokens": 4500,
        "response_format": {"type": "json_object"},
        "enable_thinking": False,
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
    if cache_path.exists():
        saved = json.loads(cache_path.read_text(encoding="utf-8"))
        if saved.get("digest") == digest:
            return saved

    for attempt in range(4):
        try:
            res = httpx.post(
                f"{client.base_url}/chat/completions",
                headers=client._headers(),
                json=body,
                timeout=120,
            )
            res.raise_for_status()
            resp_json = res.json()
            raw = resp_json["choices"][0]["message"]["content"]
            parsed = client._parse_json_content(raw)
            if not isinstance(parsed, dict):
                raise ValueError("LLM did not return JSON object")
            record = {
                "digest": digest,
                "model": resp_json.get("model"),
                "usage": resp_json.get("usage") or {},
                "data": parsed,
            }
            cache_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            return record
        except Exception as exc:
            logger.warning("LLM call %s attempt %d failed: %s", cache_path.name, attempt + 1, exc)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Failed after retries: {cache_path.name}")


def run_batch(rows: list[dict[str, Any]], tag: str, chunk_size: int = 15, workers: int = 4) -> dict[str, Any]:
    cfg = load_config()
    spec = load_effective_expression_spec(cfg)
    closed_prompt, by_id, parent_names = build_closed_match_prompt(spec)
    llm_cfg = cfg["llm"]
    open_model = llm_cfg["generator_model"]
    closed_model = llm_cfg["judge_model"]

    run_dir = OUT_ROOT / tag
    batch_dir = run_dir / "chunks"
    batch_dir.mkdir(parents=True, exist_ok=True)
    client = DashScopeClient(llm_cfg, batch_dir)

    chunks = [(j, rows[j : j + chunk_size]) for j in range(0, len(rows), chunk_size)]

    done_cnt = 0
    total_chunks = len(chunks)

    def _process_chunk(pair: tuple[int, list[dict[str, Any]]]) -> dict[str, Any]:
        nonlocal done_cnt
        idx, part = pair
        open_inp = {str(i): "｜".join(r["turns"]) for i, r in enumerate(part, 1)}
        open_rec = _call_llm_json(client, open_model, OPEN_EXTRACT_SYSTEM, open_inp, batch_dir / f"open_{idx:04d}.json")

        flat_feats: list[tuple[str, str, str, str]] = []
        for i, r in enumerate(part, 1):
            arr = open_rec["data"].get(str(i)) or []
            if not isinstance(arr, list):
                continue
            for item in arr:
                if isinstance(item, list) and len(item) >= 2:
                    flat_feats.append((r["id"], r["source"], str(item[0]).strip(), str(item[1]).strip()))

        closed_inp = {str(k): [f[2], f[3]] for k, f in enumerate(flat_feats, 1)}
        closed_rec = _call_llm_json(
            client, closed_model, closed_prompt, closed_inp, batch_dir / f"closed_{idx:04d}.json"
        ) if closed_inp else {"data": {}, "usage": {}}

        matched_rows = []
        for k, (rid, src, fname, ev) in enumerate(flat_feats, 1):
            verdict = str(closed_rec["data"].get(str(k), "待核")).strip()
            if verdict in by_id:
                kind = "fine_match"
            elif verdict in parent_names:
                kind = "parent_only"
            elif verdict == "无匹配":
                kind = "unmatched"
            elif verdict == "无效":
                kind = "invalid"
            else:
                kind = "pending"
            matched_rows.append({
                "id": rid,
                "source": src,
                "feature": fname,
                "evidence": ev,
                "verdict": verdict,
                "kind": kind,
            })
        done_cnt += 1
        if done_cnt % 10 == 0 or done_cnt == total_chunks:
            logger.info("Progress [%s]: %d/%d chunks completed", tag, done_cnt, total_chunks)
        return {
            "rows": matched_rows,
            "open_tokens": int((open_rec.get("usage") or {}).get("total_tokens", 0)),
            "closed_tokens": int((closed_rec.get("usage") or {}).get("total_tokens", 0)),
        }

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_process_chunk, chunks))

    all_feats = [x for res in results for x in res["rows"]]
    tok_open = sum(r["open_tokens"] for r in results)
    tok_closed = sum(r["closed_tokens"] for r in results)

    # Aggregate metrics by source
    by_src: dict[str, Counter[str]] = {}
    fine_counter: Counter[str] = Counter()
    unmatched_counter: Counter[str] = Counter()
    for f in all_feats:
        by_src.setdefault(f["source"], Counter())[f["kind"]] += 1
        if f["kind"] == "fine_match":
            fine_counter[f["verdict"]] += 1
        elif f["kind"] == "unmatched":
            unmatched_counter[f["feature"]] += 1

    valid_feats = [f for f in all_feats if f["kind"] not in ("invalid", "pending")]
    fine_cnt = sum(1 for f in valid_feats if f["kind"] == "fine_match")
    parent_cnt = sum(1 for f in valid_feats if f["kind"] == "parent_only")
    unmatched_cnt = sum(1 for f in valid_feats if f["kind"] == "unmatched")
    denom = max(1, len(valid_feats))

    summary = {
        "tag": tag,
        "requests": len(rows),
        "total_extracted": len(all_feats),
        "judgeable_features": len(valid_feats),
        "fine_match": fine_cnt,
        "parent_only": parent_cnt,
        "unmatched": unmatched_cnt,
        "fine_match_rate": round(fine_cnt / denom, 4),
        "parent_match_rate": round((fine_cnt + parent_cnt) / denom, 4),
        "tokens": {"open": tok_open, "closed": tok_closed, "total": tok_open + tok_closed},
        "by_source": {s: dict(c) for s, c in by_src.items()},
        "top_fine_factors": [
            {"id": fid, "label": by_id[fid]["label"], "count": cnt}
            for fid, cnt in fine_counter.most_common(15)
        ],
        "top_unmatched": [{"feature": ft, "count": cnt} for ft, cnt in unmatched_counter.most_common(15)],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "features.json").write_text(json.dumps(all_feats, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "Done [%s]: req=%d, judgeable=%d, fine=%.2f%%, parent=%.2f%%, tokens=%d",
        tag,
        len(rows),
        len(valid_feats),
        summary["fine_match_rate"] * 100,
        summary["parent_match_rate"] * 100,
        summary["tokens"]["total"],
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", type=int, default=0, help="Run N samples per source group (e.g. 5 -> 30 total)")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    cohort = build_cohort(OUT_ROOT)
    if args.pilot > 0:
        pilot_rows: list[dict[str, Any]] = []
        for src in QUOTA_PLAN:
            pilot_rows.extend([r for r in cohort if r["source"] == src][: args.pilot])
        run_batch(pilot_rows, f"pilot_{len(pilot_rows)}", chunk_size=10, workers=args.workers)
    else:
        run_batch(cohort, "full_1500", chunk_size=15, workers=args.workers)


if __name__ == "__main__":
    main()
