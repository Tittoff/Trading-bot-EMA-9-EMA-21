import unittest
from datetime import date, timedelta

from trading_bot.backtest import backtest_daily
from trading_bot.models import DailyBar, EMASignal, Position


def make_bars(
    opens: list[float],
    closes: list[float],
    highs: list[float] | None = None,
    lows: list[float] | None = None,
) -> list[DailyBar]:
    start = date(2024, 1, 1)
    highs = highs or [max(open_price, close) for open_price, close in zip(opens, closes)]
    lows = lows or [min(open_price, close) for open_price, close in zip(opens, closes)]
    return [
        DailyBar(
            date=start + timedelta(days=index),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=1_000,
        )
        for index, (open_price, high, low, close) in enumerate(
            zip(opens, highs, lows, closes)
        )
    ]


def make_signals(bars: list[DailyBar], events: list[str | None]) -> list[EMASignal]:
    position = Position.FLAT
    signals = []
    for bar, event in zip(bars, events):
        if event == "long_cross":
            position = Position.LONG
        elif event == "short_cross":
            position = Position.SHORT
        signals.append(EMASignal(bar.date, None, None, position, event))
    return signals


class BacktestTests(unittest.TestCase):
    def test_signal_at_close_is_applied_at_next_open(self) -> None:
        bars = make_bars([100, 110, 121, 133.1], [100, 110, 121, 146.41])
        signals = make_signals(bars, [None, "long_cross", None, None])
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 12_100)
        self.assertEqual(result.trades, 1)
        trade = result.trade_log[0]
        self.assertEqual(trade.signal_date, date(2024, 1, 2))
        self.assertEqual(trade.entry_date, date(2024, 1, 3))
        self.assertEqual(trade.exit_date, date(2024, 1, 4))
        self.assertEqual(trade.entry_price, 121)
        self.assertEqual(trade.exit_price, 146.41)
        self.assertEqual(trade.size, 10_000)

    def test_crossover_closes_and_reverses_at_same_open(self) -> None:
        bars = make_bars(
            [100, 100, 110, 121, 110], [100, 100, 110, 121, 99]
        )
        signals = make_signals(
            bars, [None, "long_cross", "short_cross", None, None]
        )
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 13_000)
        self.assertEqual(result.trades, 2)
        long_trade, short_trade = result.trade_log
        self.assertEqual(long_trade.entry_price, 110)
        self.assertEqual(long_trade.exit_price, 121)
        self.assertEqual(short_trade.entry_price, 121)
        self.assertEqual(short_trade.exit_price, 99)
        self.assertEqual(short_trade.size, 11_000)

    def test_short_position_profits_from_price_decline(self) -> None:
        bars = make_bars([100, 90, 99], [100, 90, 81])
        signals = make_signals(bars, ["short_cross", None, None])
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 11_000)

    def test_long_liquidation_uses_low(self) -> None:
        bars = make_bars(
            [100, 100, 100],
            [100, 100, 90],
            highs=[100, 100, 120],
            lows=[100, 100, 40],
        )
        signals = make_signals(bars, [None, "long_cross", None])
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 5_000)
        trade = result.trade_log[0]
        self.assertTrue(trade.liquidation)
        self.assertEqual(trade.liquidation_price, 50)
        self.assertEqual(trade.exit_price, 50)

    def test_short_liquidation_uses_high(self) -> None:
        bars = make_bars(
            [100, 100, 100],
            [100, 100, 120],
            highs=[100, 100, 160],
            lows=[100, 100, 90],
        )
        signals = make_signals(bars, [None, "short_cross", None])
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 5_000)
        trade = result.trade_log[0]
        self.assertTrue(trade.liquidation)
        self.assertEqual(trade.liquidation_price, 150)
        self.assertEqual(trade.exit_price, 150)

    def test_applies_fees_on_entry_and_exit(self) -> None:
        bars = make_bars([100, 110, 121, 133.1], [100, 110, 121, 146.41])
        signals = make_signals(bars, [None, "long_cross", None, None])
        result = backtest_daily(
            bars, signals, initial_cash=10_000, fee_rate=0.001
        )
        self.assertAlmostEqual(result.final_equity, 12_075.8121)
        self.assertEqual(result.trade_log[0].size, 9_990)

    def test_flat_event_closes_position_without_reentry(self) -> None:
        bars = make_bars([100, 110, 121], [100, 110, 133.1])
        signals = make_signals(bars, ["long_cross", "flat", None])
        result = backtest_daily(bars, signals, initial_cash=10_000, fee_rate=0)
        self.assertAlmostEqual(result.final_equity, 11_000)
        self.assertEqual(result.trades, 1)
        trade = result.trade_log[0]
        self.assertEqual(trade.entry_price, 110)
        self.assertEqual(trade.exit_price, 121)
        self.assertEqual(trade.exit_date, date(2024, 1, 3))

    def test_rejects_mismatched_signals(self) -> None:
        bars = make_bars([100], [100])
        with self.assertRaises(ValueError):
            backtest_daily(bars, [])

    def test_rejects_invalid_leverage(self) -> None:
        bars = make_bars([100], [100])
        with self.assertRaises(ValueError):
            backtest_daily(bars, make_signals(bars, [None]), leverage=0)


if __name__ == "__main__":
    unittest.main()
