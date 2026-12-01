
import unittest

from OrderBook import OrderBook
from OrderBook import MarketMaker


class TestMarketMaker(unittest.TestCase):

    def setUp(self):
        self.book = OrderBook(tick_size=0.25, lot_size=10)
        self.mm = MarketMaker("MM")

        # Provide reference prices for volatility estimation
        self.book.reference_price_history = [
            100, 101, 100, 102, 101,
            100, 101, 102, 101, 100
        ]

        # External bid and ask
        self.book.add_limit_buy(98, 10, "T1")
        self.book.add_limit_sell(102, 10, "T2")

    def get_mm_orders(self):
        return [
            order for order in self.book.order_map.values()
            if order.trader_id == "MM"
        ]

    def test_inventory_limits(self):
        expected = {
            -20: (40, 0),
            -10: (30, 10),
            0: (20, 20),
            10: (10, 30),
            20: (0, 40)
        }

        for inventory, (expected_buy, expected_sell) in expected.items():
            with self.subTest(inventory=inventory):
                self.book = OrderBook(tick_size=0.25, lot_size=10)
                self.book.reference_price_history = [100, 101, 100, 102, 101]
                self.book.add_limit_buy(98, 10, "T1")
                self.book.add_limit_sell(102, 10, "T2")

                self.mm = MarketMaker("MM")
                self.mm.inventory = inventory

                self.mm.step(self.book, 1, 100)

                orders = self.get_mm_orders()

                actual_buy = sum(
                    o.quantity for o in orders if o.side == "BUY"
                )
                actual_sell = sum(
                    o.quantity for o in orders if o.side == "SELL"
                )

                self.assertEqual(actual_buy, expected_buy)
                self.assertEqual(actual_sell, expected_sell)

    def test_outstanding_orders_counted(self):
        self.mm.inventory = 10

        # Existing MM buy order of 10
        self.book.add_limit_buy(97, 10, "MM")

        self.mm.step(self.book, 1, 100)

        orders = self.get_mm_orders()

        buy_quantity = sum(
            o.quantity for o in orders if o.side == "BUY"
        )

        sell_quantity = sum(
            o.quantity for o in orders if o.side == "SELL"
        )

        self.assertEqual(buy_quantity, 10)
        self.assertEqual(sell_quantity, 30)

    def test_quotes_do_not_cross_external_market(self):
        self.mm.step(self.book, 1, 100)

        orders = self.get_mm_orders()

        for order in orders:
            if order.side == "BUY":
                self.assertLess(order.price, 102)

            elif order.side == "SELL":
                self.assertGreater(order.price, 98)

    def test_reservation_price_direction(self):
        self.mm.inventory = 10
        self.mm.step(self.book, 1, 100)

        positive_inventory_orders = self.get_mm_orders()
        positive_bid = next(
            o.price for o in positive_inventory_orders
            if o.side == "BUY"
        )

        self.book = OrderBook(tick_size=0.25, lot_size=10)
        self.book.reference_price_history = [
            100, 101, 100, 102, 101,
            100, 101, 102, 101, 100
        ]
        self.book.add_limit_buy(98, 10, "T1")
        self.book.add_limit_sell(102, 10, "T2")

        self.mm = MarketMaker("MM")
        self.mm.inventory = -10
        self.mm.step(self.book, 1, 100)

        negative_inventory_orders = self.get_mm_orders()
        negative_bid = next(
            o.price for o in negative_inventory_orders
            if o.side == "BUY"
        )

        self.assertLess(positive_bid, negative_bid)

    def test_previous_quotes_cancelled(self):
        self.mm.step(self.book, 1, 100)

        first_order_ids = {
            order.order_id for order in self.get_mm_orders()
        }

        self.mm.step(self.book, 2, 100)

        second_orders = self.get_mm_orders()
        second_order_ids = {
            order.order_id for order in second_orders
        }

        self.assertTrue(first_order_ids.isdisjoint(second_order_ids))


    def test_inventory_after_partial_execution(self):
    # Start with zero inventory
     self.mm.inventory = 0
     self.book.traders[self.mm.trader_id] = self.mm

    # Place initial market-maker quotes
     self.mm.step(self.book, 1, 100)

    # Confirm initial buy quote is 20 units
     self.assertEqual(
        self.book.order_map[self.mm.buy_order_id].quantity,
        20
    )

    # External trader sells 10 units into MM's bid
     report = self.book.market_sell("T3", 10)

     self.assertEqual(report["filled_quantity"], 10)

    # Check market-maker inventory
     self.assertEqual(self.mm.inventory, 10)

    # Recalculate quotes
     self.mm.step(self.book, 2, 100)

    # Check outstanding MM buy and sell quantities
     orders = self.get_mm_orders()

     buy_quantity = sum(
        order.quantity for order in orders
        if order.side == "BUY"
    )

     sell_quantity = sum(
        order.quantity for order in orders
        if order.side == "SELL"
    )

     self.assertLessEqual(
        self.mm.inventory + buy_quantity,
        self.mm.max_inventory
    )

     self.assertGreaterEqual(
        self.mm.inventory - sell_quantity,
        -self.mm.max_inventory
    )

if __name__ == "__main__":
    unittest.main()
