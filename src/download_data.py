"""Download the M5 (Walmart) forecasting data into data/raw/m5/.

Primary source: the M5 competition (kaggle.com/c/m5-forecasting-accuracy, organised by
the University of Nicosia's MOFC). Kaggle requires a signed-in account, so this script uses
Nixtla's public mirror of the original competition files:
https://github.com/Nixtla/m5-forecasts/raw/main/datasets/m5.zip

The pipeline checks the extracted files against the published M5 shape
(30,490 item-store series, 1,941 days) before any analysis runs.

Usage:
    python -m src.download_data
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from src._fetch import fetch, sha256, write_manifest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
URL = "https://github.com/Nixtla/m5-forecasts/raw/main/datasets/m5.zip"


def main() -> None:
    archive = fetch(URL, RAW / "m5.zip")
    target = RAW / "m5"
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            name = Path(member.filename).name
            if not name or member.is_dir() or name.startswith("."):
                continue
            out = target / name
            if not out.exists() or out.stat().st_size != member.file_size:
                with zf.open(member) as src, open(out, "wb") as dst:
                    dst.write(src.read())
            print(f"ok  {name:35s} {member.file_size / 1e6:8.1f} MB")
    entries = [{"file": "m5.zip", "bytes": archive.stat().st_size, "sha256": sha256(archive), "url": URL}]
    write_manifest(RAW, entries)


if __name__ == "__main__":
    main()
