class FixedSpreadMarketMaker:

    def __init__(self, trader_id):
        self.trader_id = trader_id

        self.inventory = 0
        self.cash = 0

        self.buy_order_id = None
        self.sell_order_id = None

        self.realized_pnl = 0
        self.avg_cost = 0

        self.max_inventory = 20

        self.spread = 2.0
        self.quote_quantity = 50

    def step(self, book):

    # Cancel previous market-maker quotes
     if self.buy_order_id is not None:
        book.cancel_order(self.buy_order_id, self.trader_id)

     if self.sell_order_id is not None:
        book.cancel_order(self.sell_order_id, self.trader_id)

     self.buy_order_id = None
     self.sell_order_id = None

    # Get external market prices
     best_bid = book.best_bid_excluding(self.trader_id)
     best_ask = book.best_ask_excluding(self.trader_id)

     if best_bid is not None and best_ask is not None:
        mid = (best_bid + best_ask) / 2

     elif best_bid is not None:
        mid = best_bid

     elif best_ask is not None:
        mid = best_ask

     else:
        mid = book.reference_price_history[-1]

    # Calculate fixed-spread quotes
     buy_price = mid - self.spread / 2
     sell_price = mid + self.spread / 2

    # Normalize prices to tick size
     tick_size = float(book.tick_size)

     buy_price = round(round(buy_price / tick_size) * tick_size, 8)
     sell_price = round(round(sell_price / tick_size) * tick_size, 8)

    # Prevent crossing the external market
     if best_ask is not None:
        buy_price = min(buy_price, best_ask - tick_size)

     if best_bid is not None:
        sell_price = max(sell_price, best_bid + tick_size)

     buy_price = round(round(buy_price / tick_size) * tick_size, 8)
     sell_price = round(round(sell_price / tick_size) * tick_size, 8)

    # Calculate outstanding orders
     outstanding_buy = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == self.trader_id
        and order.side == "BUY"
    )

     outstanding_sell = sum(
        order.quantity
        for order in book.order_map.values()
        if order.trader_id == self.trader_id
        and order.side == "SELL"
    )

    # Enforce inventory limits
     buy_capacity = (
        self.max_inventory - self.inventory - outstanding_buy
    )

     sell_capacity = (
        self.max_inventory + self.inventory - outstanding_sell
    )

     lot_size = int(book.lot_size)

     buy_quantity = max(
        0, min(self.quote_quantity, buy_capacity // lot_size * lot_size)
    )

     sell_quantity = max(
        0, min(self.quote_quantity, sell_capacity // lot_size * lot_size)
    )

    # Place quotes
     if buy_quantity > 0:
        report = book.add_limit_buy(
            buy_price, buy_quantity, self.trader_id
        )
        self.buy_order_id = report["order_id"]

     if sell_quantity > 0:
        report = book.add_limit_sell(
            sell_price, sell_quantity, self.trader_id
        )
        self.sell_order_id = report["order_id"]

     print(
        f"Fixed MM | Inventory: {self.inventory} "
        f"| Mid: {mid} "
        f"| Bid: {buy_price if buy_quantity > 0 else 'OFF'} "
        f"| Ask: {sell_price if sell_quantity > 0 else 'OFF'}"
    )

    def unrealized_pnl(self, market_price):
      return (market_price - self.avg_cost) * self.inventory