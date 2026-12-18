import random


class InformedTrader:

    def __init__(self, trader_id, threshold=0.5,max_inventory=100):
        self.trader_id = trader_id
        self.inventory = 0
        self.cash = 0
        self.threshold = threshold
        self.max_inventory = max_inventory

    def get_order_quantity(self, book, difference):
     lot_size = int(book.lot_size)
     edge = abs(difference)

     if edge < 2:
        lots = 1
     elif edge < 5:
        lots = 2
     else:
        lots = 3

     return lots * lot_size

    def step(self, book, fair_value):
        self.last_action = None

        mid_price = book.mid_price()
        if mid_price is None:
            return None
        print("IT1 DEBUG | Mid:", mid_price,
      "| Fair:", fair_value,
      "| Inventory:", self.inventory)
        difference = fair_value - float(mid_price)
        # Close an existing position when the trading signal reverses
        if self.inventory > 0 and difference < -self.threshold:
         quantity = min(self.inventory, 3 * int(book.lot_size))
         print(f"{self.trader_id} reducing LONG position by selling {quantity}")
         self.last_action = "MARKET_SELL"
         return book.market_sell(self.trader_id, quantity)

        elif self.inventory < 0 and difference > self.threshold:
         quantity = min(abs(self.inventory), 3 * int(book.lot_size))
         print(f"{self.trader_id} reducing SHORT position by buying {quantity}")
         self.last_action = "MARKET_BUY"
         return book.market_buy(self.trader_id, quantity)
        if (difference > self.threshold and self.inventory < self.max_inventory):
            lot_size = int(book.lot_size)
            capacity = self.max_inventory - self.inventory
            quantity = min(self.get_order_quantity(book, difference), capacity)
            quantity = (quantity // lot_size) * lot_size
            if quantity == 0:
              return None
            print(f"{self.trader_id} believes asset is undervalued. "  f"Submitting MARKET BUY for {quantity}" )
            self.last_action = "MARKET_BUY"
            return book.market_buy(self.trader_id, quantity)

        elif (difference < -self.threshold and self.inventory > -self.max_inventory):

            lot_size = int(book.lot_size)
            capacity = self.inventory + self.max_inventory
            quantity = min(self.get_order_quantity(book, difference), capacity)
            quantity = (quantity // lot_size) * lot_size
            if quantity == 0:
             return None
            print(  f"{self.trader_id} believes asset is overvalued. "  f"Submitting MARKET SELL for {quantity}" )
            self.last_action = "MARKET_SELL"
            return book.market_sell(self.trader_id, quantity)

        elif difference > self.threshold:
         print("IT1: BUY signal, but maximum inventory reached.")

        elif difference < -self.threshold:
         print("IT1: SELL signal, but minimum inventory reached.")

        return None