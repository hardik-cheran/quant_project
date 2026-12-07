import streamlit as st

from modules.order_book_explorer import render as render_order_book_explorer
from modules.market_making import render as render_market_making

st.set_page_config(
    page_title="MarketLab",
    page_icon="📈",
    layout="wide"
)

st.sidebar.title("MarketLab")

page = st.sidebar.selectbox(
    "Learning Modules",
    [
        "Home",
        "Order Book Explorer",
        "Market Making"
    ]
)

if page == "Home":

    st.title("MarketLab")

    st.subheader(
        "An Interactive Learning Platform for "
        "Market Microstructure and Algorithmic Trading"
    )

    st.markdown("""
    Welcome to **MarketLab**!

    Explore how financial markets work through interactive simulations.

    ### Learning Modules

    1. **Order Book Explorer** – Understand limit orders, market orders,
       liquidity and price-time priority.

    2. **Market Making** – Learn how market makers quote prices
       and manage inventory.

    3. **Avellaneda–Stoikov** – Experiment with mathematical
       market-making strategies.

    4. **Strategy Lab** – Compare trading strategies under
       different market conditions.
    """)

elif page == "Order Book Explorer":

    render_order_book_explorer()

elif page == "Market Making":

    render_market_making()