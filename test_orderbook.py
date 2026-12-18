
import unittest

from OrderBook import OrderBook


class TestOrderBook(unittest.TestCase):

    def setUp(self):
        self.book = OrderBook()

    def test_limit_buy_resting(self):
        report = self.book.add_limit_buy(99, 5, "T1")

        self.assertEqual(report["status"], "RESTING")
        self.assertEqual(report["remaining_quantity"], 5)
        self.assertTrue(self.book.validate_order_book())

    def test_limit_sell_resting(self):
        report = self.book.add_limit_sell(101, 5, "T1")

        self.assertEqual(report["status"], "RESTING")
        self.assertEqual(report["remaining_quantity"], 5)
        self.assertTrue(self.book.validate_order_book())

    def test_full_buy_execution(self):
        self.book.add_limit_sell(100, 5, "T1")

        report = self.book.add_limit_buy(100, 5, "T2")

        self.assertEqual(report["status"], "FILLED")
        self.assertEqual(report["filled_quantity"], 5)
        self.assertEqual(report["remaining_quantity"], 0)
        self.assertTrue(self.book.validate_order_book())

    def test_partial_buy_execution(self):
        self.book.add_limit_sell(100, 3, "T1")

        report = self.book.add_limit_buy(100, 5, "T2")

        self.assertEqual(report["status"], "PARTIALLY_FILLED")
        self.assertEqual(report["filled_quantity"], 3)
        self.assertEqual(report["remaining_quantity"], 2)
        self.assertTrue(self.book.validate_order_book())


    def test_full_sell_execution(self):
        self.book.add_limit_buy(100, 5, "T1")

        report = self.book.add_limit_sell(100, 5, "T2")

        self.assertEqual(report["status"], "FILLED")
        self.assertEqual(report["filled_quantity"], 5)
        self.assertEqual(report["remaining_quantity"], 0)
        self.assertTrue(self.book.validate_order_book())

    def test_partial_sell_execution(self):
        self.book.add_limit_buy(100, 3, "T1")

        report = self.book.add_limit_sell(100, 5, "T2")

        self.assertEqual(report["status"], "PARTIALLY_FILLED")
        self.assertEqual(report["filled_quantity"], 3)
        self.assertEqual(report["remaining_quantity"], 2)
        self.assertTrue(self.book.validate_order_book())

    def test_market_buy(self):
        self.book.add_limit_sell(100, 3, "T1")
        self.book.add_limit_sell(101, 2, "T2")

        report = self.book.market_buy("T3",5)

        self.assertEqual(report["filled_quantity"], 5)
        self.assertEqual(report["unfilled_quantity"], 0)
        self.assertAlmostEqual(
            report["average_execution_price"], 100.4
        )
        self.assertTrue(self.book.validate_order_book())

    def test_market_sell(self):
        self.book.add_limit_buy(100, 3, "T1")
        self.book.add_limit_buy(99, 2, "T2")

        report = self.book.market_sell("T3",5)

        self.assertEqual(report["filled_quantity"], 5)
        self.assertEqual(report["unfilled_quantity"], 0)
        self.assertAlmostEqual(
            report["average_execution_price"], 99.6
        )
        self.assertTrue(self.book.validate_order_book())

    def test_order_history_after_full_fill(self):
        self.book.add_limit_sell(100, 5, "T1")

        report = self.book.add_limit_buy(100, 5, "T2")

        order_id = report["order_id"]
        order = self.book.order_history[order_id]

        self.assertEqual(order.status, "FILLED")
        self.assertEqual(order.original_quantity, 5)
        self.assertEqual(order.filled_quantity, 5)
        self.assertEqual(order.quantity, 0)
        self.assertNotIn(order_id, self.book.order_map)

    def test_cancellation(self):
        report = self.book.add_limit_buy(99, 5, "T1")
        order_id = report["order_id"]

        self.assertFalse(self.book.cancel_order(order_id, "T2"))
        self.assertTrue(self.book.cancel_order(order_id, "T1"))

        self.assertEqual(
            self.book.order_history[order_id].status, "CANCELED"
        )
        self.assertNotIn(order_id, self.book.order_map)
        self.assertTrue(self.book.validate_order_book())

    def test_fifo_priority(self):
     self.book.add_limit_sell(100, 2, "T1")
     self.book.add_limit_sell(100, 3, "T2")

     report = self.book.market_buy("T3", 4)

     self.assertEqual(report["filled_quantity"], 4)

    # T1 should be completely filled
     self.assertEqual(
        self.book.order_history[1].status, "FILLED"
    )

    # T2 should have 1 unit remaining
     self.assertEqual(
        self.book.order_history[2].quantity, 1
    )

     self.assertTrue(self.book.validate_order_book())

    def test_price_priority(self):
     self.book.add_limit_sell(105, 2, "T1")
     self.book.add_limit_sell(102, 3, "T2")
     self.book.add_limit_sell(103, 2, "T3")

     report = self.book.market_buy("T4", 3)

     self.assertEqual(report["filled_quantity"], 3)

     self.assertEqual(
        self.book.order_history[2].status, "FILLED"
    )

     self.assertEqual(
        self.book.order_history[1].quantity, 2
    )

     self.assertEqual(
        self.book.order_history[3].quantity, 2
    )

     self.assertTrue(self.book.validate_order_book())

    def test_valid_tick_size(self):
     book = OrderBook(tick_size=0.05, lot_size=10)

     report = book.add_limit_buy(100.05, 20, "T1")

     assert report["status"] == "RESTING"


    def test_invalid_tick_size(self):
     book = OrderBook(tick_size=0.05, lot_size=10)

     try:
        book.add_limit_buy(100.03, 20, "T1")
        assert False, "Invalid price should be rejected"
     except ValueError:
        pass


    def test_valid_lot_size(self):
     book = OrderBook(tick_size=0.05, lot_size=10)

     report = book.add_limit_buy(100.00, 30, "T1")

     assert report["status"] == "RESTING"


    def test_invalid_lot_size(self):
     book = OrderBook(tick_size=0.05, lot_size=10)

     try:
        book.add_limit_buy(100.00, 25, "T1")
        assert False, "Invalid quantity should be rejected"
     except ValueError:
        pass


    def test_market_order_lot_size(self):
     book = OrderBook(tick_size=0.05, lot_size=10)

     try:
        book.market_buy("T1", 15)
        assert False, "Invalid market quantity should be rejected"
     except ValueError:
        pass

    def test_market_maker_accounting_through_matching(self):
     from OrderBook import MarketMaker

     mm = MarketMaker("MM")
     self.book.traders["MM"] = mm

    # MM places a sell order at 100
     self.book.add_limit_sell(100, 10, "MM")

    # External trader buys 10 units
     report = self.book.add_limit_buy(100, 10, "T1")

     self.assertEqual(report["status"], "FILLED")
     self.assertEqual(mm.inventory, -10)
     self.assertEqual(mm.cash, 1000)
     self.assertEqual(mm.avg_cost, 100)
     self.assertEqual(mm.realized_pnl, 0)

    # External trader sells 10 units back to MM at 90
 # External trader places a sell order at 90
     self.book.add_limit_sell(90, 10, "T1")

