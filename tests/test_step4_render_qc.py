"""Unit tests for Step 4 dual-track rendering and 5-check QC validator."""

from pathlib import Path

from src.dual_track_renderer import render_dataset_file
from src.qc_validator import validate_dataset


def test_render_and_qc_end_to_end(tmp_path: Path) -> None:
    proc = Path(__file__).resolve().parent.parent / "data" / "processed"
    out_path = tmp_path / "hybrid_dataset.json"
    dataset = render_dataset_file(
        proc / "timelines.json",
        proc / "persona_skeletons.json",
        out_path,
    )
    report = validate_dataset(dataset)
    assert report["total_samples"] == 20
    assert report["passed_samples"] == 20
    assert report["pass_rate"] == 1.0
