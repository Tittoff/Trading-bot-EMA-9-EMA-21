import unittest
from decimal import Decimal

from trading_bot.execution import OKXMarginExecutor
from trading_bot.models import Position


class FakeOKXClient:
    def __init__(self) -> None:
        self.position = Decimal("0")
        self.orders: list[dict[str, object]] = []

    def get_instrument(self, inst_id: str) -> dict[str, str]:
        return {"lotSz": "0.0001", "minSz": "0.0001", "tickSz": "0.01"}

    def get_position(self, inst_id: str, td_mode: str) -> Decimal:
        return self.position

    def get_last_price(self, inst_id: str) -> float:
        return 50_000.123

    def place_ioc_order(
        self,
        inst_id: str,
        td_mode: str,
        side: str,
        size: Decimal,
        price: Decimal,
    ) -> dict[str, str]:
        self.orders.append(
            {"side": side, "size": size, "price": price, "tdMode": td_mode}
        )
        self.position += size if side == "buy" else -size
        return {"ordId": str(len(self.orders))}


class OKXMarginExecutorTests(unittest.TestCase):
    def test_syncs_long_short_and_flat_positions(self) -> None:
        client = FakeOKXClient()
        executor = OKXMarginExecutor(client, order_size=Decimal("0.001"))

        long_result = executor.sync(Position.LONG)
        self.assertEqual(long_result.side, "buy")
        self.assertEqual(long_result.quantity, Decimal("0.001"))
        self.assertEqual(long_result.price, Decimal("50000.12"))
        self.assertEqual(client.position, Decimal("0.001"))

        short_result = executor.sync(Position.SHORT)
        self.assertEqual(short_result.side, "sell")
        self.assertEqual(short_result.quantity, Decimal("0.002"))
        self.assertEqual(client.position, Decimal("-0.001"))

        flat_result = executor.sync(Position.FLAT)
        self.assertEqual(flat_result.side, "buy")
        self.assertEqual(flat_result.quantity, Decimal("0.001"))
        self.assertEqual(client.position, Decimal("0"))
        self.assertEqual(len(client.orders), 3)

        executor.sync(Position.FLAT)
        self.assertEqual(len(client.orders), 3)

    def test_rejects_non_positive_order_size(self) -> None:
        with self.assertRaises(ValueError):
            OKXMarginExecutor(FakeOKXClient(), order_size=Decimal("0"))


if __name__ == "__main__":
    unittest.main()
