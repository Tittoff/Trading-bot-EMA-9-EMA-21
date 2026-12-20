import tempfile
import unittest
from datetime import date
from pathlib import Path

from trading_bot.data import load_daily_bars


class DataTests(unittest.TestCase):
    def test_loads_and_sorts_csv(self) -> None:
        content = (
            "date,open,high,low,close,volume\n"
            "2024-01-02,11,12,10,11.5,200\n"
            "2024-01-01,10,11,9,10.5,100\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bars.csv"
            path.write_text(content, encoding="utf-8")
            bars = load_daily_bars(path)
        self.assertEqual([bar.date for bar in bars], [date(2024, 1, 1), date(2024, 1, 2)])

    def test_rejects_duplicate_dates(self) -> None:
        content = (
            "date,open,high,low,close,volume\n"
            "2024-01-01,10,11,9,10.5,100\n"
            "2024-01-01,10,11,9,10.5,100\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bars.csv"
            path.write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                load_daily_bars(path)


if __name__ == "__main__":
    unittest.main()
