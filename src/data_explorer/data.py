"""Bounded UTF-8 CSV parsing with a recorded, deliberately small type policy."""

import csv
import hashlib
import io
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from data_explorer.contracts import ColumnProfile, DatasetProfile
from data_explorer.errors import DataError

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 100
DATE_PATTERN = r"\d{4}-\d{2}-\d{2}"
NUMBER_PATTERN = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


@dataclass
class Dataset:
    raw: bytes
    frame: pd.DataFrame
    profile: DatasetProfile


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_csv(raw: bytes, filename: str = "upload.csv") -> Dataset:
    if not raw or len(raw) > MAX_BYTES:
        raise DataError("Upload a non-empty CSV no larger than 5 MiB.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DataError("Save the CSV using UTF-8 encoding and try again.") from exc
    if "\x00" in text:
        raise DataError("The file contains binary data; choose a UTF-8 CSV.")
    try:
        reader = csv.reader(io.StringIO(text), strict=True)
        headers = next(reader)
        if not headers or any(not h.strip() for h in headers):
            raise DataError("Every CSV column needs a non-empty header.")
        if len(set(headers)) != len(headers):
            raise DataError("CSV headers must be unique.")
        if len(headers) > MAX_COLUMNS:
            raise DataError(f"Supported limit: at most {MAX_COLUMNS} columns.")
        rows = []
        for row in reader:
            if not row:  # Blank lines carry no observations.
                continue
            if len(row) != len(headers):
                raise DataError(f"CSV record {len(rows) + 2} has the wrong number of fields.")
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise DataError(f"Supported limit: at most {MAX_ROWS:,} rows.")
    except (csv.Error, StopIteration) as exc:
        raise DataError("The CSV could not be read. Check its header, quotes and commas.") from exc
    if not rows:
        raise DataError("The CSV needs at least one data row.")

    frame = pd.DataFrame(rows, columns=headers, dtype="string").replace("", pd.NA)
    profiles = []
    for name in headers:
        values = frame[name].dropna()
        kind = "text"
        if not values.empty and values.str.fullmatch(DATE_PATTERN).all():
            try:
                frame[name] = pd.to_datetime(frame[name], format="%Y-%m-%d", errors="raise")
            except (ValueError, OverflowError) as exc:
                raise DataError(f"Column '{name}' contains an invalid ISO date.") from exc
            kind = "date"
        elif not values.empty and values.str.fullmatch(NUMBER_PATTERN).all():
            # Preserve identifier-like zero-prefixed strings, e.g. station code 001.
            leading_zero = values.str.match(r"[+-]?0\d").any()
            if not leading_zero:
                try:
                    numbers = pd.to_numeric(frame[name], errors="raise").astype("Float64")
                except (ValueError, OverflowError) as exc:
                    raise DataError(f"Column '{name}' contains an out-of-range number.") from exc
                if not np.isfinite(numbers.dropna().to_numpy(dtype=float)).all():
                    raise DataError(f"Column '{name}' contains an out-of-range number.")
                frame[name] = numbers
                kind = "number"
        profiles.append(ColumnProfile(name=name, kind=kind, missing=int(frame[name].isna().sum())))
    return Dataset(
        raw=raw,
        frame=frame,
        profile=DatasetProfile(
            dataset_id=digest(raw),
            filename=re.split(r"[/\\]", filename)[-1],
            rows=len(frame),
            columns=profiles,
        ),
    )
