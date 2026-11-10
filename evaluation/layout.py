"""Locations shared by generation, execution, and reporting."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evaluation/results/codex-0.166.0-deepseek-v4-pro"


def condition_dir(platform, results_directory=None):
    results = ROOT / results_directory if results_directory else RESULTS
    return results / {"codesys": "codesys", "tia": "tia-portal", "tia-portal": "tia-portal"}[platform]


def artifact_dir(task_dir, attempt):
    name = attempt.get("artifact_directory") or "attempt-%02d" % attempt["attempt"]
    return task_dir / name
