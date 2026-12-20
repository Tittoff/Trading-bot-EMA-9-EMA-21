from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from .models import DailyBar


OKX_CANDLESTICK_TIMEZONE = timezone(timedelta(hours=8))


class OKXAPIError(RuntimeError):
    pass


@dataclass(frozen=True)
class OKXCredentials:
    api_key: str
    secret_key: str
    passphrase: str

    @classmethod
    def from_env(cls) -> OKXCredentials:
        env_names = ("OKX_API_KEY", "OKX_API_SECRET", "OKX_API_PASSPHRASE")
        missing = [name for name in env_names if not os.environ.get(name, "").strip()]
        if missing:
            raise ValueError(
                "Variables d’environnement manquantes : " + ", ".join(missing)
            )
        return cls(
            api_key=os.environ["OKX_API_KEY"].strip(),
            secret_key=os.environ["OKX_API_SECRET"].strip(),
            passphrase=os.environ["OKX_API_PASSPHRASE"].strip(),
        )


def sign_request(
    secret_key: str, timestamp: str, method: str, request_path: str, body: str = ""
) -> str:
    payload = f"{timestamp}{method.upper()}{request_path}{body}"
    digest = hmac.new(
        secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).digest()
    return base64.b64encode(digest).decode("ascii")


def decimal_to_string(value: Decimal) -> str:
    return format(value, "f")


class OKXClient:
    def __init__(
        self,
        credentials: OKXCredentials | None = None,
        base_url: str = "https://www.okx.com",
        timeout: float = 10.0,
    ) -> None:
        self.credentials = credentials
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        body: dict[str, str] | None = None,
        authenticated: bool = False,
    ) -> Any:
        method = method.upper()
        body_text = json.dumps(body, separators=(",", ":")) if body is not None else ""
        query = urlencode(params or {})
        request_path = f"{path}?{query}" if query else path
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "x-simulated-trading": "1",
        }

        if authenticated:
            if self.credentials is None:
                raise ValueError("Des identifiants OKX Demo Trading sont requis.")
            timestamp = (
                datetime.now(timezone.utc)
                .isoformat(timespec="milliseconds")
                .replace("+00:00", "Z")
            )
            signature = sign_request(
                self.credentials.secret_key,
                timestamp,
                method,
                request_path,
                body_text,
            )
            headers.update(
                {
                    "OK-ACCESS-KEY": self.credentials.api_key,
                    "OK-ACCESS-SIGN": signature,
                    "OK-ACCESS-TIMESTAMP": timestamp,
                    "OK-ACCESS-PASSPHRASE": self.credentials.passphrase,
                }
            )

        request = urllib.request.Request(
            self.base_url + request_path,
            data=body_text.encode("utf-8") if body_text else None,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OKXAPIError(f"OKX HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise OKXAPIError(f"Erreur réseau OKX : {exc.reason}") from exc

        if payload.get("code") != "0":
            raise OKXAPIError(
                f"OKX {payload.get('code', 'erreur')}: {payload.get('msg', '')}"
            )
        return payload.get("data", [])

    def get_daily_candles(self, inst_id: str, limit: int = 100) -> list[DailyBar]:
        rows = self._request(
            "GET",
            "/api/v5/market/candles",
            params={"instId": inst_id, "bar": "1D", "limit": str(limit)},
        )
        bars: list[DailyBar] = []
        for row in rows:
            if len(row) < 9 or row[8] != "1":
                continue
            timestamp = datetime.fromtimestamp(
                int(row[0]) / 1000, tz=OKX_CANDLESTICK_TIMEZONE
            )
            bars.append(
                DailyBar(
                    date=timestamp.date(),
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                )
            )
        bars.sort(key=lambda bar: bar.date)
        return bars

    def get_last_price(self, inst_id: str) -> float:
        data = self._request(
            "GET", "/api/v5/market/ticker", params={"instId": inst_id}
        )
        return float(data[0]["last"])

    def get_instrument(self, inst_id: str) -> dict[str, Any]:
        data = self._request(
            "GET",
            "/api/v5/public/instruments",
            params={"instId": inst_id, "instType": "MARGIN"},
        )
        if not data:
            raise OKXAPIError(f"Instrument MARGIN introuvable : {inst_id}.")
        return data[0]

    def get_balance(self) -> Any:
        return self._request("GET", "/api/v5/account/balance", authenticated=True)

    def get_position(self, inst_id: str, td_mode: str = "cross") -> Decimal:
        data = self._request(
            "GET",
            "/api/v5/account/positions",
            params={"instId": inst_id, "tdMode": td_mode},
            authenticated=True,
        )
        position = Decimal("0")
        for item in data:
            size = Decimal(item.get("pos") or "0")
            if item.get("posSide") == "short":
                size = -abs(size)
            elif item.get("posSide") == "long":
                size = abs(size)
            position += size
        return position

    def place_ioc_order(
        self,
        inst_id: str,
        td_mode: str,
        side: str,
        size: Decimal,
        price: Decimal,
    ) -> dict[str, Any]:
        if side not in {"buy", "sell"}:
            raise ValueError("Le côté de l’ordre doit être buy ou sell.")
        if size <= 0 or price <= 0:
            raise ValueError("La taille et le prix de l’ordre doivent être positifs.")
        body = {
            "instId": inst_id,
            "tdMode": td_mode,
            "side": side,
            "ordType": "ioc",
            "px": decimal_to_string(price),
            "sz": decimal_to_string(size),
        }
        data = self._request(
            "POST", "/api/v5/trade/order", body=body, authenticated=True
        )
        if not data:
            raise OKXAPIError("OKX n’a retourné aucun order.")
        order = data[0]
        status_code = order.get("sCode", "")
        if status_code not in {"", "0"}:
            raise OKXAPIError(
                f"Order OKX refusée {status_code}: {order.get('sMsg', '')}"
            )
        return order
