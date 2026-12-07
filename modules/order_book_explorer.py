import streamlit as st
import pandas as pd

from OrderBook import OrderBook


def render():

    st.title("📖 Order Book Explorer")

    st.markdown(
        "Explore how buyers and sellers interact "
        "through an electronic limit order book."
    )

    # Initialise order book only once
    if "order_book" not in st.session_state:

        book = OrderBook(tick_size=0.05, lot_size=10)

        # Initial bid orders
        book.add_limit_buy(99.90, 20, "B1")
        book.add_limit_buy(99.90, 30, "B2")
        book.add_limit_buy(99.85, 40, "B3")
        book.add_limit_buy(99.80, 50, "B4")

        # Initial ask orders
        book.add_limit_sell(100.10, 20, "S1")
        book.add_limit_sell(100.10, 30, "S2")
        book.add_limit_sell(100.15, 40, "S3")
        book.add_limit_sell(100.20, 50, "S4")

        st.session_state.order_book = book

    book = st.session_state.order_book

    # =====================================
# INTERACTIVE ORDER PLACEMENT
# =====================================

    st.divider()
    st.subheader("Place an Order")

    col1, col2 = st.columns(2)

    with col1:

     side = st.selectbox(
        "Order Side",
        ["BUY", "SELL"]
    )

     price = st.number_input(
        "Limit Price",
        min_value=0.05,
        value=100.00,
        step=0.05
    )

    with col2:

     quantity = st.number_input(
        "Quantity",
        min_value=10,
        value=10,
        step=10
    )

    if st.button("Submit Limit Order", type="primary"):

     if side == "BUY":

        result = book.add_limit_buy(
            price,
            quantity,
            "USER"
        )

     else:

        result =book.add_limit_sell(
            price,
            quantity,
            "USER"
        )

     st.session_state.last_limit_result = result

     st.rerun()

    if "last_limit_result" in st.session_state:

     result = st.session_state.last_limit_result

     st.success(f"Order submitted! Order ID: {result['order_id']}")

     st.write("Order Status:", result["status"])
     st.write("Filled Quantity:", result["filled_quantity"])
     st.write("Remaining Quantity:", result["remaining_quantity"])

    st.divider()
    st.subheader("Place a Market Order")

    market_side = st.selectbox(
    "Market Order Side",
    ["BUY", "SELL"]
)

    market_quantity = st.number_input(
    "Market Order Quantity",
    min_value=10,
    value=10,
    step=10,
    key="market_quantity"
)

    if st.button("Submit Market Order"):

     if market_side == "BUY":
        result = book.market_buy("USER", market_quantity)
     else:
        result = book.market_sell("USER", market_quantity)

     st.success(
        f"Filled {result['filled_quantity']} out of "
        f"{result['requested_quantity']} units."
    )

     st.write(
        f"Average execution price: "
        f"{result['average_execution_price']:.2f}"
    )

     if result["unfilled_quantity"] > 0:
        st.warning(
            f"{result['unfilled_quantity']} units could not be filled."
        )

     st.rerun()

    st.divider()
    st.subheader("Cancel an Existing Order")

    order_id = st.number_input(
    "Order ID",
    min_value=1,
    step=1,
    value=1,
    key="cancel_order_id"
)

    if st.button("Cancel Order"):

     success = book.cancel_order(
        int(order_id),
        "USER"
    )

     if success:
        st.success(f"Order {int(order_id)} cancelled successfully.")
     else:
        st.error("Cancellation failed. Check the order ID and ownership.")

     st.rerun()

    st.divider()
    st.subheader("Your Active Orders")

    active_orders = [
    {
        "Order ID": order.order_id,
        "Side": order.side,
        "Price": order.price,
        "Remaining Quantity": order.quantity,
        "Status": order.status
    }
    for order in book.order_map.values()
    if order.trader_id == "USER"
]

    if active_orders:

     active_orders_df = pd.DataFrame(active_orders)

     st.dataframe(
        active_orders_df,
        use_container_width=True,
        hide_index=True
    )

    else:

     st.info("You currently have no active orders.")

    st.divider()
    st.subheader("Recent Trades")

    if book.trade_history:

     trades_df = pd.DataFrame(book.trade_history[-10:])

     st.dataframe(
        trades_df.iloc[::-1],
        use_container_width=True,
        hide_index=True
    )

    else:

     st.info("No trades have been executed yet.")
    # Market overview
    st.subheader("Market Overview")

    col1, col2, col3 = st.columns(3)

    col1.metric("Best Bid", book.best_bid())
    col2.metric("Best Ask", book.best_ask())
    col3.metric("Spread", book.spread())

    st.divider()
    st.subheader("Additional Market Metrics")

    best_bid = book.best_bid()
    best_ask = book.best_ask()

    mid_price = (
    (best_bid + best_ask) / 2
    if best_bid is not None and best_ask is not None
    else None
)

    total_bid_depth = sum(
    level["quantity"] for level in book.get_bid_depth()
)

    total_ask_depth = sum(
    level["quantity"] for level in book.get_ask_depth()
)

    col1, col2, col3 = st.columns(3)

    col1.metric(
    "Mid-Price",
    f"{mid_price:.2f}" if mid_price is not None else "N/A"
)

    col2.metric("Total Bid Depth", total_bid_depth)

    col3.metric("Total Ask Depth", total_ask_depth)

    st.divider()



    # Market depth
    st.subheader("Market Depth")

    depth = book.get_market_depth()

    bid_df = pd.DataFrame(depth["bids"])
    ask_df = pd.DataFrame(depth["asks"])

    # Market Depth Chart

    st.subheader("Market Depth Chart")

    bid_chart = pd.DataFrame(depth["bids"])
    ask_chart = pd.DataFrame(depth["asks"])

    if not bid_chart.empty and not ask_chart.empty:

     bid_chart = bid_chart.sort_values("price")
     ask_chart = ask_chart.sort_values("price")

     chart_data = pd.DataFrame({
        "Bid Quantity": bid_chart.set_index("price")["cumulative_quantity"],
        "Ask Quantity": ask_chart.set_index("price")["cumulative_quantity"]
    })

     st.bar_chart(chart_data)

    else:
     st.info("Not enough market depth to display the chart.")

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("### 🟢 Bid Side")

        st.dataframe(
            bid_df,
            use_container_width=True,
            hide_index=True
        )

    with col2:

        st.markdown("### 🔴 Ask Side")

        st.dataframe(
            ask_df,
            use_container_width=True,
            hide_index=True
        )


    # Order book imbalance
    obi = book.get_order_book_imbalance()

    st.divider()

    st.subheader("Order Book Imbalance")

    st.metric("OBI", f"{obi:.4f}")

    st.progress((obi + 1) / 2)

    if obi > 0:
     st.success("Buying liquidity dominates.")

    elif obi < 0:
     st.warning("Selling liquidity dominates.")

    else:
     st.info("Bid and ask liquidity are balanced.")

    st.divider()

    st.subheader("📚 Learn the Concepts")

    with st.expander("1. What is a Limit Order Book?"):
     st.markdown("""
     A **Limit Order Book (LOB)** is a record of outstanding buy and sell orders.

     - **Bids:** Prices at which traders want to buy.
     - **Asks:** Prices at which traders want to sell.
     - **Best Bid:** Highest available buying price.
     - **Best Ask:** Lowest available selling price.

     Orders are generally matched using **price-time priority**:
     better prices get priority, and orders at the same price are
     executed in the order they arrived.
     """)

    with st.expander("2. What is the Bid–Ask Spread?"):
     st.markdown("""
     The **bid–ask spread** is the difference between the best ask
     and the best bid.

     Formula:

     Spread = Best Ask - Best Bid

     - A **narrow spread** generally indicates a more competitive market.
    - A **wide spread** can indicate lower liquidity or greater uncertainty.

     Try placing orders closer to the opposite side of the book and
     observe how the spread changes.
     """)

    with st.expander("3. What is the Mid-Price?"):
     st.markdown("""
     The **mid-price** is the average of the best bid and best ask.

     Formula:

     Mid-Price = (Best Bid + Best Ask) / 2

     - It provides a simple reference price for the market.
     - It lies halfway between the best buying and selling prices.
     - Market makers often use it as a starting point when calculating quotes.

     Try changing the best bid or best ask and observe how the mid-price changes.
     """)

    with st.expander("4. What is Order Book Imbalance (OBI)?"):
     st.markdown("""
     **Order Book Imbalance (OBI)** measures the relative difference
     between available buying and selling quantities.

     Formula:

     OBI = (Bid Quantity - Ask Quantity) / (Bid Quantity + Ask Quantity)

     - **OBI > 0:** More buying liquidity.
     - **OBI < 0:** More selling liquidity.
     - **OBI = 0:** Equal buying and selling quantities.

     Values range from -1 to +1.

     A positive OBI may indicate stronger buying-side liquidity,
     while a negative OBI may indicate stronger selling-side liquidity.

     Important: OBI measures displayed liquidity, not guaranteed
     future price direction.
     """)

    with st.expander("5. What is Market Depth?"):
     st.markdown("""
     **Market Depth** describes the quantity of buy and sell orders
     available at different price levels.

     - Greater depth means more displayed liquidity.
     - Shallow depth means relatively fewer orders are available.
     - Large market orders can consume multiple price levels.

     The cumulative quantity shows the total quantity available
     up to a particular price level.

     Try submitting a market order and observe how the depth chart changes.
     """)

    with st.expander("6. What is Price-Time Priority?"):
     st.markdown("""
     **Price-Time Priority** determines which resting order gets
     executed first.

     1. **Price priority:** Better-priced orders execute first.
       - Higher bids have priority over lower bids.
       - Lower asks have priority over higher asks.

     2. **Time priority:** When multiple orders have the same price,
       the order submitted first gets priority.

     This ensures an orderly matching process.

     Try submitting two BUY orders at the same price with different
     quantities. Observe their execution order when a market SELL arrives.
     """)