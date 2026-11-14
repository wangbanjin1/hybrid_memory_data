"""Step 2 CLI: enrich seed_profiles.json into data/processed/persona_skeletons.json."""

from __future__ import annotations

import logging
from pathlib import Path

from src.logging_setup import setup_logging
from src.persona_enricher import enrich_seeds_file

logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging()
    root = Path(__file__).resolve().parent.parent
    input_path = root / "data" / "processed" / "seed_profiles.json"
    output_path = root / "data" / "processed" / "persona_skeletons.json"

    result = enrich_seeds_file(input_path, output_path)
    logger.info("Occupation distribution: %s", result["occupation_distribution"])
    for p in result["personas"][:3]:
        logger.info(
            "Sample %s | occ=%s | plan=%dGB | venues=%s | unobs=%s",
            p["persona_id"],
            p["static_profile"]["occupation"],
            p["static_profile"]["plan"]["data_cap_gb"],
            [(v["ticket_cell_id"], v["dialogue_venue"]) for v in p["cell_venue_isolation"][:2]],
            p["unobserved_dims"],
        )


if __name__ == "__main__":
    main()
