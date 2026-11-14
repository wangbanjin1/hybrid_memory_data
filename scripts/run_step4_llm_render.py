"""CLI entrypoint for Step 4 LLM dialogue polishing and QC validation."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from src.llm_dialogue_renderer import render_hybrid_llm_file
from src.logging_setup import setup_logging
from src.qc_validator import validate_dataset

logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Render dialogue turns with LLM and run QC.")
    parser.add_argument("--max-samples", type=int, default=2, help="0 means all samples.")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    proc = root / "data" / "processed"
    input_path = proc / "hybrid_dataset.json"
    skeletons_path = proc / "persona_skeletons.json"

    if args.max_samples > 0:
        # Pick the first N samples that actually contain dialogue nodes for meaningful validation
        raw_data = json.loads(input_path.read_text(encoding="utf-8"))
        dialogue_samples = [
            s for s in raw_data.get("samples", []) if any(r.get("carrier") == "dialogue" for r in s.get("records", []))
        ][: args.max_samples]
        subset_path = proc / f"hybrid_dataset_dialogue_subset_{args.max_samples}.json"
        subset_payload = {**raw_data, "sample_count": len(dialogue_samples), "samples": dialogue_samples}
        subset_path.write_text(json.dumps(subset_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        target_input = subset_path
        out_path = proc / f"hybrid_dataset_llm_sample{args.max_samples}.json"
        qc_path = proc / f"qc_report_llm_sample{args.max_samples}.json"
    else:
        target_input = input_path
        out_path = proc / "hybrid_dataset_llm.json"
        qc_path = proc / "qc_report_llm.json"

    dataset = render_hybrid_llm_file(
        input_path=target_input,
        skeletons_path=skeletons_path,
        output_path=out_path,
        max_samples=None,
    )
    qc_report = validate_dataset(dataset)
    qc_path.write_text(json.dumps(qc_report, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Token usage: %s", dataset["token_usage"])


if __name__ == "__main__":
    main()
