from __future__ import annotations

import base64
import hashlib
import hmac
import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from trading_bot.okx import OKXCredentials, OKXClient, sign_request


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class OKXClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.credentials = OKXCredentials("key", "secret", "passphrase")
        self.client = OKXClient(self.credentials)

    def test_sign_request_uses_okx_payload(self) -> None:
        timestamp = "2024-01-01T00:00:00.000Z"
        path = "/api/v5/account/balance"
        payload = f"{timestamp}GET{path}"
        expected = base64.b64encode(
            hmac.new(b"secret", payload.encode("utf-8"), hashlib.sha256).digest()
        ).decode("ascii")
        self.assertEqual(sign_request("secret", timestamp, "GET", path), expected)

    @patch("trading_bot.okx.urllib.request.urlopen")
    def test_private_request_uses_demo_header(self, urlopen) -> None:
        urlopen.return_value = FakeResponse({"code": "0", "data": []})
        self.client.get_balance()
        request = urlopen.call_args.args[0]
        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertEqual(headers["x-simulated-trading"], "1")
        self.assertEqual(headers["ok-access-key"], "key")
        self.assertIn("ok-access-sign", headers)

    def test_candles_filter_unconfirmed_and_sort(self) -> None:
        rows = [
            ["1704153600000", "11", "12", "10", "11.5", "100", "0", "0", "0"],
            ["1704067200000", "10", "11", "9", "10.5", "100", "0", "0", "1"],
            ["1703980800000", "9", "10", "8", "9.5", "100", "0", "0", "1"],
        ]
        with patch.object(self.client, "_request", return_value=rows):
            bars = self.client.get_daily_candles("BTC-USDT")
        self.assertEqual([bar.date for bar in bars], [date(2023, 12, 31), date(2024, 1, 1)])
        self.assertEqual(bars[-1].close, 10.5)

    def test_daily_candle_date_uses_okx_utc8(self) -> None:
        timestamp = int(
            datetime(2024, 1, 2, 16, tzinfo=timezone.utc).timestamp() * 1000
        )
        rows = [[str(timestamp), "10", "11", "9", "10.5", "100", "0", "0", "1"]]
        with patch.object(self.client, "_request", return_value=rows):
            bars = self.client.get_daily_candles("BTC-USDT")
        self.assertEqual(bars[0].date, date(2024, 1, 3))

    def test_position_combines_net_and_short_signs(self) -> None:
        rows = [{"pos": "-0.002", "posSide": "net"}, {"pos": "0.001", "posSide": "short"}]
        with patch.object(self.client, "_request", return_value=rows):
            position = self.client.get_position("BTC-USDT")
        self.assertEqual(position, Decimal("-0.003"))


if __name__ == "__main__":
    unittest.main()
