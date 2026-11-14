"""Step 1 CLI: normalize raw user_profiles.json into data/processed/seed_profiles.json."""

from __future__ import annotations

import logging
from pathlib import Path

from src.logging_setup import setup_logging
from src.profile_normalizer import normalize_profiles_file

logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging()
    root = Path(__file__).resolve().parent.parent
    input_path = root / "data" / "raw" / "user_profiles.json"
    output_path = root / "data" / "processed" / "seed_profiles.json"

    result = normalize_profiles_file(input_path, output_path)
    logger.info("Seed summary: %s", result["summary"])
    for sample in result["seeds"][:2]:
        logger.info(
            "Sample %s | sessions=%d | active_days=%d | unobserved=%s",
            sample["seed_id"],
            sample["observed_window"]["n_sessions"],
            sample["observed_window"]["active_days"],
            sample["audit"]["unobserved_dims"],
        )


if __name__ == "__main__":
    main()
