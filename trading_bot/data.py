from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .models import DailyBar


REQUIRED_COLUMNS = {"date", "open", "high", "low", "close", "volume"}


def load_daily_bars(path: str | Path) -> list[DailyBar]:
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(
                "Le CSV doit contenir les colonnes : date,open,high,low,close,volume."
            )
        bars = [
            DailyBar(
                date=date.fromisoformat(row["date"]),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row["volume"]),
            )
            for row in reader
        ]

    if not bars:
        raise ValueError("Le CSV ne contient aucune bougie.")

    bars.sort(key=lambda bar: bar.date)
    for previous, current in zip(bars, bars[1:]):
        if current.date == previous.date:
            raise ValueError(f"Date dupliquée : {current.date.isoformat()}.")
    return bars
