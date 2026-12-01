
import random


class NoiseTrader:

    def __init__(self, trader_id):
        self.trader_id = trader_id
        self.inventory = 0
        self.cash = 0

    def step(self, book):

        quantity = random.randint(1, 5) * int(book.lot_size)

        if random.random() < 0.5:
            print(
                f"{self.trader_id} submits market BUY "
                f"for {quantity} units"
            )
            report = book.market_buy(self.trader_id, quantity)

        else:
            print(
                f"{self.trader_id} submits market SELL "
                f"for {quantity} units"
            )
            report = book.market_sell(self.trader_id, quantity)

        return report
