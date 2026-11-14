"""Step 4 CLI: render dual-track dataset and run 5-check automated QC."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from src.dual_track_renderer import render_dataset_file
from src.logging_setup import setup_logging
from src.qc_validator import validate_dataset

logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging()
    root = Path(__file__).resolve().parent.parent
    timelines_path = root / "data" / "processed" / "timelines.json"
    skeletons_path = root / "data" / "processed" / "persona_skeletons.json"
    output_path = root / "data" / "processed" / "hybrid_dataset.json"
    qc_path = root / "data" / "processed" / "qc_report.json"

    dataset = render_dataset_file(timelines_path, skeletons_path, output_path)
    qc_report = validate_dataset(dataset)
    qc_path.write_text(json.dumps(qc_report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Log 1 ticket sample & 1 dialogue sample for visual inspection
    for sample in dataset["samples"][:2]:
        rec = sample["records"][0]
        logger.info("Sample %s first record (%s): %s", sample["persona_id"], rec["carrier"], rec.get("ticket_record") or rec.get("dialogue_turns"))


if __name__ == "__main__":
    main()
