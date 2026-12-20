from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .models import BacktestResult, DailyBar, EMASignal, Position, Trade


@dataclass(frozen=True)
class _OpenPosition:
    side: Position
    signal_date: date
    entry_date: date
    entry_price: float
    size: float
    entry_equity: float
    liquidation_price: float


def _liquidation_price(side: Position, entry_price: float, leverage: float) -> float:
    if side is Position.LONG:
        return entry_price * max(0.0, 1 - 1 / leverage)
    return entry_price * (1 + 1 / leverage)


def _is_liquidated_at_open(position: _OpenPosition, price: float) -> bool:
    if position.side is Position.LONG:
        return price <= position.liquidation_price
    return price >= position.liquidation_price


def _close_position(
    position: _OpenPosition,
    exit_date: date,
    exit_price: float,
    fee_rate: float,
    liquidation: bool,
) -> tuple[Trade, float]:
    direction = 1 if position.side is Position.LONG else -1
    gross_equity = position.size * (
        1 + direction * (exit_price / position.entry_price - 1)
    )
    gross_equity = max(0.0, gross_equity)
    exit_equity = gross_equity * (1 - fee_rate)
    pnl = exit_equity - position.entry_equity
    trade = Trade(
        side=position.side,
        signal_date=position.signal_date,
        entry_date=position.entry_date,
        exit_date=exit_date,
        entry_price=position.entry_price,
        exit_price=exit_price,
        size=position.size,
        entry_equity=position.entry_equity,
        exit_equity=exit_equity,
        pnl=pnl,
        return_pct=pnl / position.entry_equity if position.entry_equity else 0.0,
        liquidation=liquidation,
        liquidation_price=position.liquidation_price if liquidation else None,
    )
    return trade, exit_equity


def _open_position(
    side: Position,
    signal_date: date,
    bar: DailyBar,
    equity: float,
    fee_rate: float,
    leverage: float,
) -> tuple[_OpenPosition, float]:
    entry_equity = equity
    size = equity * (1 - fee_rate)
    position = _OpenPosition(
        side=side,
        signal_date=signal_date,
        entry_date=bar.date,
        entry_price=bar.open,
        size=size,
        entry_equity=entry_equity,
        liquidation_price=_liquidation_price(side, bar.open, leverage),
    )
    return position, size


def backtest_daily(
    bars: Sequence[DailyBar],
    signals: Sequence[EMASignal],
    initial_cash: float = 10_000.0,
    fee_rate: float = 0.001,
    leverage: float = 2.0,
) -> BacktestResult:
    if len(bars) != len(signals):
        raise ValueError("Les bougies et les signaux doivent avoir la même longueur.")
    if not bars:
        raise ValueError("Au moins une bougie daily est requise.")
    if initial_cash <= 0:
        raise ValueError("Le capital initial doit être strictement positif.")
    if not 0 <= fee_rate < 1:
        raise ValueError("Les frais doivent être supérieurs ou égaux à 0 et inférieurs à 1.")
    if leverage <= 0:
        raise ValueError("Le leverage doit être strictement positif.")

    for previous, current in zip(bars, bars[1:]):
        if current.date <= previous.date:
            raise ValueError("Les bougies doivent être triées par date strictement croissante.")

    equity = initial_cash
    open_position: _OpenPosition | None = None
    trade_log: list[Trade] = []

    for index, bar in enumerate(bars):
        if (
            open_position is not None
            and index > 0
            and _is_liquidated_at_open(open_position, bar.open)
        ):
            trade, equity = _close_position(
                open_position, bar.date, bar.open, fee_rate, liquidation=True
            )
            trade_log.append(trade)
            open_position = None

        if index > 0:
            signal = signals[index - 1]
            if signal.event == "flat":
                if open_position is not None:
                    trade, equity = _close_position(
                        open_position,
                        bar.date,
                        bar.open,
                        fee_rate,
                        liquidation=False,
                    )
                    trade_log.append(trade)
                    open_position = None
            elif signal.event in {"long_cross", "short_cross"}:
                if open_position is not None:
                    trade, equity = _close_position(
                        open_position,
                        bar.date,
                        bar.open,
                        fee_rate,
                        liquidation=False,
                    )
                    trade_log.append(trade)
                    open_position = None
                if equity > 0:
                    side = (
                        Position.LONG
                        if signal.event == "long_cross"
                        else Position.SHORT
                    )
                    open_position, equity = _open_position(
                        side, signal.date, bar, equity, fee_rate, leverage
                    )

        if open_position is not None:
            if (
                open_position.side is Position.LONG
                and bar.low <= open_position.liquidation_price
            ):
                trade, equity = _close_position(
                    open_position,
                    bar.date,
                    open_position.liquidation_price,
                    fee_rate,
                    liquidation=True,
                )
                trade_log.append(trade)
                open_position = None
            elif (
                open_position.side is Position.SHORT
                and bar.high >= open_position.liquidation_price
            ):
                trade, equity = _close_position(
                    open_position,
                    bar.date,
                    open_position.liquidation_price,
                    fee_rate,
                    liquidation=True,
                )
                trade_log.append(trade)
                open_position = None

    if open_position is not None:
        trade, equity = _close_position(
            open_position,
            bars[-1].date,
            bars[-1].close,
            fee_rate,
            liquidation=False,
        )
        trade_log.append(trade)

    return BacktestResult(
        initial_cash=initial_cash,
        final_equity=equity,
        total_return=equity / initial_cash - 1,
        trades=len(trade_log),
        trade_log=tuple(trade_log),
    )
