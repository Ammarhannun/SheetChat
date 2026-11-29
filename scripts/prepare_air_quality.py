"""Prepare extracted public station CSVs without network access or input overwrites."""

import argparse
import json
from datetime import date
from pathlib import Path

from data_explorer.errors import DataError
from data_explorer.preparation import prepare_air_quality


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, nargs="+", required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="Exclusive end date")
    parser.add_argument("--station", action="append", help="Repeat for multiple station names")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest_path = args.output.with_suffix(".manifest.json")
    if args.output.exists() or manifest_path.exists():
        parser.error("Choose a new output path; the CSV or preparation manifest already exists.")
    try:
        prepared, manifest = prepare_air_quality(
            args.input,
            args.start,
            args.end,
            set(args.station) if args.station else None,
            filename=args.output.name,
        )
        manifest["output"]["filename"] = args.output.name
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as stream:
            stream.write(prepared)
        with manifest_path.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    except (DataError, OSError) as exc:
        parser.exit(1, f"Preparation failed: {exc}\n")
    print(f"Prepared {manifest['output']['rows']} hourly readings: {args.output}")
    print(f"Missing PM2.5 values retained as blanks: {manifest['output']['missing_pm25']}")
    print(f"Preparation manifest: {manifest_path}")


if __name__ == "__main__":
    main()
