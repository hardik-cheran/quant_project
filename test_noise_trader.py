
import pytest

from NoiseTrader import NoiseTrader
from OrderBook import OrderBook


@pytest.mark.parametrize(
    "maintenance_draw, expected_method",
    [
        (0.05, "reprice"),
        (0.20, "cancel"),
    ],
)
def test_step_passes_shared_selection_draw(
    monkeypatch, maintenance_draw, expected_method
):
    book = OrderBook(tick_size=0.05, lot_size=10)

    # Give the trader a live order so maintenance is triggered.
    order = book.add_limit_buy(99.0, 10, "NT1")

    trader = NoiseTrader("NT1", "passive", seed=101)
    trader.active_orders.append(order["order_id"])

    received_draws = []

    def capture_draw(book_arg, selection_draw=None):
        received_draws.append(selection_draw)
        return True

    monkeypatch.setattr(
        trader,
        "reprice_random_order",
        capture_draw,
    )
    monkeypatch.setattr(
        trader,
        "cancel_random_order",
        capture_draw,
    )

    # Provide an opposing ask so the subsequent market buy can execute.
    book.add_limit_sell(101.0, 10, "T2")

    event = {
        "maintenance_draw": maintenance_draw,
        "maintenance_order_draw": 0.75,
        "quantity": 10,
        "action": "MARKET_BUY",
    }

    trader.step(book, event)

    assert received_draws == [0.75]
