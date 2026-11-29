"""Explicit preparation of downloaded UCI station CSVs; no network access."""

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from data_explorer.data import digest, load_csv
from data_explorer.errors import DataError

PREPARATION_VERSION = "beijing-pm25-v1"
MAX_SOURCE_BYTES = 32 * 1024 * 1024
REQUIRED_COLUMNS = {"year", "month", "day", "hour", "station", "PM2.5"}


def prepare_air_quality(
    sources: list[Path],
    start: date,
    end: date,
    stations: set[str] | None = None,
    filename: str = "beijing-pm25.csv",
) -> tuple[bytes, dict]:
    """Retain hourly readings; start is inclusive and end is exclusive."""
    if not sources or len(sources) > 12:
        raise DataError("Choose between one and twelve extracted station CSVs.")
    if len({path.resolve() for path in sources}) != len(sources):
        raise DataError("Each source CSV must be supplied once.")
    if start >= end:
        raise DataError("The end date must be later than the start date.")
    if stations is not None and not stations:
        raise DataError("Select at least one station or omit the station selection.")
    rows, inputs, seen = [], [], set()
    for path in sources:
        try:
            if path.stat().st_size > MAX_SOURCE_BYTES:
                raise DataError("Each source CSV must be no larger than 32 MiB.")
            raw = path.read_bytes()
            if len(raw) > MAX_SOURCE_BYTES:
                raise DataError("Each source CSV must be no larger than 32 MiB.")
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
            headers = reader.fieldnames or []
            if len(set(headers)) != len(headers) or not REQUIRED_COLUMNS.issubset(headers):
                raise DataError(f"{path.name}: expected unique UCI station CSV columns.")
            inputs.append({"filename": path.name, "sha256": digest(raw), "bytes": len(raw)})
            for line_number, row in enumerate(reader, 2):
                if None in row or any(row.get(name) is None for name in REQUIRED_COLUMNS):
                    raise DataError(f"{path.name}, record {line_number}: malformed CSV row.")
                try:
                    day = date(int(row["year"]), int(row["month"]), int(row["day"]))
                    hour = int(row["hour"])
                    if not 0 <= hour <= 23:
                        raise ValueError("hour outside range")
                except ValueError as exc:
                    raise DataError(
                        f"{path.name}, record {line_number}: invalid date or hour."
                    ) from exc
                station = row["station"].strip()
                if not station:
                    raise DataError(f"{path.name}, record {line_number}: missing station.")
                if not start <= day < end or (stations is not None and station not in stations):
                    continue
                value = row["PM2.5"].strip()
                if value in {"NA", ""}:
                    value = ""
                else:
                    try:
                        if not Decimal(value).is_finite():
                            raise InvalidOperation
                    except InvalidOperation as exc:
                        raise DataError(
                            f"{path.name}, record {line_number}: invalid PM2.5 measurement."
                        ) from exc
                key = (day.isoformat(), station, hour)
                if key in seen:
                    raise DataError(
                        "Duplicate station/date/hour reading; check overlapping inputs."
                    )
                seen.add(key)
                rows.append((*key, value))
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            raise DataError(f"Could not read station CSV {path.name} as UTF-8 CSV.") from exc
    if not rows:
        raise DataError("No readings match this date and station selection.")
    rows.sort(key=lambda row: (row[0], row[1], row[2]))
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["Date", "Station", "Hour", "PM25_ug_m3"])
    writer.writerows(rows)
    prepared = output.getvalue().encode("utf-8")
    dataset = load_csv(prepared, filename)
    measurement = next(c for c in dataset.profile.columns if c.name == "PM25_ug_m3")
    if measurement.kind != "number":
        raise DataError("The selected subset needs at least one finite numeric PM2.5 reading.")
    manifest = {
        "preparation_version": PREPARATION_VERSION,
        "dataset_title": "Beijing Multi-Site Air Quality",
        "source_url": "https://archive.ics.uci.edu/dataset/501/beijing+multi+site+air+quality+data",
        "source_doi": "10.24432/C5RK5G",
        "license": "CC BY 4.0",
        "attribution": (
            "Chen, S. (2017). Beijing Multi-Site Air Quality. UCI Machine Learning Repository."
        ),
        "inputs": sorted(inputs, key=lambda item: (item["filename"], item["sha256"])),
        "selection": {
            "start_inclusive": start.isoformat(),
            "end_exclusive": end.isoformat(),
            "stations": sorted(stations) if stations is not None else None,
        },
        "transformations": [
            "Select declared dates/stations; retain one row per hourly observation.",
            "Combine year/month/day into an ISO date; retain the original hour separately.",
            "Trim selected fields; replace PM2.5 NA markers with blanks; do not impute.",
            "Reject duplicate station/date/hour keys; sort by date, station, then hour.",
            "Rename station to Station and PM2.5 to PM25_ug_m3; keep Date and Hour.",
        ],
        "units": {"PM25_ug_m3": "micrograms per cubic metre", "Hour": "source hour, 0 to 23"},
        "interpretation": (
            "Means average available hourly observations; no daily averaging/resampling."
        ),
        "output": {
            "sha256": digest(prepared),
            "bytes": len(prepared),
            "rows": len(rows),
            "missing_pm25": measurement.missing,
            "stations": sorted({row[1] for row in rows}),
            "profile": dataset.profile.model_dump(),
        },
    }
    return prepared, manifest
