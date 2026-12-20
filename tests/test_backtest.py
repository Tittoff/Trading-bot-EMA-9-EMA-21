import unittest
from datetime import date, timedelta

from trading_bot.backtest import backtest_daily
from trading_bot.models import DailyBar, EMASignal, Position


def make_bars(opens: list[float], closes: list[float]) -> list[DailyBar]:
    start = date(2024, 1, 1)
    return [
        DailyBar(
            date=start + timedelta(days=index),
            open=open_price,
            high=max(open_price, close),
            low=min(open_price, close),
            close=close,
            volume=1_000,
        )
        for index, (open_price, close) in enumerate(zip(opens, closes))
    ]


def make_signals(bars: list[DailyBar], positions: list[Position]) -> list[EMASignal]:
    return [
        EMASignal(bar.date, None, None, position, None)
        for bar, position in zip(bars, positions)
    ]


class BacktestTests(unittest.TestCase):
    def test_signal_at_close_is_applied_at_next_open(self) -> None:
        bars = make_bars(
            [100, 110, 121, 133.1], closes=[100, 110, 121, 146.41]
        )
        signals = make_signals(
            bars, [Position.FLAT, Position.LONG, Position.LONG, Position.LONG]
        )
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 12_100)
        self.assertEqual(result.trades, 2)

    def test_short_position_profits_from_price_decline(self) -> None:
        bars = make_bars([100, 90, 99], closes=[100, 90, 89.1])
        signals = make_signals(bars, [Position.SHORT] * 3)
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 9_900)

    def test_applies_fees_on_entry_and_exit(self) -> None:
        bars = make_bars(
            [100, 110, 121, 133.1], closes=[100, 110, 121, 146.41]
        )
        signals = make_signals(
            bars, [Position.FLAT, Position.LONG, Position.LONG, Position.LONG]
        )
        result = backtest_daily(
            bars, signals, initial_cash=10_000, fee_rate=0.001
        )
        self.assertAlmostEqual(result.final_equity, 12_075.8121)

    def test_rejects_mismatched_signals(self) -> None:
        bars = make_bars([100], [100])
        with self.assertRaises(ValueError):
            backtest_daily(bars, [])


if __name__ == "__main__":
    unittest.main()
