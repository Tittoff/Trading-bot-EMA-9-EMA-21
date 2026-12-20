from __future__ import annotations

from collections.abc import Sequence

from .models import BacktestResult, DailyBar, EMASignal, Position


def backtest_daily(
    bars: Sequence[DailyBar],
    signals: Sequence[EMASignal],
    initial_cash: float = 10_000.0,
    fee_rate: float = 0.001,
) -> BacktestResult:
    if len(bars) != len(signals):
        raise ValueError("Les bougies et les signaux doivent avoir la même longueur.")
    if not bars:
        raise ValueError("Au moins une bougie daily est requise.")
    if initial_cash <= 0:
        raise ValueError("Le capital initial doit être strictement positif.")
    if not 0 <= fee_rate < 1:
        raise ValueError("Les frais doivent être supérieurs ou égaux à 0 et inférieurs à 1.")

    for previous, current in zip(bars, bars[1:]):
        if current.date <= previous.date:
            raise ValueError("Les bougies doivent être triées par date strictement croissante.")

    equity = initial_cash
    position = Position.FLAT
    trades = 0

    for index, bar in enumerate(bars):
        if index > 0:
            target_position = signals[index - 1].position
            if target_position != position:
                equity *= 1 - fee_rate
                position = target_position
                trades += 1

        end_price = bars[index + 1].open if index + 1 < len(bars) else bar.close
        period_return = end_price / bar.open - 1
        if position is Position.LONG:
            equity *= 1 + period_return
        elif position is Position.SHORT:
            equity *= 1 - period_return
        equity = max(0.0, equity)

    if position is not Position.FLAT:
        equity *= 1 - fee_rate
        trades += 1

    return BacktestResult(
        initial_cash=initial_cash,
        final_equity=equity,
        total_return=equity / initial_cash - 1,
        trades=trades,
    )
