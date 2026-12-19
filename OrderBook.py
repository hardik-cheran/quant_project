from decimal import Decimal, InvalidOperation
from NoiseTrader import NoiseTrader
from InformedTrader import InformedTrader
from FixedSpreadMarketMaker import FixedSpreadMarketMaker
import math
import random
import heapq
from collections import deque
from statistics import variance
import matplotlib.pyplot as plt
import numpy as np
from volatility_models import (
    rolling_volatility,
    ewma_volatility,
    GARCH11Model
)

def prediction_horizon_reached(prediction_time, current_time, horizon=10):
    """
    Predictions are made before the current step's price update.
    Therefore, the current step counts as the first future update.
    """
    future_updates = current_time - prediction_time + 1
    return future_updates >= horizon

random.seed(42)  #for reproducibility
class RandomTrader:
    def __init__(self, trader_id, seed=42):
        self.trader_id = trader_id
        self.rng = random.Random(seed)

    def step(self, book):
        r = self.rng.random()
        mid = book.mid_price()
        if mid is None:
            mid = 100
        tick_size = float(book.tick_size)
        lot_size = int(book.lot_size)

        raw_price = self.rng.gauss(mid, 2)

        price = round(raw_price / tick_size) * tick_size

# Avoid floating-point artifacts for common decimal ticks
        price = round(price, 8)

        quantity = self.rng.randint(1, 10) * lot_size

        if r < 0.35:
            action = "limit_buy"
        elif r < 0.7:
            action = "limit_sell"
        elif r < 0.80:
            action = "market_buy"
        elif r < 0.90:
            action = "market_sell"
        else :
            action = "cancel_order:"

        if action == "limit_buy":
            book.add_limit_buy(price,quantity,self.trader_id)

        elif action == "limit_sell":
            book.add_limit_sell(price,quantity, self.trader_id)

        elif action == "market_buy":
            book.market_buy(self.trader_id, quantity)

        elif action == "market_sell":
            book.market_sell(self.trader_id, quantity)
        else:
            if book.order_map:
                order_id = self.rng.choice(list(book.order_map.keys()))
                book.cancel_order(order_id,self.trader_id)

class Order:
    def __init__(self, order_id, trader_id,side, price, quantity):
        self.order_id = order_id
        self.trader_id = trader_id
        self.side = side
        self.price = price
        self.quantity = quantity
        self.status = "NEW"
        self.filled_quantity = 0
        self.original_quantity = quantity


    def __repr__(self):
        return f"Order(id={self.order_id}, trader={self.trader_id}, qty={self.quantity})"