# MM buys back 10 units at 90
     report = self.book.add_limit_buy(90, 10, "MM")

     self.assertEqual(report["status"], "FILLED")
     self.assertEqual(mm.inventory, 0)
     self.assertEqual(mm.cash, 100)
     self.assertEqual(mm.realized_pnl, 100)

     self.assertTrue(self.book.validate_order_book())


    def test_market_maker_inventory_quote_sizing(self):
     from OrderBook import MarketMaker

     mm = MarketMaker("MM")
     self.book.traders["MM"] = mm

    # Test at zero inventory
     mm.inventory = 0
     buy_capacity = mm.max_inventory - mm.inventory
     sell_capacity = mm.max_inventory + mm.inventory

     self.assertEqual(buy_capacity, 20)
     self.assertEqual(sell_capacity, 20)

    # Test at maximum long inventory
     mm.inventory = 20
     buy_capacity = mm.max_inventory - mm.inventory
     sell_capacity = mm.max_inventory + mm.inventory

     self.assertEqual(buy_capacity, 0)
     self.assertEqual(sell_capacity, 40)

    # Test at maximum short inventory
     mm.inventory = -20
     buy_capacity = mm.max_inventory - mm.inventory
     sell_capacity = mm.max_inventory + mm.inventory

     self.assertEqual(buy_capacity, 40)
     self.assertEqual(sell_capacity, 0)

    print("Market maker inventory quote sizing passed!")


    def test_market_maker_actual_quote_quantities(self):
     from OrderBook import MarketMaker

     book = OrderBook(tick_size=0.05, lot_size=10)
     mm = MarketMaker("MM")
     book.traders["MM"] = mm

    # Provide external liquidity to establish a mid-price
     book.add_limit_buy(98, 10, "T1")
     book.add_limit_sell(102, 10, "T2")

    # Start with inventory of +10
     mm.inventory = 10

    # Generate market-making quotes
     mm.step(book, current_time=0, terminal_time=100)

    # Inspect actual outstanding MM orders
     buy_quantity = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "BUY"
    )

     sell_quantity = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "SELL"
    )

     self.assertLessEqual(buy_quantity, 10)
     self.assertLessEqual(sell_quantity, 30)

     self.assertTrue(book.validate_order_book())

     print("Actual market-maker quote quantities passed!")


    def test_market_maker_inventory_boundaries(self):
     from OrderBook import MarketMaker

     book = OrderBook(tick_size=0.05, lot_size=10)
     mm = MarketMaker("MM")
     book.traders["MM"] = mm

    # External liquidity
     book.add_limit_buy(98, 10, "T1")
     book.add_limit_sell(102, 10, "T2")

    # Test maximum long inventory
     mm.inventory = 20
     mm.step(book, current_time=0, terminal_time=100)

     buy_quantity = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "BUY"
    )

     sell_quantity = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "SELL"
    )

     self.assertEqual(buy_quantity, 0)
     self.assertLessEqual(sell_quantity, 40)

    # Test maximum short inventory
     mm.inventory = -20
     mm.step(book, current_time=1, terminal_time=100)

     buy_quantity = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "BUY"
    )

     sell_quantity = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "SELL"
    )

     self.assertLessEqual(buy_quantity, 40)
     self.assertEqual(sell_quantity, 0)
 
     self.assertTrue(book.validate_order_book())

     print("Market maker inventory boundary tests passed!")


    def test_market_maker_inventory_after_execution(self):
     from OrderBook import MarketMaker

     book = OrderBook(tick_size=0.05, lot_size=10)
     mm = MarketMaker("MM")
     book.traders["MM"] = mm

    # External market
     book.add_limit_buy(98, 10, "T1")
     book.add_limit_sell(102, 10, "T2")

    # Start at inventory +10
     mm.inventory = 10

    # Generate quotes
     mm.step(book, current_time=0, terminal_time=100)

    # Find the actual MM buy order
     buy_orders = [
        order for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "BUY"
    ]

     self.assertTrue(buy_orders)

     buy_order = buy_orders[0]

    # An external trader sells into the MM's bid
     report = book.add_limit_sell(
        buy_order.price,
        10,
        "T3"
    )

     self.assertEqual(report["filled_quantity"], 10)
     self.assertEqual(mm.inventory, 20)
     self.assertLessEqual(abs(mm.inventory), mm.max_inventory)

     self.assertTrue(book.validate_order_book())

    print("Market maker execution inventory test passed!")


    def test_market_maker_short_inventory_after_execution(self):
     from OrderBook import MarketMaker
 
     book = OrderBook(tick_size=0.05, lot_size=10)
     mm = MarketMaker("MM")
     book.traders["MM"] = mm

    # External market
     book.add_limit_buy(98, 10, "T1")
     book.add_limit_sell(102, 10, "T2")

    # Start at inventory -10
     mm.inventory = -10

    # Generate quotes
     mm.step(book, current_time=0, terminal_time=100)

    # Find the actual MM sell order
     sell_orders = [
        order for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "SELL"
    ]

     self.assertTrue(sell_orders)

     sell_order = sell_orders[0]

    # An external trader buys into the MM's ask
     report = book.add_limit_buy(
        sell_order.price,
        10,
        "T3"
    )

     self.assertEqual(report["filled_quantity"], 10)
     self.assertEqual(mm.inventory, -20)
     self.assertLessEqual(abs(mm.inventory), mm.max_inventory)

     self.assertTrue(book.validate_order_book())

     print("Market maker short-side execution test passed!")


    def test_market_maker_both_sides_execution(self):
     from OrderBook import MarketMaker

     book = OrderBook(tick_size=0.05, lot_size=10)
     mm = MarketMaker("MM")
     book.traders["MM"] = mm

    # External liquidity
     book.add_limit_buy(98, 10, "T1")
     book.add_limit_sell(102, 10, "T2")

    # Start at zero inventory
     mm.step(book, current_time=0, terminal_time=100)

     buy_orders = [
        order for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "BUY"
    ]

     sell_orders = [
        order for order in book.order_map.values()
        if order.trader_id == "MM" and order.side == "SELL"
    ]

     self.assertTrue(buy_orders)
     self.assertTrue(sell_orders)

     buy_price = buy_orders[0].price
     sell_price = sell_orders[0].price

    # Execute the MM bid
     book.add_limit_sell(buy_price, 10, "T3")
     self.assertEqual(mm.inventory, 10)

    # Execute the MM ask
     book.add_limit_buy(sell_price, 10, "T4")
     self.assertEqual(mm.inventory, 0)
 
     self.assertLessEqual(abs(mm.inventory), mm.max_inventory)
     self.assertTrue(book.validate_order_book())

     print("Both-side market maker execution test passed!")


    def test_excluding_market_maker_preserves_external_depth(self):
        self.book.add_limit_buy(99, 10, "T1")
        self.book.add_limit_buy(98, 20, "MM")
        self.book.add_limit_sell(101, 10, "T2")
        self.book.add_limit_sell(102, 20, "MM")

        original_bid_depth = self.book.get_bid_depth()
        original_ask_depth = self.book.get_ask_depth()

        self.assertEqual(
            self.book.get_bid_depth(exclude_trader="MM")[0]["quantity"],
            10
        )
        self.assertEqual(
            self.book.get_ask_depth(exclude_trader="MM")[0]["quantity"],
            10
        )

        self.assertEqual(self.book.mid_price(exclude_trader="MM"), 100)
        self.assertEqual(self.book.spread(exclude_trader="MM"), 2)

        self.assertEqual(self.book.get_bid_depth(), original_bid_depth)
        self.assertEqual(self.book.get_ask_depth(), original_ask_depth)
        self.assertTrue(self.book.validate_order_book())


    def test_market_maker_stale_quote_inventory_safety(self):
     from OrderBook import MarketMaker

    # Test both possible execution sequences
     for first_side in ("BUY", "SELL"):
        book = OrderBook(tick_size=0.05, lot_size=10)
        mm = MarketMaker("MM")
        book.traders["MM"] = mm

        book.add_limit_buy(98, 10, "T1")
        book.add_limit_sell(102, 10, "T2")

        # Start with inventory +10
        mm.inventory = 10
        mm.step(book, current_time=0, terminal_time=100)

        buy_orders = [
            o for o in book.order_map.values()
            if o.trader_id == "MM" and o.side == "BUY"
        ]

        sell_orders = [
            o for o in book.order_map.values()
            if o.trader_id == "MM" and o.side == "SELL"
        ]

        self.assertTrue(buy_orders)
        self.assertTrue(sell_orders)

        buy_order = buy_orders[0]
        sell_order = sell_orders[0]

        if first_side == "BUY":
            # Buy 10 first: inventory +10 -> +20
            book.add_limit_sell(buy_order.price, 10, "T3")
            self.assertEqual(mm.inventory, 20)

            # Execute the previously resting sell quote
            book.add_limit_buy(sell_order.price, 30, "T4")

        else:
            # Sell 30 first: inventory +10 -> -20
            book.add_limit_buy(sell_order.price, 30, "T3")
            self.assertEqual(mm.inventory, -20)

            # Execute the previously resting buy quote
            book.add_limit_sell(buy_order.price, 10, "T4")

        self.assertEqual(mm.inventory, -10)
        self.assertLessEqual(abs(mm.inventory), mm.max_inventory)
        self.assertTrue(book.validate_order_book())

    print("Stale quote inventory safety tests passed!")


if __name__ == "__main__":
    unittest.main()

