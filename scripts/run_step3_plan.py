"""Step 3 CLI: plan longitudinal timelines from data/processed/persona_skeletons.json."""

from __future__ import annotations

import logging
from pathlib import Path

from src.logging_setup import setup_logging
from src.timeline_planner import plan_timelines_file

logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging()
    root = Path(__file__).resolve().parent.parent
    input_path = root / "data" / "processed" / "persona_skeletons.json"
    output_path = root / "data" / "processed" / "timelines.json"

    result = plan_timelines_file(input_path, output_path)
    for tl in result["timelines"][:2]:
        roles = [n["role"] for n in tl["timeline"]]
        carriers = [n["carrier"] for n in tl["timeline"]]
        logger.info(
            "Sample %s | span=%s (%dd) | nodes=%d | tickets=%d/%d | roles=%s",
            tl["persona_id"],
            tl["factor_plan"]["L1-1_time_span"],
            tl["total_days"],
            tl["node_count"],
            carriers.count("ticket"),
            len(carriers),
            roles[:6],
        )


if __name__ == "__main__":
    main()