class OrderBook:
    def __init__(self,tick_size=1,lot_size=1):
        self.tick_size = Decimal(str(tick_size))
        self.lot_size = lot_size

        if self.tick_size<=0:
             raise ValueError("Tick size must be positive")
        if not isinstance(lot_size, int) or isinstance(lot_size, bool):
             raise ValueError("Lot size must be positive")
        if lot_size <= 0:
          raise ValueError("Lot size must be positive")
        self.bids = {}
        self.asks = {}
        self.bid_heap = []
        self.ask_heap = []
        self.next_order_id = 1
        self.trade_history = []
        self.traders = {}
        self.order_map = {}
        self.order_history = {}
        self.reference_price_history = []

    def validate_price(self, price):
     try:
        price = Decimal(str(price))
     except (InvalidOperation, ValueError):
        raise ValueError("Invalid price")

     if price <= 0:
        raise ValueError("Price must be positive")

     ticks = price / self.tick_size

     if ticks != ticks.to_integral_value():
        raise ValueError(
            f"Price {price} is not a multiple of "
            f"tick size {self.tick_size}"
        )

     return True


    def validate_quantity(self, quantity):
     if not isinstance(quantity, int) or isinstance(quantity, bool):
        raise ValueError("Quantity must be an integer")

     if quantity <= 0:
        raise ValueError("Quantity must be positive")

     if quantity % self.lot_size != 0:
        raise ValueError(
            f"Quantity {quantity} must be a multiple "
            f"of lot size {self.lot_size}"
        )

     return True

    def validate_order_book(self):

     active_orders = {}

    # Collect all active buy orders
     for price, orders in self.bids.items():
        for order in orders:

            assert order.side == "BUY"
            assert order.price == price
            assert order.quantity > 0
            assert order.status in ("RESTING", "PARTIALLY_FILLED")

            active_orders[order.order_id] = order

    # Collect all active sell orders
     for price, orders in self.asks.items():
        for order in orders:

            assert order.side == "SELL"
            assert order.price == price
            assert order.quantity > 0
            assert order.status in ("RESTING", "PARTIALLY_FILLED")

            active_orders[order.order_id] = order

    # Check active order map
     assert set(active_orders.keys()) == set(self.order_map.keys())

     for order_id, order in self.order_map.items():

        assert order_id == order.order_id
        assert order_id in self.order_history
        assert self.order_history[order_id] is order

    # Check order history
     for order_id, order in self.order_history.items():

        assert order_id == order.order_id
        assert order.original_quantity == (
            order.filled_quantity + order.quantity
        )

        assert order.quantity >= 0
        assert order.filled_quantity >= 0

        if order.status == "FILLED":
            assert order.quantity == 0

    # Check that the book is not crossed
     best_bid = self.best_bid()
     best_ask = self.best_ask()

     if best_bid is not None and best_ask is not None:
        assert best_bid < best_ask, (
            f"Crossed book: best bid {best_bid}, "
            f"best ask {best_ask}"
        )

     return True


    def add_limit_buy(self, price, quantity, trader_id, verbose=False):

     self.validate_price(price)
     self.validate_quantity(quantity)


     requested_quantity = quantity
     filled_quantity = 0
     total_value = 0

    # 1. Create the incoming order immediately
     order = Order(
        self.next_order_id,
        trader_id,
        "BUY",
        price,
        quantity
    )

     order_id = order.order_id
     self.next_order_id += 1

    # Every submitted order is recorded, even if fully filled
     self.order_history[order_id] = order

    # 2. Match against the ask book
     while order.quantity > 0 and self.asks:

        best_ask = self.best_ask()

        if best_ask is None or best_ask > price:
            break

        oldest_order = self.asks[best_ask][0]

        # Self-trade prevention
        if oldest_order.trader_id == trader_id:
            simulation_log(verbose, "Self-trade prevention: incoming buy order canceled")

            order.status = "CANCELED"

            average_price = (
                total_value / filled_quantity
                if filled_quantity > 0 else 0
            )

            return {
                "requested_quantity": requested_quantity,
                "filled_quantity": filled_quantity,
                "remaining_quantity": order.quantity,
                "average_execution_price": average_price,
                "order_id": order_id,
                "status": "CANCELED"
            }

        # 3. Execute the trade
        traded_quantity = min(
            order.quantity,
            oldest_order.quantity
        )

        simulation_log(verbose, f"TRADE: {traded_quantity} @ {best_ask}")

        self.record_trade(
            best_ask,
            traded_quantity,
            trader_id,
            oldest_order.trader_id
        )

        # Update incoming order
        order.quantity -= traded_quantity
        order.filled_quantity += traded_quantity

        # Update resting order
        oldest_order.quantity -= traded_quantity
        oldest_order.filled_quantity += traded_quantity

        filled_quantity += traded_quantity
        total_value += traded_quantity * best_ask

        # Update resting order status
        if oldest_order.quantity == 0:
            oldest_order.status = "FILLED"
        else:
            oldest_order.status = "PARTIALLY_FILLED"

        # 4. Remove fully filled resting orders
        if oldest_order.quantity == 0:

            filled_order = self.asks[best_ask].popleft()

            del self.order_map[filled_order.order_id]

            if not self.asks[best_ask]:
                del self.asks[best_ask]

    # 5. Add remaining quantity to the book
     if order.quantity > 0:

        if order.filled_quantity > 0:
            order.status = "PARTIALLY_FILLED"
        else:
            order.status = "RESTING"

        self.order_map[order_id] = order

        if price not in self.bids:
            self.bids[price] = deque()
            heapq.heappush(self.bid_heap, -price)

        self.bids[price].append(order)

     else:
        order.status = "FILLED"

    # 6. Calculate execution report
     average_price = (
        total_value / filled_quantity
        if filled_quantity > 0 else 0
    )

     return {
        "requested_quantity": requested_quantity,
        "filled_quantity": filled_quantity,
        "remaining_quantity": order.quantity,
        "average_execution_price": average_price,
        "order_id": order_id,
        "status": order.status
    }


    def add_limit_sell(self, price, quantity, trader_id, verbose=False):

     self.validate_price(price)
     self.validate_quantity(quantity)

     requested_quantity = quantity
     filled_quantity = 0
     total_value = 0

    # 1. Create the incoming order before matching
     order = Order(
        self.next_order_id,
        trader_id,
        "SELL",
        price,
        quantity
    )

     order_id = order.order_id
     self.next_order_id += 1

    # Record every submitted order
     self.order_history[order_id] = order

    # 2. Match against the bid book
     while order.quantity > 0 and self.bids:

        best_bid = self.best_bid()

        if best_bid is None or best_bid < price:
            break

        oldest_order = self.bids[best_bid][0]

        # Self-trade prevention
        if oldest_order.trader_id == trader_id:
            simulation_log(verbose, "Self-trade prevention: incoming sell order canceled")

            order.status = "CANCELED"

            average_price = (
                total_value / filled_quantity
                if filled_quantity > 0 else 0
            )

            return {
                "requested_quantity": requested_quantity,
                "filled_quantity": filled_quantity,
                "remaining_quantity": order.quantity,
                "average_execution_price": average_price,
                "order_id": order_id,
                "status": "CANCELED"
            }

        # 3. Execute the trade
        traded_quantity = min(
            order.quantity,
            oldest_order.quantity
        )

        simulation_log(verbose, f"TRADE: {traded_quantity} @ {best_bid}")

        self.record_trade(
            best_bid,
            traded_quantity,
            oldest_order.trader_id,
            trader_id
        )

        # Update incoming order
        order.quantity -= traded_quantity
        order.filled_quantity += traded_quantity

        # Update resting order
        oldest_order.quantity -= traded_quantity
        oldest_order.filled_quantity += traded_quantity

        filled_quantity += traded_quantity
        total_value += traded_quantity * best_bid

        # Update resting order status
        if oldest_order.quantity == 0:
            oldest_order.status = "FILLED"
        else:
            oldest_order.status = "PARTIALLY_FILLED"

        # 4. Remove fully filled resting orders
        if oldest_order.quantity == 0:

            filled_order = self.bids[best_bid].popleft()

            del self.order_map[filled_order.order_id]

            if not self.bids[best_bid]:
                del self.bids[best_bid]

    # 5. Add remaining quantity to the ask book
     if order.quantity > 0:

        if order.filled_quantity > 0:
            order.status = "PARTIALLY_FILLED"
        else:
            order.status = "RESTING"

        self.order_map[order_id] = order

        if price not in self.asks:
            self.asks[price] = deque()
            heapq.heappush(self.ask_heap, price)

        self.asks[price].append(order)

     else:
        order.status = "FILLED"

    # 6. Execution report
     average_price = (
        total_value / filled_quantity
        if filled_quantity > 0 else 0
    )

     return {
        "requested_quantity": requested_quantity,
        "filled_quantity": filled_quantity,
        "remaining_quantity": order.quantity,
        "average_execution_price": average_price,
        "order_id": order_id,
        "status": order.status
    }


    def market_buy(self, trader_id, quantity):
     self.validate_quantity(quantity)

     requested_quantity = quantity
     filled_quantity = 0
     total_value = 0
     executions = []

     while quantity > 0:
        best_price = self.best_ask()

        if best_price is None:
            break

        best_ask_order = self.asks[best_price][0]

        # Prevent self-trading
        if best_ask_order.trader_id == trader_id:
            break

        traded_quantity = min(quantity, best_ask_order.quantity)
        execution_price = best_ask_order.price

        # Record individual execution details
        executions.append({
            "order_id": best_ask_order.order_id,
            "trader_id": best_ask_order.trader_id,
            "price": execution_price,
            "quantity": traded_quantity
        })

        # Update quantities
        best_ask_order.quantity -= traded_quantity
        best_ask_order.filled_quantity += traded_quantity
        quantity -= traded_quantity

        if best_ask_order.quantity == 0:
            best_ask_order.status = "FILLED"
        else:
            best_ask_order.status = "PARTIALLY_FILLED"

        # Record execution
        self.record_trade(
            execution_price,
            traded_quantity,
            trader_id,
            best_ask_order.trader_id
        )

        filled_quantity += traded_quantity
        total_value += traded_quantity * execution_price

        # Remove completely filled order
        if best_ask_order.quantity == 0:
            self.asks[best_price].popleft()
            del self.order_map[best_ask_order.order_id]

            if not self.asks[best_price]:
                del self.asks[best_price]

     unfilled_quantity = requested_quantity - filled_quantity

     average_price = (
        total_value / filled_quantity
        if filled_quantity > 0 else 0
    )

     return {
        "requested_quantity": requested_quantity,
        "filled_quantity": filled_quantity,
        "unfilled_quantity": unfilled_quantity,
        "average_execution_price": average_price,
        "executions": executions
    }



    def market_sell(self, trader_id, quantity):
     self.validate_quantity(quantity)

     requested_quantity = quantity
     filled_quantity = 0
     total_value = 0
     executions = []

     while quantity > 0:
        best_price = self.best_bid()

        if best_price is None:
            break

        best_bid_order = self.bids[best_price][0]

        # Prevent self-trading
        if best_bid_order.trader_id == trader_id:
            break

        traded_quantity = min(quantity, best_bid_order.quantity)
        execution_price = best_bid_order.price

        # Record individual execution details
        executions.append({
            "order_id": best_bid_order.order_id,
            "trader_id": best_bid_order.trader_id,
            "price": execution_price,
            "quantity": traded_quantity
        })

        # Update quantities
        best_bid_order.quantity -= traded_quantity
        best_bid_order.filled_quantity += traded_quantity
        quantity -= traded_quantity

        if best_bid_order.quantity == 0:
            best_bid_order.status = "FILLED"
        else:
            best_bid_order.status = "PARTIALLY_FILLED"

        # Record execution
        self.record_trade(
            execution_price,
            traded_quantity,
            best_bid_order.trader_id,
            trader_id
        )

        filled_quantity += traded_quantity
        total_value += traded_quantity * execution_price

        # Remove completely filled order
        if best_bid_order.quantity == 0:
            self.bids[best_price].popleft()
            del self.order_map[best_bid_order.order_id]

            if not self.bids[best_price]:
                del self.bids[best_price]

     unfilled_quantity = requested_quantity - filled_quantity

     average_price = (
        total_value / filled_quantity
        if filled_quantity > 0 else 0
    )

     return {
        "requested_quantity": requested_quantity,
        "filled_quantity": filled_quantity,
        "unfilled_quantity": unfilled_quantity,
        "average_execution_price": average_price,
        "executions": executions
    }



    def cancel_order(self, order_id, trader_id):
     order = self.order_map.get(order_id)

     if order is None:
        return False

    # Check ownership
     if order.trader_id != trader_id:
        return False

    # Remove order from the order book
     book_side = self.bids if order.side == "BUY" else self.asks

     if order.price in book_side:
        book_side[order.price].remove(order)

        if not book_side[order.price]:
            del book_side[order.price]

     order.status = "CANCELED"
     del self.order_map[order_id]

     return True

    def record_trade(self, price, quantity, buyer_id, seller_id):

     self.trade_history.append({
        "price": price,
        "quantity": quantity,
        "buyer": buyer_id,
        "seller": seller_id
    })

     buyer = self.traders.get(buyer_id)
     seller = self.traders.get(seller_id)

     if buyer is not None:

        if hasattr(buyer, "avg_cost") and hasattr(buyer, "realized_pnl"):
         self.apply_fill(buyer, quantity, price)

        elif hasattr(buyer, "inventory"):
            buyer.inventory += quantity

        if hasattr(buyer, "cash"):
            buyer.cash -= price * quantity

     if seller is not None:

        if hasattr(seller, "avg_cost") and hasattr(seller, "realized_pnl"):
         self.apply_fill(seller, -quantity, price)

        elif hasattr(seller, "inventory"):
            seller.inventory -= quantity

        if hasattr(seller, "cash"):
            seller.cash += price * quantity

    def apply_fill(self, mm, signed_qty, price):
     old_inv = mm.inventory
     new_inv = old_inv + signed_qty

    # Same direction: increase existing position
     if old_inv == 0 or (old_inv > 0) == (signed_qty > 0):
        total_cost = (
            mm.avg_cost * abs(old_inv)
            + price * abs(signed_qty)
        )

        mm.avg_cost = (
            total_cost / abs(new_inv)
            if new_inv != 0 else 0
        )

    # Opposite direction: close existing position
     else:
        closing_qty = min(abs(old_inv), abs(signed_qty))

        mm.realized_pnl += (
            (price - mm.avg_cost)
            * closing_qty
            * (1 if old_inv > 0 else -1)
        )

        remaining = abs(signed_qty) - closing_qty

        if remaining > 0:
            # Position reversed: new position starts at execution price
            mm.avg_cost = price
        elif new_inv == 0:
            mm.avg_cost = 0

     mm.inventory = new_inv


    def best_bid(self):
        while self.bid_heap:
            price = -self.bid_heap[0]
            if price in self.bids:
                return price
            heapq.heappop(self.bid_heap)
        return None

    def best_ask(self):
        while self.ask_heap:
            price = self.ask_heap[0]
            if price in self.asks:
                return price
            heapq.heappop(self.ask_heap)
        return None

    def best_bid_excluding(self, trader_id):
     prices = [
        price
        for price, orders in self.bids.items()
        if any(order.trader_id != trader_id for order in orders)
    ]

     return max(prices) if prices else None


    def best_ask_excluding(self, trader_id):
     prices = [
        price
        for price, orders in self.asks.items()
        if any(order.trader_id != trader_id for order in orders)
    ]

     return min(prices) if prices else None


    def mid_price(self, exclude_trader=None):
        best_bid = (
            self.best_bid_excluding(exclude_trader)
            if exclude_trader is not None
            else self.best_bid()
        )
        best_ask = (
            self.best_ask_excluding(exclude_trader)
            if exclude_trader is not None
            else self.best_ask()
        )

        if best_bid is not None and best_ask is not None:
            return (best_bid + best_ask) / 2
        return None

    def spread(self, exclude_trader=None):
        best_bid = (
            self.best_bid_excluding(exclude_trader)
            if exclude_trader is not None
            else self.best_bid()
        )
        best_ask = (
            self.best_ask_excluding(exclude_trader)
            if exclude_trader is not None
            else self.best_ask()
        )

        if best_bid is not None and best_ask is not None:
            return best_ask - best_bid
        return None

    def get_bid_depth(self, exclude_trader=None):
        bid_depth = []
        cumulative_quantity = 0

        for price in sorted(self.bids.keys(), reverse=True):
            quantity = sum(
                order.quantity
                for order in self.bids[price]
                if order.trader_id != exclude_trader
            )
            if quantity == 0:
                continue

            cumulative_quantity += quantity
            bid_depth.append({
                "price": price,
                "quantity": quantity,
                "cumulative_quantity": cumulative_quantity
            })

        return bid_depth

    def get_ask_depth(self, exclude_trader=None):
        ask_depth = []
        cumulative_quantity = 0

        for price in sorted(self.asks.keys()):
            quantity = sum(
                order.quantity
                for order in self.asks[price]
                if order.trader_id != exclude_trader
            )
            if quantity == 0:
                continue

            cumulative_quantity += quantity
            ask_depth.append({
                "price": price,
                "quantity": quantity,
                "cumulative_quantity": cumulative_quantity
            })

        return ask_depth

    def get_market_depth(self, exclude_trader=None):
        return {
            "bids": self.get_bid_depth(exclude_trader),
            "asks": self.get_ask_depth(exclude_trader)
        }

    def get_order_book_imbalance(self, exclude_trader=None):
        bid_quantity = sum(
            level["quantity"]
            for level in self.get_bid_depth(exclude_trader)
        )
        ask_quantity = sum(
            level["quantity"]
            for level in self.get_ask_depth(exclude_trader)
        )

        total_quantity = bid_quantity + ask_quantity

        if total_quantity == 0:
            return 0

        return (bid_quantity - ask_quantity) / total_quantity

    def estimate_sigma(self):

     prices = self.reference_price_history[-21:]

     if len(prices) < 3:
        return 0.01

     returns = []

     for i in range(1, len(prices)):

        previous_price = prices[i - 1]
        current_price = prices[i]

        if previous_price <= 0:
            continue

        price_return = (
            current_price - previous_price
        ) / previous_price

        returns.append(price_return)

     if len(returns) < 2:
        return 0.01

     mean_return = sum(returns) / len(returns)

     variance = sum(
        (r - mean_return) ** 2
        for r in returns
    ) / (len(returns) - 1)

     return variance ** 0.5


