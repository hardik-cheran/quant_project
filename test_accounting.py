
from OrderBook import OrderBook, MarketMaker


def test_long_position():
    book = OrderBook()
    mm = MarketMaker("MM")
    book.traders["MM"] = mm

    # Buy 10 units at 100
    book.record_trade(100, 10, "MM", "T1")

    assert mm.inventory == 10
    assert mm.cash == -1000
    assert mm.avg_cost == 100
    assert mm.realized_pnl == 0

    # Sell 10 units at 110
    book.record_trade(110, 10, "T1", "MM")

    assert mm.inventory == 0
    assert mm.cash == 100
    assert mm.realized_pnl == 100
    assert mm.avg_cost == 0

    print("Long position test passed!")


def test_short_position():
    book = OrderBook()
    mm = MarketMaker("MM")
    book.traders["MM"] = mm

    # Sell 10 units at 100
    book.record_trade(100, 10, "T1", "MM")

    assert mm.inventory == -10
    assert mm.cash == 1000
    assert mm.avg_cost == 100
    assert mm.realized_pnl == 0

    # Buy back 10 units at 90
    book.record_trade(90, 10, "MM", "T1")

    assert mm.inventory == 0
    assert mm.cash == 100
    assert mm.realized_pnl == 100
    assert mm.avg_cost == 0

    print("Short position test passed!")


def test_position_reversal():
    book = OrderBook()
    mm = MarketMaker("MM")
    book.traders["MM"] = mm

    # Buy 10 at 100
    book.record_trade(100, 10, "MM", "T1")

    # Sell 20 at 110
    book.record_trade(110, 20, "T1", "MM")

    assert mm.inventory == -10
    assert mm.realized_pnl == 100
    assert mm.avg_cost == 110
    assert mm.cash == 1200

    print("Position reversal test passed!")


if __name__ == "__main__":
    test_long_position()
    test_short_position()
    test_position_reversal()

    print("\nAll accounting tests passed!")
