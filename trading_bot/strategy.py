from __future__ import annotations

from collections.abc import Sequence

from .models import DailyBar, EMASignal, Position


def exponential_moving_average(
    values: Sequence[float], period: int
) -> list[float | None]:
    if period <= 0:
        raise ValueError("La période EMA doit être strictement positive.")

    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result

    alpha = 2.0 / (period + 1)
    previous = sum(values[:period]) / period
    result[period - 1] = previous
    for index in range(period, len(values)):
        previous = alpha * values[index] + (1 - alpha) * previous
        result[index] = previous
    return result


def ema_crossover_signals(
    bars: Sequence[DailyBar],
    fast_period: int = 9,
    slow_period: int = 21,
    trend_period: int | None = None,
) -> list[EMASignal]:
    if fast_period <= 0 or slow_period <= 0:
        raise ValueError("Les périodes EMA doivent être strictement positives.")
    if fast_period >= slow_period:
        raise ValueError("La période rapide doit être inférieure à la période lente.")
    if trend_period is not None and trend_period <= 0:
        raise ValueError("La période de tendance doit être strictement positive.")

    closes = [bar.close for bar in bars]
    fast_emas = exponential_moving_average(closes, fast_period)
    slow_emas = exponential_moving_average(closes, slow_period)
    trend_emas = (
        exponential_moving_average(closes, trend_period)
        if trend_period is not None
        else [None] * len(bars)
    )

    signals: list[EMASignal] = []
    position = Position.FLAT
    previous_fast: float | None = None
    previous_slow: float | None = None

    for index, bar in enumerate(bars):
        fast = fast_emas[index]
        slow = slow_emas[index]
        trend = trend_emas[index]
        event: str | None = None

        if fast is not None and slow is not None:
            if previous_fast is not None and previous_slow is not None:
                raw_event: str | None = None
                if previous_fast <= previous_slow and fast > slow:
                    raw_event = "long_cross"
                elif previous_fast >= previous_slow and fast < slow:
                    raw_event = "short_cross"

                if raw_event is not None:
                    target = (
                        Position.LONG
                        if raw_event == "long_cross"
                        else Position.SHORT
                    )
                    if trend_period is None:
                        position = target
                        event = raw_event
                    elif position is not Position.FLAT:
                        position = Position.FLAT
                        event = "flat"
                    elif trend is not None:
                        trend_aligned = (
                            bar.close > trend
                            if target is Position.LONG
                            else bar.close < trend
                        )
                        if trend_aligned:
                            position = target
                            event = raw_event
                if trend_period is not None and trend is not None and event is None:
                    if position is Position.LONG and bar.close < trend:
                        position = Position.FLAT
                        event = "flat"
                    elif position is Position.SHORT and bar.close > trend:
                        position = Position.FLAT
                        event = "flat"
            previous_fast = fast
            previous_slow = slow

        signals.append(
            EMASignal(
                date=bar.date,
                ema_fast=fast,
                ema_slow=slow,
                position=position,
                event=event,
                ema_trend=trend,
            )
        )

    return signals
