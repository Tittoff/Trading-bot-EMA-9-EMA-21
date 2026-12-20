from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

from .models import Position
from .okx import OKXClient


@dataclass(frozen=True)
class ExecutionResult:
    target: Position
    position_before: Decimal
    position_after: Decimal
    side: str | None
    quantity: Decimal | None
    price: Decimal | None
    order_id: str | None


class OKXMarginExecutor:
    def __init__(
        self,
        client: OKXClient,
        inst_id: str = "BTC-USDT",
        order_size: Decimal = Decimal("0.001"),
    ) -> None:
        if order_size <= 0:
            raise ValueError("La taille d’ordre doit être strictement positive.")
        self.client = client
        self.inst_id = inst_id
        self.order_size = order_size
        self.td_mode = "cross"

    def target_size(self, position: Position) -> Decimal:
        if position is Position.LONG:
            return self.order_size
        if position is Position.SHORT:
            return -self.order_size
        return Decimal("0")

    @staticmethod
    def _round_down(value: Decimal, increment: Decimal) -> Decimal:
        return (value / increment).to_integral_value(rounding=ROUND_DOWN) * increment

    @staticmethod
    def _round_price(value: Decimal, increment: Decimal) -> Decimal:
        return (value / increment).to_integral_value(rounding=ROUND_HALF_UP) * increment

    def sync(self, target: Position) -> ExecutionResult:
        instrument = self.client.get_instrument(self.inst_id)
        lot_size = Decimal(instrument["lotSz"])
        min_size = Decimal(instrument.get("minSz") or str(lot_size))
        tick_size = Decimal(instrument["tickSz"])

        position_before = self.client.get_position(self.inst_id, self.td_mode)
        difference = self.target_size(target) - position_before
        quantity = self._round_down(abs(difference), lot_size)
        if quantity < min_size:
            return ExecutionResult(
                target=target,
                position_before=position_before,
                position_after=position_before,
                side=None,
                quantity=None,
                price=None,
                order_id=None,
            )

        side = "buy" if difference > 0 else "sell"
        price = self._round_price(
            Decimal(str(self.client.get_last_price(self.inst_id))), tick_size
        )
        order = self.client.place_ioc_order(
            self.inst_id,
            self.td_mode,
            side,
            quantity,
            price,
        )
        position_after = self.client.get_position(self.inst_id, self.td_mode)
        return ExecutionResult(
            target=target,
            position_before=position_before,
            position_after=position_after,
            side=side,
            quantity=quantity,
            price=price,
            order_id=order.get("ordId"),
        )
