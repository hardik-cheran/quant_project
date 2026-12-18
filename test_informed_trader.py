
from InformedTrader import InformedTrader
from OrderBook import OrderBook, calculate_net_order_flow


def test_closing_long_position_counts_as_negative_order_flow():
    book = OrderBook(tick_size=0.05, lot_size=10)

    # Create a valid market with external liquidity.
    book.add_limit_buy(99.0, 10, "T1")
    book.add_limit_sell(101.0, 10, "T2")

    trader = InformedTrader("IT1", threshold=0.5)
    trader.inventory = 10

    # Fair value below mid-price: trader should close its long.
    report = trader.step(book, fair_value=98.0)

    assert trader.last_action == "MARKET_SELL"
    assert report is not None
    assert report["filled_quantity"] == 10

    net_flow = calculate_net_order_flow([
        (trader.trader_id, report, trader.last_action)
    ])

    assert net_flow == -10
