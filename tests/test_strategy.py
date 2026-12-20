import unittest
from datetime import date, timedelta

from trading_bot.models import DailyBar, Position
from trading_bot.strategy import ema_crossover_signals, exponential_moving_average


def bars_from_closes(closes: list[float]) -> list[DailyBar]:
    start = date(2024, 1, 1)
    return [
        DailyBar(
            date=start + timedelta(days=index),
            open=close,
            high=close,
            low=close,
            close=close,
            volume=1_000,
        )
        for index, close in enumerate(closes)
    ]


class ExponentialMovingAverageTests(unittest.TestCase):
    def test_seeds_with_sma_then_applies_ema(self) -> None:
        self.assertEqual(
            exponential_moving_average([1, 2, 3, 4, 5], 3),
            [None, None, 2.0, 3.0, 4.0],
        )

    def test_rejects_invalid_period(self) -> None:
        with self.assertRaises(ValueError):
            exponential_moving_average([1], 0)


class EMACrossoverTests(unittest.TestCase):
    def test_generates_long_and_short_crosses_and_keeps_position(self) -> None:
        bars = bars_from_closes([10, 10, 10, 12, 8, 14])
        signals = ema_crossover_signals(bars, fast_period=2, slow_period=3)
        self.assertEqual(
            [signal.event for signal in signals],
            [None, None, None, "long_cross", "short_cross", "long_cross"],
        )
        self.assertEqual(
            [signal.position for signal in signals],
            [
                Position.FLAT,
                Position.FLAT,
                Position.FLAT,
                Position.LONG,
                Position.SHORT,
                Position.LONG,
            ],
        )

    def test_default_periods_are_9_and_21(self) -> None:
        signals = ema_crossover_signals(bars_from_closes([10] * 25))
        self.assertTrue(all(signal.ema_fast is None for signal in signals[:8]))
        self.assertTrue(all(signal.ema_slow is None for signal in signals[:20]))
        self.assertIsNotNone(signals[20].ema_fast)
        self.assertIsNotNone(signals[20].ema_slow)
        self.assertTrue(all(signal.position is Position.FLAT for signal in signals))

    def test_trend_filter_suppresses_unconfirmed_or_unaligned_crosses(self) -> None:
        bars = bars_from_closes([20, 20, 20, 20, 8, 9, 15, 18, 8])
        signals = ema_crossover_signals(
            bars, fast_period=2, slow_period=3, trend_period=6
        )
        self.assertEqual(
            [signal.event for signal in signals],
            [None, None, None, None, None, None, None, None, "short_cross"],
        )
        self.assertEqual(signals[-1].position, Position.SHORT)
        self.assertIsNotNone(signals[-1].ema_trend)

    def test_trend_filter_closes_without_reversing(self) -> None:
        bars = bars_from_closes([25, 8, 20, 8, 20, 10, 15, 25, 20, 15, 12, 15, 20, 15])
        signals = ema_crossover_signals(
            bars, fast_period=2, slow_period=3, trend_period=6
        )
        self.assertEqual(
            [signal.event for signal in signals],
            [
                None,
                None,
                None,
                None,
                None,
                "short_cross",
                "flat",
                None,
                None,
                "short_cross",
                None,
                None,
                "flat",
                "short_cross",
            ],
        )
        self.assertEqual(signals[6].position, Position.FLAT)
        self.assertEqual(signals[12].position, Position.FLAT)

    def test_open_position_goes_flat_at_crossover_when_filter_enabled(self) -> None:
        bars = bars_from_closes([20, 20, 20, 20, 8, 9, 15, 18, 8, 15])
        signals = ema_crossover_signals(
            bars, fast_period=2, slow_period=3, trend_period=6
        )
        self.assertEqual(
            [signal.event for signal in signals],
            [None, None, None, None, None, None, None, None, "short_cross", "flat"],
        )
        self.assertEqual(signals[-2].position, Position.SHORT)
        self.assertEqual(signals[-1].position, Position.FLAT)

    def test_rejects_invalid_trend_period(self) -> None:
        with self.assertRaises(ValueError):
            ema_crossover_signals(bars_from_closes([1, 2]), trend_period=0)

    def test_requires_fast_period_shorter_than_slow_period(self) -> None:
        with self.assertRaises(ValueError):
            ema_crossover_signals(
                bars_from_closes([1, 2]), fast_period=3, slow_period=3
            )


if __name__ == "__main__":
    unittest.main()