class MarketMaker:
    def __init__(self,trader_id,):
        self.trader_id = trader_id
        self.inventory = 0
        self.cash = 0
        self.buy_order_id = None
        self.sell_order_id = None
        self.realized_pnl = 0
        self.avg_cost = 0
        self.max_inventory = 20
        self.gamma = 0.1
        self.k = 1.5
        self.volatility_method = "EWMA"
        self.volatility_window = 20
        self.ewma_decay = 0.94

    def unrealized_pnl(self,mid_price):
        if self.inventory == 0:
         return 0
        return self.inventory * (mid_price - self.avg_cost)

    def estimate_volatility(self, book):

    # Retrieve historical reference prices
     prices = np.asarray(
        book.reference_price_history,
        dtype=float
    )

    # Need sufficient historical observations
     if len(prices) < self.volatility_window + 1:
        return book.estimate_sigma()

    # Calculate simple returns
     returns = np.diff(prices) / prices[:-1]

     method = self.volatility_method.upper()

     if method == "ROLLING":

        forecasts = rolling_volatility(
            returns,
            window=self.volatility_window
        )

        return float(forecasts[-1])

     elif method == "EWMA":

        forecasts = ewma_volatility(
            returns,
            decay=self.ewma_decay,
            window=self.volatility_window
        )

        return float(forecasts[-1])

     elif method == "GARCH":

        if len(returns) < 30:
            return book.estimate_sigma()

        model = GARCH11Model()
        model.fit(returns)

        return float(model.forecast_volatility())

     else:
        raise ValueError(
            f"Unknown volatility method: {self.volatility_method}"
        )


    def step(self, book, current_time, terminal_time, verbose=False):

     if terminal_time <= 0:
        raise ValueError("terminal_time must be positive")

    # Cancel previous market-maker quotes
     if self.buy_order_id is not None:
        book.cancel_order(self.buy_order_id, self.trader_id)

     if self.sell_order_id is not None:
        book.cancel_order(self.sell_order_id, self.trader_id)

     self.buy_order_id = None
     self.sell_order_id = None

    # Get external market prices (excluding our own quotes)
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

    # Avellaneda-Stoikov parameters
     gamma = self.gamma
     k = self.k

    # Estimate volatility
     sigma_pct = self.estimate_volatility(book)
     sigma = sigma_pct * mid

    # Remaining time
     tau = max(terminal_time - current_time, 0)/terminal_time

    # A-S reservation price
     r = mid - self.inventory * gamma * sigma**2 * tau

    # A-S optimal total spread
     spread = (
        gamma * sigma**2 * tau
        + (2 / gamma) * math.log(1 + gamma / k)
    )

    # Calculate bid and ask prices around reservation price
     tick_size = float(book.tick_size)

     raw_buy_price = r - spread / 2
     raw_sell_price = r + spread / 2

     buy_price = round(raw_buy_price / tick_size) * tick_size
     sell_price = round(raw_sell_price / tick_size) * tick_size

     buy_price = round(buy_price, 8)
     sell_price = round(sell_price, 8)

     buy_price = round(round(buy_price / tick_size) * tick_size, 8)
     sell_price = round(round(sell_price / tick_size) * tick_size, 8)


     if best_ask is not None:
      buy_price = min(buy_price, best_ask - tick_size)

     if best_bid is not None:
      sell_price = max(sell_price, best_bid + tick_size)

     # Final tick-size normalization
     buy_price = round(round(buy_price / tick_size) * tick_size, 8)
     sell_price = round(round(sell_price / tick_size) * tick_size, 8)
    # Calculate outstanding market-maker orders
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
        self.max_inventory
        - self.inventory
        - outstanding_buy
    )

     sell_capacity = (
        self.max_inventory
        + self.inventory
        - outstanding_sell
    )

     lot_size = int(book.lot_size)
     quote_lots = 5

     buy_lots = max(0, int(buy_capacity // lot_size))
     sell_lots = max(0, int(sell_capacity // lot_size))

     buy_quantity = int(min(quote_lots, buy_lots) * lot_size)
     sell_quantity = int(min(quote_lots, sell_lots) * lot_size)

     # Place market-maker quotes
     if buy_quantity > 0:
        buy_report = book.add_limit_buy(
        buy_price, buy_quantity, self.trader_id, verbose=verbose
)
        self.buy_order_id = buy_report["order_id"]

     if sell_quantity > 0:
        sell_report = book.add_limit_sell(
            sell_price, sell_quantity, self.trader_id, verbose=verbose
        )
        self.sell_order_id = sell_report["order_id"]

     simulation_log(
        verbose,
        f"Time: {current_time}",
        f"Inventory: {self.inventory}",
        f"Mid: {mid}",
        f"Reservation price: {r:.4f}",
        f"Spread: {spread:.4f}",
        f"Tau: {tau}",
        f"Bid={buy_price if buy_quantity > 0 else 'OFF'}",
        f"Ask={sell_price if sell_quantity > 0 else 'OFF'}"
    )

def update_market_price(current_price, net_order_flow, market_rng = None, noise = None):
    impact_factor = 0.02
    movement = impact_factor * net_order_flow
    if noise is None:
        noise = market_rng.choice([-0.5, 0, 0.5])

    new_price = current_price + movement + noise
    tick_size = 0.05
    new_price = round(new_price / tick_size) * tick_size

    return new_price

def update_fair_value(fair_value, market_rng=None, change = None):
    if change is None:
        change = market_rng.choice([-0.5, 0, 0.5])
    return fair_value + change

def calculate_net_order_flow(reports):
    net_flow = 0
    for trader_id, report, action in reports:
        if report is None:
            continue
        filled = report["filled_quantity"]
        if action in ("MARKET_BUY","LIMIT_BUY"):
            net_flow += filled
        elif action in ("MARKET_SELL","LIMIT_SELL"):
            net_flow -= filled

    return net_flow

def simulation_log(verbose, *args, **kwargs):
    if verbose:
        print(*args, **kwargs)

def run_fixed_spread_simulation(scenario, plot = True, verbose = False):

    simulation_log(verbose, "\nStarting Fixed-Spread Market-Making Simulation\n")

    # Create a fresh order book
    book = OrderBook(tick_size=0.05, lot_size=10)

    # Create fixed-spread market maker
    fixed_mm = FixedSpreadMarketMaker("FIXED_MM")
    book.traders["FIXED_MM"] = fixed_mm

    # Create noise traders
    noise_traders = [
        NoiseTrader("NT1", "passive",seed=101),
        NoiseTrader("NT2", "aggressive",seed=102),
        NoiseTrader("NT3", "random",seed=103),
        NoiseTrader("NT4", "random",seed=104)
    ]

    for trader in noise_traders:
        book.traders[trader.trader_id] = trader

    # Create informed trader
    informed_trader = InformedTrader("IT1", threshold=0.5)
    book.traders[informed_trader.trader_id] = informed_trader

    # Initial external liquidity
    book.add_limit_buy(98, 10, "T1")
    book.add_limit_sell(102, 10, "T2")

    # Initialize simulation variables
    history = []
    # Price prediction tracking
    from predict_price import predict_price_direction
    previous_net_order_flow = 0
    pending_predictions = []
    evaluated_predictions = []
    predictions_by_time = {}
    external_bid_id = None
    external_ask_id = None

    market_price = 100
    fair_value = 100.0

    book.reference_price_history.append(market_price)

    # Initial market-maker quotes
    fixed_mm.step(book)

    # Simulate 100 trading periods
    for t in range(1, 101):

     simulation_log(verbose, f"\n========== TIME STEP {t} ==========")
     simulation_log(verbose, "Reference market price:", market_price)
    # Update fundamental fair value
     event = scenario[t-1]
     fair_value = update_fair_value(fair_value, change=event["fair_value_change"])
     simulation_log(verbose, "Fundamental fair value:", fair_value)
    # Cancel previous external quotes
     if external_bid_id is not None:
        book.cancel_order(external_bid_id, "T1")
     if external_ask_id is not None:
        book.cancel_order(external_ask_id, "T2")
    # Add fresh external liquidity
     tick_size = 0.05

     bid_price = round(
        round((market_price - 2) / tick_size) * tick_size, 8
    )

     ask_price = round(
        round((market_price + 2) / tick_size) * tick_size, 8
    )
     external_quantity = 10 * event["liquidity_multiplier"]
     bid_report = book.add_limit_buy(bid_price, external_quantity, "T1")
     ask_report = book.add_limit_sell(ask_price, external_quantity, "T2")

     external_bid_id = bid_report["order_id"]
     external_ask_id = ask_report["order_id"]

    # Select a random noise trader
     trader = noise_traders[event["trader_index"]]

     report = trader.step(book,event)

    # Informed trader acts
     it_report = informed_trader.step(book, fair_value)

    # Calculate net order flow
     reports = [
        (trader.trader_id, report, trader.last_action),
        (informed_trader.trader_id, it_report,
         informed_trader.last_action)
    ]

     net_order_flow = calculate_net_order_flow(reports)
     previous_net_order_flow = net_order_flow

     market_price = update_market_price(
        market_price, net_order_flow, noise=event["market_noise"]
    )

     book.reference_price_history.append(market_price)

     simulation_log(verbose, "Net order flow:", net_order_flow)
     simulation_log(verbose, "Updated reference market price:", market_price)

    # Update fixed-spread market maker
     fixed_mm.step(book)

    # Calculate external midpoint
     external_bid = book.best_bid_excluding("FIXED_MM")
     external_ask = book.best_ask_excluding("FIXED_MM")

     if external_bid is not None and external_ask is not None:
        mid = (external_bid + external_ask) / 2
     elif external_bid is not None:
        mid = external_bid
     elif external_ask is not None:
        mid = external_ask
     else:
        mid = None

    # Calculate P&L
     mark_price = mid if mid is not None else market_price

     unrealized = fixed_mm.unrealized_pnl(mark_price)

     total_pnl = fixed_mm.realized_pnl + unrealized

     history.append({
        "time": t,
        "inventory": fixed_mm.inventory,
        "cash": fixed_mm.cash,
        "mid_price": mid,
        "realized_pnl": fixed_mm.realized_pnl,
        "unrealized_pnl": unrealized,
        "total_pnl": total_pnl,
        "reference_price": market_price
    })

     simulation_log(verbose, "Fixed MM P&L:", total_pnl)

     # Extract P&L history
    pnl_values = [item["total_pnl"] for item in history]

# Calculate maximum drawdown
    peak = pnl_values[0]
    max_drawdown = 0

    for pnl in pnl_values:
      peak = max(peak, pnl)
      drawdown = peak - pnl
      max_drawdown = max(max_drawdown, drawdown)

# Print summary
    simulation_log(verbose, "\n========== FIXED-SPREAD SIMULATION SUMMARY ==========")

    simulation_log(verbose, "Final P&L:", pnl_values[-1])

    simulation_log(verbose, "Maximum inventory:", max(abs(item["inventory"]) for item in history))

    simulation_log(verbose, "Minimum P&L:", min(pnl_values))
    simulation_log(verbose, "Maximum P&L:", max(pnl_values))
    simulation_log(verbose, "Maximum P&L Drawdown:", max_drawdown)
    return {"final_pnl": pnl_values[-1],"max_inventory": max(abs(item["inventory"]) for item in history),"min_pnl": min(pnl_values),"max_pnl": max(pnl_values), "max_drawdown": max_drawdown, "history": history}

def run_avellaneda_stoikov_simulation(scenario, gamma=0.1, k=1.5, max_inventory=20, plot = True,volatility_method="ROLLING", verbose=False):

    simulation_log(verbose, "\nStarting Avellaneda-Stoikov Market-Making Simulation\n")

    book = OrderBook(tick_size=0.05, lot_size=10)

    mm = MarketMaker("MM")
    book.traders["MM"] = mm
    mm.gamma = gamma
    mm.k = k
    mm.max_inventory = max_inventory
    mm.volatility_method = volatility_method.upper()
    # Create noise traders
    noise_traders = [NoiseTrader("NT1", "passive",seed=101),NoiseTrader("NT2","aggressive",seed=102),NoiseTrader("NT3","random",seed=103),NoiseTrader("NT4","random",seed=104)]


# Register noise traders
    for trader in noise_traders:
     book.traders[trader.trader_id] = trader

    informed_trader = InformedTrader("IT1", threshold=0.5)
    book.traders[informed_trader.trader_id] = informed_trader
    # External liquidity providers
    book.add_limit_buy(98, 10, "T1")
    book.add_limit_sell(102, 10, "T2")
    history = []
    from predict_price import predict_price_direction
    previous_net_order_flow = 0
    pending_predictions = []
    evaluated_predictions = []
    predictions_by_time = {}
    external_bid_id = None
    external_ask_id = None

    simulation_log(verbose, "\nStarting market-making simulation\n")
    market_price = 100
    fair_value = 100.0
    book.reference_price_history.append(market_price)


    # Initial quotes
    mm.step(book, current_time=0, terminal_time=100, verbose=verbose)

    # Simulate 100 trading periods
    for t in range(1, 101):
        start_trade_index = len(book.trade_history)
        simulation_log(verbose, f"\n========== TIME STEP {t} ==========")

        simulation_log(verbose, "Reference market price:", market_price)
        event = scenario[t-1]
        fair_value = update_fair_value(fair_value, change = event["fair_value_change"])
        simulation_log(verbose, "Fundamental fair value:", fair_value)
        # Cancel previous external quotes
        if external_bid_id is not None:
         book.cancel_order(external_bid_id, "T1")

        if external_ask_id is not None:
         book.cancel_order(external_ask_id, "T2")

# Add fresh external quotes around the new market price
        tick_size = 0.05
        bid_price = round(round((market_price - 2) / tick_size) * tick_size, 8)
        ask_price = round(round((market_price + 2) / tick_size) * tick_size, 8)
        external_quantity = 10 * event["liquidity_multiplier"]
        bid_report = book.add_limit_buy(bid_price, external_quantity, "T1")
        ask_report = book.add_limit_sell(ask_price, external_quantity, "T2")

        external_bid_id = bid_report["order_id"]
        external_ask_id = ask_report["order_id"]

        # Predict price direction before this step's trading
        # Predict price direction before this step's trading
        if (
    len(book.reference_price_history) >= 11
    and book.mid_price(exclude_trader=mm.trader_id) is not None
):
         prediction = predict_price_direction(
    book,
    previous_net_order_flow=previous_net_order_flow,
    exclude_trader=mm.trader_id
)

         prediction_record = {
        "prediction_time": t,
        "base_price": float(book.reference_price_history[-1]),
        "direction": prediction["direction"],
        "probability_up": prediction["probability_up"],
        "probability_down": prediction["probability_down"],
        "confidence": prediction["confidence"]
    }

         pending_predictions.append(prediction_record)
         predictions_by_time[t] = prediction_record

         simulation_log(verbose, f"ML Prediction: {prediction['direction']} | "
                                f"UP: {prediction['probability_up']:.2%} | "
                                f"DOWN: {prediction['probability_down']:.2%}")

        # Alternate between external buying and selling
        # Select a random noise trader
        trader = noise_traders[event["trader_index"]]

# Submit a random market order
        report = trader.step(book,event)
        it_report = informed_trader.step(book, fair_value)
        if it_report is not None:
         simulation_log(verbose, "IT1 execution:", it_report)
         simulation_log(verbose, "IT1 inventory:", informed_trader.inventory)

        simulation_log(verbose, "Execution:", report)

        reports = [ (trader.trader_id, report, trader.last_action),   (informed_trader.trader_id, it_report, informed_trader.last_action)]
        net_order_flow = calculate_net_order_flow(reports)
        market_price = update_market_price(market_price, net_order_flow, noise = event["market_noise"])
        book.reference_price_history.append(market_price)
        simulation_log(verbose, "Net order flow:", net_order_flow)
        simulation_log(verbose, "Updated reference market price:", market_price)
        # Evaluate predictions after 10 simulation steps
        for record in pending_predictions[:]:
         if prediction_horizon_reached(record["prediction_time"], t, 10):
          actual_price = float(market_price)
          base_price = record["base_price"]

          if actual_price > base_price:
             actual_direction = "UP"
          elif actual_price < base_price:
             actual_direction = "DOWN"
          else:
             pending_predictions.remove(record)
             continue

          record["actual_direction"] = actual_direction
          record["actual_price"] = actual_price
          record["correct"] = (
            record["direction"] == actual_direction
        )

          evaluated_predictions.append(record)
          pending_predictions.remove(record)


        # Update market maker quotes
        mm.step(book, current_time=t, terminal_time=100, verbose=verbose)

        # Current market state

        external_bid = book.best_bid_excluding("MM")
        external_ask = book.best_ask_excluding("MM")

        if external_bid is not None and external_ask is not None:
         mid = (external_bid + external_ask) / 2
        elif external_bid is not None:
         mid = external_bid
        elif external_ask is not None:
         mid = external_ask
        else:
         mid = None

        mark_price = mid if mid is not None else market_price
        unrealized = mm.unrealized_pnl(mark_price)
        total_pnl = mm.realized_pnl + unrealized
        history.append({
    "time": t,
    "inventory": mm.inventory,
    "cash": mm.cash,
    "mid_price": mid,
    "realized_pnl": mm.realized_pnl,
    "unrealized_pnl": unrealized,
    "total_pnl": total_pnl, "reference_price": market_price,
})

        simulation_log(verbose, "External Mid:", mid)
        simulation_log(verbose, "Realized P&L:", mm.realized_pnl)
        simulation_log(verbose, "Unrealized P&L:", unrealized)
        simulation_log(verbose, "Total P&L:", total_pnl)


        simulation_log(verbose, "Best bid:", book.best_bid())
        simulation_log(verbose, "Best ask:", book.best_ask())
        simulation_log(verbose, "Inventory:", mm.inventory)
        simulation_log(verbose, "Cash:", mm.cash)
        simulation_log(verbose, "Realized P&L:", mm.realized_pnl)
        simulation_log(verbose, "Unrealized P&L:", mm.unrealized_pnl(mark_price))


    simulation_log(verbose, "\n========== SIMULATION SUMMARY ==========")

    simulation_log(verbose, "Final P&L:", history[-1]["total_pnl"])
    simulation_log(verbose, "Maximum inventory:", max(abs(x["inventory"]) for x in history))
    simulation_log(verbose, "Minimum P&L:", min(x["total_pnl"] for x in history))
    simulation_log(verbose, "Maximum P&L:", max(x["total_pnl"] for x in history))

    simulation_log(verbose, "\n========== PRICE AND INVENTORY HISTORY ==========")

    for row in history:
     simulation_log(verbose,
        "Time:", row["time"],
        "Price:", row["reference_price"],
        "Inventory:", row["inventory"],
        "P&L:", row["total_pnl"]
    )

         # Calculate maximum drawdown
    pnl_values = [row["total_pnl"] for row in history]
    peak = pnl_values[0]
    max_drawdown = 0

    for pnl in pnl_values:
       peak = max(peak, pnl)
       drawdown = peak - pnl
       max_drawdown = max(max_drawdown, drawdown)

    simulation_log(verbose, "Maximum P&L Drawdown:", round(max_drawdown, 2))

    # Plot reference market price
    if plot:
     times = [row["time"] for row in history]
     prices = [row["reference_price"] for row in history]
     plt.figure(figsize=(12, 5))
     plt.plot(times, prices)
     plt.title("Reference Market Price Over Time")
     plt.xlabel("Time Step")
     plt.ylabel("Market Price")
     plt.grid(True)
     plt.show()

    # Plot market maker inventory
     inventories = [row["inventory"] for row in history]

     plt.figure(figsize=(12, 5))
     plt.plot(times, inventories)
     plt.title("Market Maker Inventory Over Time")
     plt.xlabel("Time Step")
     plt.ylabel("Inventory")
     plt.grid(True)
     plt.show()

    # Plot market maker total P&L


     plt.figure(figsize=(12, 5))
     plt.plot(times, pnl_values)
     plt.title("Market Maker Total P&L Over Time")
     plt.xlabel("Time Step")
     plt.ylabel("Total P&L")
     plt.grid(True)
     plt.show()

    # Plot realized and unrealized P&L
     realized = [row["realized_pnl"] for row in history]
     unrealized = [row["unrealized_pnl"] for row in history]

     plt.figure(figsize=(12, 5))
     plt.plot(times, realized, label="Realized P&L")
     plt.plot(times, unrealized, label="Unrealized P&L")

     plt.title("Realized vs Unrealized P&L")
     plt.xlabel("Time Step")
     plt.ylabel("P&L")
     plt.legend()
     plt.grid(True)
     plt.show()

    prediction_accuracy = (
    sum(item["correct"] for item in evaluated_predictions)
    / len(evaluated_predictions) * 100
    if evaluated_predictions else None
)

    return {
    "final_pnl": pnl_values[-1],
    "max_inventory": max(abs(item["inventory"]) for item in history),
    "min_pnl": min(pnl_values),
    "max_pnl": max(pnl_values),
    "max_drawdown": max_drawdown,
    "history": history,
    "predictions": list(predictions_by_time.values()),
    "evaluated_predictions": evaluated_predictions,
    "prediction_accuracy": prediction_accuracy
}

def generate_shared_scenario(seed=42, volatility = 0.5, liquidity_multiplier=1):

    rng = random.Random(seed)

    scenario = []

    for t in range(1, 101):

        event = {
            "fair_value_change": rng.choice([-volatility, 0, volatility]),
            "market_noise": rng.choice([-volatility, 0, volatility]),
            "trader_index": rng.randrange(4),
            "maintenance_draw": rng.random(),
            "maintenance_order_draw": rng.random(),
            "quantity": rng.randint(1, 5) * 10,
            "liquidity_multiplier" : liquidity_multiplier,
            "action": rng.choice([
                "MARKET_BUY",
                "MARKET_SELL",
                "LIMIT_BUY",
                "LIMIT_SELL"
            ])
        }

        scenario.append(event)

    return scenario

def run_strategy_comparison(
    gamma=0.1,
    k=1.5,
    max_inventory=20,
    volatility=0.5,
    liquidity_multiplier=1,
    volatility_method="ROLLING",
    seed=42
):
    print("\n========== MARKETLAB STRATEGY COMPARISON ==========")
    scenario = generate_shared_scenario(
    seed=seed,
    volatility=volatility,
    liquidity_multiplier=liquidity_multiplier
)
    print("\nRunning Avellaneda-Stoikov Strategy...")
    as_results = run_avellaneda_stoikov_simulation(scenario, gamma=gamma, k=k, max_inventory=max_inventory, plot=False, volatility_method=volatility_method)
    print("\nRunning Fixed-Spread Strategy...")
    fixed_results = run_fixed_spread_simulation(scenario, plot = False)
    return {"Avellaneda-Stoikov": as_results, "Fixed-Spread": fixed_results}

def run_market_conditions_experiment(gamma=0.1, k=1.5, max_inventory=20, volatility_method="ROLLING"):
    results = {}

    conditions = [
        {"volatility": 0.2, "liquidity_multiplier": 1},
        {"volatility": 0.5, "liquidity_multiplier": 1},
        {"volatility": 1.0, "liquidity_multiplier": 1},
        {"volatility": 0.5, "liquidity_multiplier": 3},
        {"volatility": 0.5, "liquidity_multiplier": 5},
    ]

    for condition in conditions:

        volatility = condition["volatility"]
        liquidity = condition["liquidity_multiplier"]

        comparison = run_strategy_comparison(
            gamma=gamma,
            k=k,
            max_inventory=max_inventory,
            volatility=volatility,
            liquidity_multiplier=liquidity, volatility_method=volatility_method
        )

        results[f"Volatility={volatility}, Liquidity={liquidity}"] = comparison

    return results


def run_multi_seed_experiment(
    seeds,
    k_values=(0.75, 0.95, 1.15, 1.35, 1.5, 1.75, 2.0),
    gamma=0.1,
    max_inventory=20,
    volatility=0.5,
    liquidity_multiplier=1,
    volatility_method="ROLLING"
):
    import pandas as pd

    rows = []

    for seed in seeds:
        for k_value in k_values:
            comparison = run_strategy_comparison(
                gamma=gamma,
                k=k_value,
                max_inventory=max_inventory,
                volatility=volatility,
                liquidity_multiplier=liquidity_multiplier,
                volatility_method=volatility_method,
                seed=seed
            )

            as_result = comparison["Avellaneda-Stoikov"]
            fixed_result = comparison["Fixed-Spread"]

            rows.append({
                "seed": seed,
                "k": k_value,
                "as_pnl": as_result["final_pnl"],
                "as_drawdown": as_result["max_drawdown"],
                "as_max_inventory": as_result["max_inventory"],
                "fixed_pnl": fixed_result["final_pnl"],
                "fixed_drawdown": fixed_result["max_drawdown"],
                "fixed_max_inventory": fixed_result["max_inventory"]
            })

    return pd.DataFrame(rows)


def calibrate_and_evaluate_market_maker():
    import contextlib
    import io

    train_seeds = range(0, 50)
    validation_seeds = range(50, 75)
    test_seeds = range(75, 100)

    k_values = (0.75, 0.95, 1.15, 1.35, 1.5, 1.75, 2.0)

    print("\nRunning training-seed calibration...")

    with contextlib.redirect_stdout(io.StringIO()):
        train_results = run_multi_seed_experiment(
            seeds=train_seeds,
            k_values=k_values
        )

    calibration = (
        train_results.groupby("k")["as_pnl"]
        .agg(["mean", "std"])
        .sort_values("mean", ascending=False)
    )

    best_k = float(calibration.index[0])

    print("\nTraining calibration results:")
    print(calibration)
    print(f"\nSelected k: {best_k}")

    print("\nEvaluating on validation seeds...")

    with contextlib.redirect_stdout(io.StringIO()):
        validation_results = run_multi_seed_experiment(
            seeds=validation_seeds,
            k_values=(best_k,)
        )

    print("\nEvaluating on unseen test seeds...")

    with contextlib.redirect_stdout(io.StringIO()):
        test_results = run_multi_seed_experiment(
            seeds=test_seeds,
            k_values=(best_k,)
        )

            # Compare all strategies using the selected k only
    selected_train = train_results[
    train_results["k"] == best_k
].copy()

    datasets = [
    ("TRAINING", selected_train),
    ("VALIDATION", validation_results),
    ("UNSEEN TEST", test_results)
]

    print("\n========== RISK-ADJUSTED COMPARISON ==========")

    for name, results in datasets:
        as_mean = results["as_pnl"].mean()
        as_std = results["as_pnl"].std()
        fixed_mean = results["fixed_pnl"].mean()
        fixed_std = results["fixed_pnl"].std()

        as_ratio = as_mean / as_std if as_std > 0 else float("nan")
        fixed_ratio = (
        fixed_mean / fixed_std
        if fixed_std > 0 else float("nan")
    )

        paired_wins = (
        results["as_pnl"] > results["fixed_pnl"]
    ).sum()

        print(f"\n{name}")
        print(f"A-S mean P&L: {as_mean:.2f}")
        print(f"Fixed mean P&L: {fixed_mean:.2f}")
        print(f"A-S P&L/std ratio: {as_ratio:.3f}")
        print(f"Fixed P&L/std ratio: {fixed_ratio:.3f}")
        print(
        f"A-S beats fixed spread: "
        f"{paired_wins}/{len(results)} seeds "
        f"({100 * paired_wins / len(results):.1f}%)"
    )
        print(
        f"Mean paired P&L advantage: "
        f"{(results['as_pnl'] - results['fixed_pnl']).mean():.2f}"
    )

    for name, results in [
        ("VALIDATION", validation_results),
        ("UNSEEN TEST", test_results)
    ]:
        print(f"\n========== {name} RESULTS ==========")

        print(
            results[
                ["as_pnl", "as_drawdown", "as_max_inventory",
                 "fixed_pnl", "fixed_drawdown", "fixed_max_inventory"]
            ].agg(["mean", "std", "min", "max"]).round(3)
        )

        print(
            "A-S profitable seeds:",
            int((results["as_pnl"] > 0).sum()),
            "/",
            len(results)
        )

        print(
            "Fixed profitable seeds:",
            int((results["fixed_pnl"] > 0).sum()),
            "/",
            len(results)
        )

    return {
        "best_k": best_k,
        "calibration": calibration,
        "train_results": train_results,
        "validation_results": validation_results,
        "test_results": test_results
    }


if __name__ == "__main__":
    results = calibrate_and_evaluate_market_maker()

    print("\n========== FINAL SELECTED PARAMETER ==========")
    print("Best k:", results["best_k"])
