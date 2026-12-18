
import random


class NoiseTrader:

    def __init__(self, trader_id, personality="random",seed = 42):
        self.trader_id = trader_id
        self.inventory = 0
        self.cash = 0
        self.active_orders = []
        self.personality = personality
        self.rng = random.Random(seed)

    def cancel_random_order(self, book, selection_draw=None):
     if not self.active_orders:
        return False
     if selection_draw is not None:
        index = min(int(selection_draw * len(self.active_orders)),len(self.active_orders) - 1)
        order_id = self.active_orders[index]
     else:
      order_id = self.rng.choice(self.active_orders)
     success = book.cancel_order(order_id, self.trader_id)
     if success:
        print(f"{self.trader_id} cancels order {order_id}")
        self.active_orders.remove(order_id)
     return success

    def reprice_random_order(self, book, selection_draw=None):

     if not self.active_orders:
        return False

     if selection_draw is not None:
        index = min(int(selection_draw * len(self.active_orders)),len(self.active_orders) - 1)
        order_id = self.active_orders[index]
     else:
      order_id = self.rng.choice(self.active_orders)

     order = book.order_map.get(order_id)

     if order is None:
        self.active_orders.remove(order_id)
        return False

     side = order.side
     quantity = order.quantity

     success = book.cancel_order(order_id, self.trader_id)

     if not success:
        return False

     self.active_orders.remove(order_id)

     best_bid = book.best_bid()
     best_ask = book.best_ask()
     tick_size = float(book.tick_size)

     if side == "BUY":

        if best_bid is not None:
            price = float(best_bid) + tick_size
        elif best_ask is not None:
            price = float(best_ask) - tick_size
        else:
            price = float(book.reference_price_history[-1]) - tick_size

        price = round(round(price / tick_size) * tick_size, 8)

        report = book.add_limit_buy(
            price, quantity, self.trader_id
        )

     else:

        if best_ask is not None:
            price = float(best_ask) - tick_size
        elif best_bid is not None:
            price = float(best_bid) + tick_size
        else:
            price = float(book.reference_price_history[-1]) + tick_size

        price = round(round(price / tick_size) * tick_size, 8)

        report = book.add_limit_sell(
            price, quantity, self.trader_id
        )

     new_order_id = report["order_id"]

     if new_order_id in book.order_map:
        self.active_orders.append(new_order_id)

     print(
        f"{self.trader_id} reprices {side}: "
        f"{quantity} @ {price}"
    )

     return True

    def get_passive_price(self, book, side):
     best_bid = book.best_bid()
     best_ask = book.best_ask()

     tick_size = float(book.tick_size)
     reference_price = float(book.reference_price_history[-1])

     if side == "BUY":
        if best_bid is not None:
            price = float(best_bid) - 2 * tick_size
        else:
            price = reference_price - 2 * tick_size

     else:
        if best_ask is not None:
            price = float(best_ask) + 2 * tick_size
        else:
            price = reference_price + 2 * tick_size

     price = round(round(price / tick_size) * tick_size, 8)

     return price

    def get_aggressive_price(self, book, side):
     best_bid = book.best_bid()
     best_ask = book.best_ask()

     tick_size = float(book.tick_size)
     reference_price = float(book.reference_price_history[-1])

     if side == "BUY":
        if best_ask is not None:
            price = float(best_ask) - tick_size
        else:
            price = reference_price

     else:
        if best_bid is not None:
            price = float(best_bid) + tick_size
        else:
            price = reference_price

     price = round(round(price / tick_size) * tick_size, 8)

     return price
    
    def step(self, book, event=None):
     self.last_action = None
     
     self.clean_active_orders(book)

     if self.active_orders:
      if event is not None:
       probability = event["maintenance_draw"]
       selection_draw = event["maintenance_order_draw"]

      else:
       probability = self.rng.random()
       selection_draw = (event["maintenance_order_draw"] if event is not None else None)

      if probability < 0.1:
        self.reprice_random_order(book, selection_draw)

      elif probability < 0.3:
        self.cancel_random_order(book, selection_draw)

     if event is not None:
        quantity = event["quantity"]
        action = event["action"]
     else:
      quantity = self.rng.randint(1, 5) * int(book.lot_size)

      action = self.rng.choice([
        "MARKET_BUY",
        "MARKET_SELL",
        "LIMIT_BUY",
        "LIMIT_SELL"
    ])
     self.last_action = action
     print("Noise trader action:", action)

     if action == "MARKET_BUY":

        print(f"{self.trader_id} submits MARKET BUY for {quantity}")
        report = book.market_buy(self.trader_id, quantity)

     elif action == "MARKET_SELL":

        print(f"{self.trader_id} submits MARKET SELL for {quantity}")
        report = book.market_sell(self.trader_id, quantity)

     else:

        best_bid = book.best_bid()
        best_ask = book.best_ask()

        tick_size = float(book.tick_size)

        if action == "LIMIT_BUY":

         if self.personality == "passive":
          price = self.get_passive_price(book, "BUY")

         elif self.personality == "aggressive":
            price = self.get_aggressive_price(book, "BUY")

         else:
          if best_bid is not None:
            price = float(best_bid)
          elif best_ask is not None:
            price = float(best_ask) - tick_size
          else:
            price = float(book.reference_price_history[-1]) - tick_size

         price = round(round(price / tick_size) * tick_size, 8)

         print(
        f"{self.trader_id} submits LIMIT BUY "
        f"{quantity} @ {price}"
    )
         report = book.add_limit_buy(
                price, quantity, self.trader_id
            )
         order_id = report["order_id"]

         if order_id in book.order_map:
             self.active_orders.append(order_id)

        else:

         if self.personality == "passive":
            price = self.get_passive_price(book, "SELL")

         elif self.personality == "aggressive":
            price = self.get_aggressive_price(book, "SELL")

         else:
          if best_ask is not None:
            price = float(best_ask)
          elif best_bid is not None:
            price = float(best_bid) + tick_size
          else:
            price = float(book.reference_price_history[-1]) + tick_size

         price = round(round(price / tick_size) * tick_size, 8)

         print(
        f"{self.trader_id} submits LIMIT SELL "
        f"{quantity} @ {price}"
    )
         report = book.add_limit_sell(
                price, quantity, self.trader_id
            )
         order_id = report["order_id"]
         if order_id in book.order_map:
             self.active_orders.append(order_id)

     return report

    def clean_active_orders(self, book):

     self.active_orders = [
        order_id
        for order_id in self.active_orders
        if order_id in book.order_map
    ]