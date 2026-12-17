"""Save run identifiers, pairing and provenance alongside the report exports."""

import json
import platform
import subprocess
from collections.abc import Iterable
from dataclasses import asdict, replace
from datetime import UTC, datetime
from importlib import import_module, metadata
from pathlib import Path
from uuid import uuid4

from contractlab.models import RunReport
from contractlab.pipeline import describe_error


def _environment() -> dict:
    dependencies = {}
    for name in ("icontract", "crosshair-tool", "coverage", "graphviz", "streamlit"):
        try:
            dependencies[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            dependencies[name] = None
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        revision = None
    return {"commit": revision, "python": platform.python_version(), "dependencies": dependencies}


def _export(report: RunReport, folder: Path, pair_id: str | None) -> dict:
    entry = {
        "pair_id": pair_id, "run_id": report.run_id, "sample_id": report.sample.sample_id,
        "variant": report.sample.variant, "strategy": report.strategy, "seed": report.seed,
        "case_count": len(report.generation.cases) if report.generation is not None else None,
        "limit": report.limit, "failed_stage": report.failed_stage, "error": report.error,
    }
    try:
        exporter = import_module("contractlab.reporting")
        output = folder / report.run_id
        output.mkdir()
        exporter.export_report(report, output)
    except Exception as error:
        # Keep a full recovery snapshot if the exporter itself failed. In-memory
        # reports stay reusable so the user can retry the export independently.
        entry["export_error"] = describe_error(error)
        if report.failed_stage is None:
            report = replace(report, failed_stage="reporting", error=entry["export_error"])
            entry.update(failed_stage=report.failed_stage, error=report.error)
        entry["snapshot"] = asdict(report)
    return entry


def save_batch(groups: Iterable[tuple[RunReport, ...]], root: Path) -> tuple[Path, list[dict]]:
    """Commit the manifest after each sample so earlier rounds survive an interruption."""
    folder = root / f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{uuid4().hex[:12]}"
    folder.mkdir(parents=True)
    manifest = folder / "manifest.json"
    pending = folder / "manifest.tmp"
    entries = []
    data = {**_environment(), "runs": entries, "finished": False}

    def save_manifest() -> None:
        pending.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        pending.replace(manifest)

    for group in groups:
        pair_id = group[0].run_id if len(group) == 2 else None
        for report in group:
            entries.append(_export(report, folder, pair_id))
        save_manifest()
    data["finished"] = True
    save_manifest()
    return manifest, entries
