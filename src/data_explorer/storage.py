"""Atomic run bundles on local disk; keep the chosen storage directory outside Git."""

import io
import json
import logging
import os
import platform
import re
import shutil
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from data_explorer import __version__
from data_explorer.contracts import AnalysisPlan, DatasetProfile, PreparedAnalysis, RunRecord
from data_explorer.data import Dataset, digest
from data_explorer.engine import Execution, result_bytes
from data_explorer.errors import StorageError
from data_explorer.provenance import render_recipe

BUNDLE_FILES = ("source.csv", "profile.json", "plan.json", "result.csv", "manifest.json")
logger = logging.getLogger(__name__)


def publish_directory(source: Path, destination: Path) -> None:
    # Windows scanners can briefly hold a freshly written directory open.
    # Retrying the atomic rename preserves the all-or-nothing publication contract.
    delays = (0.05, 0.1, 0.2, 0.4)
    for attempt in range(len(delays) + 1):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if attempt == len(delays):
                raise
            time.sleep(delays[attempt])


class FileRunStore:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _run_path(self, run_id: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise StorageError("Invalid run identifier.")
        return self.root / run_id

    def save(
        self,
        dataset: Dataset,
        prepared: PreparedAnalysis,
        execution: Execution,
        elapsed_ms: float,
        replay_of: str | None = None,
    ) -> RunRecord:
        run_id = uuid.uuid4().hex
        files = {
            "source.csv": dataset.raw,
            "profile.json": dataset.profile.model_dump_json(indent=2).encode(),
            "plan.json": prepared.plan.model_dump_json(indent=2).encode(),
            "result.csv": result_bytes(execution.table),
        }
        record = RunRecord(
            run_id=run_id,
            created_at=datetime.now(UTC).isoformat(),
            request=prepared.request,
            summary=prepared.summary,
            source_filename=dataset.profile.filename,
            source_sha256=digest(files["source.csv"]),
            profile_sha256=digest(files["profile.json"]),
            plan_sha256=digest(files["plan.json"]),
            result_sha256=digest(files["result.csv"]),
            planner=prepared.planner,
            rows_before=execution.rows_before,
            rows_after_filter=execution.rows_after_filter,
            warnings=execution.warnings,
            elapsed_ms=elapsed_ms,
            app_version=__version__,
            python_version=platform.python_version(),
            pandas_version=pd.__version__,
            replay_of=replay_of,
        )
        files["manifest.json"] = record.model_dump_json(indent=2).encode()
        temporary = self.root / f".pending-{run_id}"
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            temporary.mkdir()
            for name, contents in files.items():
                (temporary / name).write_bytes(contents)
            publish_directory(temporary, self._run_path(run_id))
        except OSError as exc:
            logger.exception("Could not save run %s under %s", run_id, self.root)
            if getattr(exc, "winerror", None) == 206:
                raise StorageError(
                    "The storage path is too long. Set DATA_EXPLORER_DATA_DIR "
                    "to a shorter folder and retry."
                ) from exc
            raise StorageError(
                "The run could not be saved. Check local storage permissions."
            ) from exc
        finally:
            # This is solely the new, application-generated staging directory.
            if temporary.exists() and temporary.parent == self.root:
                try:
                    shutil.rmtree(temporary)
                except OSError:
                    logger.warning("Could not remove incomplete staging directory %s", temporary)
        return record

    def load(self, run_id: str) -> tuple[RunRecord, dict[str, bytes]]:
        directory = self._run_path(run_id)
        try:
            files = {name: (directory / name).read_bytes() for name in BUNDLE_FILES}
            record = RunRecord.model_validate_json(files["manifest.json"])
            if record.run_id != run_id:
                raise StorageError("The saved run identifier does not match its directory.")
            checks = {
                "source.csv": record.source_sha256,
                "profile.json": record.profile_sha256,
                "plan.json": record.plan_sha256,
                "result.csv": record.result_sha256,
            }
            for name, expected in checks.items():
                if digest(files[name]) != expected:
                    raise StorageError(f"Saved {name} has changed. This run cannot be trusted.")
            AnalysisPlan.model_validate_json(files["plan.json"])
            DatasetProfile.model_validate_json(files["profile.json"])
            return record, files
        except (OSError, ValidationError, ValueError) as exc:
            raise StorageError("The saved run is missing or its format is invalid.") from exc

    def list_runs(self) -> list[RunRecord]:
        if not self.root.exists():
            return []
        records = []
        for file in self.root.glob("*/manifest.json"):
            if file.parent.name.startswith("."):
                continue
            try:
                record = RunRecord.model_validate_json(file.read_bytes())
                if record.run_id == file.parent.name:
                    records.append(record)
            except (OSError, ValidationError):
                continue  # Skip unreadable manifests; load() verifies bundle contents before use.
        return sorted(records, key=lambda r: r.created_at, reverse=True)[:100]

    def recipe(self, run_id: str) -> str:
        record, files = self.load(run_id)
        plan = AnalysisPlan.model_validate_json(files["plan.json"])
        profile = DatasetProfile.model_validate_json(files["profile.json"])
        return render_recipe(record, plan, profile)

    def export(self, run_id: str) -> bytes:
        _, files = self.load(run_id)
        files["recipe.txt"] = self.recipe(run_id).encode("utf-8")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, contents in files.items():
                archive.writestr(name, contents)
        return output.getvalue()

    def result(self, run_id: str) -> pd.DataFrame:
        _, files = self.load(run_id)
        # Group labels must keep their original text (e.g. numeric-looking IDs).
        frame = pd.read_csv(
            io.BytesIO(files["result.csv"]),
            dtype={"group": "string"},
            keep_default_na=False,
            na_values=[""],
        )
        return frame

    def plan(self, run_id: str) -> AnalysisPlan:
        _, files = self.load(run_id)
        return AnalysisPlan.model_validate(json.loads(files["plan.json"]))
