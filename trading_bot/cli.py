from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from .backtest import backtest_daily
from .data import load_daily_bars
from .execution import ExecutionResult, OKXMarginExecutor
from .models import EMASignal, Trade
from .okx import OKXAPIError, OKXClient, OKXCredentials
from .strategy import ema_crossover_signals


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Stratégie daily long/short EMA 9/21 avec backtest et OKX Demo Trading."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    backtest_parser = subparsers.add_parser("backtest", help="Backtest sur un CSV OHLCV.")
    backtest_parser.add_argument("csv", type=Path, help="Fichier CSV OHLCV daily.")
    backtest_parser.add_argument("--fast-period", type=int, default=9)
    backtest_parser.add_argument("--slow-period", type=int, default=21)
    backtest_parser.add_argument("--initial-cash", type=float, default=10_000.0)
    backtest_parser.add_argument("--fee-rate", type=float, default=0.001)
    backtest_parser.add_argument("--leverage", type=float, default=2.0)
    backtest_parser.add_argument("--trend-period", type=int, default=None)
    backtest_parser.add_argument("--signals-out", type=Path)

    okx_parser = subparsers.add_parser(
        "okx", help="Signaux OKX Demo Trading ; orders uniquement avec --execute."
    )
    okx_parser.add_argument("--inst-id", default="BTC-USDT")
    okx_parser.add_argument("--order-size", type=Decimal, default=Decimal("0.001"))
    okx_parser.add_argument("--fast-period", type=int, default=9)
    okx_parser.add_argument("--slow-period", type=int, default=21)
    okx_parser.add_argument("--limit", type=int, default=100)
    okx_parser.add_argument("--trend-period", type=int, default=None)
    okx_parser.add_argument("--execute", action="store_true")
    return parser


def write_signals(path: Path, signals: Sequence[EMASignal]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "ema_fast", "ema_slow", "ema_trend", "position", "event"])
        for signal in signals:
            writer.writerow(
                [
                    signal.date.isoformat(),
                    "" if signal.ema_fast is None else signal.ema_fast,
                    "" if signal.ema_slow is None else signal.ema_slow,
                    "" if signal.ema_trend is None else signal.ema_trend,
                    signal.position.value,
                    signal.event or "",
                ]
            )


def trade_payload(trade: Trade) -> dict[str, object]:
    return {
        "side": trade.side.value,
        "signalDate": trade.signal_date.isoformat(),
        "entryDate": trade.entry_date.isoformat(),
        "exitDate": trade.exit_date.isoformat(),
        "entryPrice": trade.entry_price,
        "exitPrice": trade.exit_price,
        "size": trade.size,
        "entryEquity": trade.entry_equity,
        "exitEquity": trade.exit_equity,
        "pnl": trade.pnl,
        "returnPct": trade.return_pct,
        "liquidation": trade.liquidation,
        "liquidationPrice": trade.liquidation_price,
    }


def run_backtest(args: argparse.Namespace) -> dict[str, object]:
    bars = load_daily_bars(args.csv)
    signals = ema_crossover_signals(
        bars,
        fast_period=args.fast_period,
        slow_period=args.slow_period,
        trend_period=args.trend_period,
    )
    result = backtest_daily(
        bars,
        signals,
        initial_cash=args.initial_cash,
        fee_rate=args.fee_rate,
        leverage=args.leverage,
    )
    if args.signals_out is not None:
        write_signals(args.signals_out, signals)
    return {
        "initial_cash": result.initial_cash,
        "final_equity": result.final_equity,
        "total_return": result.total_return,
        "trades": result.trades,
        "leverage": args.leverage,
        "trendPeriod": args.trend_period,
        "long_crosses": sum(signal.event == "long_cross" for signal in signals),
        "short_crosses": sum(signal.event == "short_cross" for signal in signals),
        "tradeLog": [trade_payload(trade) for trade in result.trade_log],
    }


def execution_payload(result: ExecutionResult) -> dict[str, object]:
    return {
        "targetPosition": result.target.value,
        "positionBefore": str(result.position_before),
        "positionAfter": str(result.position_after),
        "side": result.side,
        "quantity": str(result.quantity) if result.quantity is not None else None,
        "price": str(result.price) if result.price is not None else None,
        "orderId": result.order_id,
    }


def run_okx(args: argparse.Namespace) -> dict[str, object]:
    if not 1 <= args.limit <= 100:
        raise ValueError("Le nombre de candles doit être compris entre 1 et 100.")
    credentials = OKXCredentials.from_env() if args.execute else None
    client = OKXClient(credentials)
    bars = client.get_daily_candles(args.inst_id, limit=args.limit)
    periods = [args.fast_period, args.slow_period]
    if args.trend_period is not None:
        periods.append(args.trend_period)
    required_bars = max(periods) + 1
    if len(bars) < required_bars:
        raise ValueError(
            f"Il faut au moins {required_bars} candles daily confirmées ; "
            f"{len(bars)} reçues."
        )

    signals = ema_crossover_signals(
        bars,
        fast_period=args.fast_period,
        slow_period=args.slow_period,
        trend_period=args.trend_period,
    )
    latest = signals[-1]
    payload: dict[str, object] = {
        "environment": "demo",
        "instId": args.inst_id,
        "tdMode": "cross",
        "trendPeriod": args.trend_period,
        "latestConfirmedDate": latest.date.isoformat(),
        "confirmedCandles": len(bars),
        "emaFast": latest.ema_fast,
        "emaSlow": latest.ema_slow,
        "targetPosition": latest.position.value,
        "event": latest.event,
        "execute": args.execute,
    }

    if args.execute:
        executor = OKXMarginExecutor(
            client, inst_id=args.inst_id, order_size=args.order_size
        )
        result = executor.sync(latest.position)
        payload["execution"] = execution_payload(result)
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "backtest":
            payload = run_backtest(args)
        else:
            payload = run_okx(args)
    except (ValueError, OKXAPIError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
