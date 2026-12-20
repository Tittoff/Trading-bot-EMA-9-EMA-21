from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum


class Position(str, Enum):
    FLAT = "flat"
    LONG = "long"
    SHORT = "short"


@dataclass(frozen=True)
class DailyBar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        prices = (self.open, self.high, self.low, self.close)
        if any(price <= 0 for price in prices):
            raise ValueError("Les prix OHLC doivent être strictement positifs.")
        if self.volume < 0:
            raise ValueError("Le volume ne peut pas être négatif.")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError("Les bornes high/low doivent encadrer open et close.")


@dataclass(frozen=True)
class EMASignal:
    date: date
    ema_fast: float | None
    ema_slow: float | None
    position: Position
    event: str | None
    ema_trend: float | None = None


@dataclass(frozen=True)
class Trade:
    side: Position
    signal_date: date
    entry_date: date
    exit_date: date
    entry_price: float
    exit_price: float
    size: float
    entry_equity: float
    exit_equity: float
    pnl: float
    return_pct: float
    liquidation: bool
    liquidation_price: float | None


@dataclass(frozen=True)
class BacktestResult:
    initial_cash: float
    final_equity: float
    total_return: float
    trades: int
    trade_log: tuple[Trade, ...]
