from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from trading_bot.cli import main
from trading_bot.models import DailyBar, Position
from trading_bot.okx import OKXCredentials


def make_bars(count: int = 22) -> list[DailyBar]:
    start = date(2024, 1, 1)
    return [
        DailyBar(
            date=start + timedelta(days=index),
            open=100,
            high=101,
            low=99,
            close=100,
            volume=1_000,
        )
        for index in range(count)
    ]


class FakeOKXClient:
    def __init__(self, credentials: OKXCredentials | None = None) -> None:
        self.credentials = credentials

    def get_daily_candles(self, inst_id: str, limit: int) -> list[DailyBar]:
        return make_bars()


class CLITests(unittest.TestCase):
    @patch("trading_bot.cli.OKXCredentials.from_env")
    @patch("trading_bot.cli.OKXClient", FakeOKXClient)
    def test_okx_without_execute_does_not_require_credentials(
        self, from_env: Mock
    ) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            return_code = main(["okx"])
        payload = json.loads(output.getvalue())
        self.assertEqual(return_code, 0)
        self.assertFalse(payload["execute"])
        self.assertEqual(payload["environment"], "demo")
        from_env.assert_not_called()

    @patch("trading_bot.cli.OKXMarginExecutor")
    @patch("trading_bot.cli.OKXCredentials.from_env")
    @patch("trading_bot.cli.OKXClient", FakeOKXClient)
    def test_okx_execute_syncs_target_position(
        self, from_env: Mock, executor_class: Mock
    ) -> None:
        from_env.return_value = OKXCredentials("key", "secret", "passphrase")
        executor = executor_class.return_value
        executor.sync.return_value.position_before = Decimal("0")
        executor.sync.return_value.position_after = Decimal("0")
        executor.sync.return_value.target = Position.FLAT
        executor.sync.return_value.side = None
        executor.sync.return_value.quantity = None
        executor.sync.return_value.price = None
        executor.sync.return_value.order_id = None

        output = io.StringIO()
        with redirect_stdout(output):
            return_code = main(["okx", "--execute"])
        payload = json.loads(output.getvalue())
        self.assertEqual(return_code, 0)
        self.assertTrue(payload["execute"])
        executor.sync.assert_called_once_with(Position.FLAT)
        self.assertEqual(payload["execution"]["positionAfter"], "0")


if __name__ == "__main__":
    unittest.main()
