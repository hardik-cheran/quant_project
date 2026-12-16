import streamlit as st

from modules.order_book_explorer import render as render_order_book_explorer
from modules.market_making import render as render_market_making
from modules.intelligence_engine import render as render_intelligence_engine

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
        "Market Making",
        "Intelligence Engine"
    ]
)


if page == "Home":

    st.title("📈 MarketLab")

    st.subheader(
        "Explore Financial Markets Through Interactive Simulation"
    )

    st.markdown("""
    MarketLab is an interactive learning platform designed to
    demonstrate the mechanics of financial markets, electronic
    trading and algorithmic market making.

    Learn by experimenting with orders, liquidity, price formation
    and trading strategies in a simulated market environment.
    """)

    st.divider()

    st.header("Learning Modules")

    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):

            st.markdown("### 📖 Order Book Explorer")

            st.markdown(
                "Understand how electronic markets process "
                "buy and sell orders."
            )

            st.markdown("""
            **Explore:**
            - Limit and market orders
            - Order matching and execution
            - Bid-ask spread and mid-price
            - Market depth and liquidity
            - Order Book Imbalance
            - Price-time priority
            """)

            st.caption(
                "Includes guided experiments and a knowledge assessment."
            )

    with col2:
        with st.container(border=True):

            st.markdown("### 📊 Market Making Simulator")

            st.markdown(
                "Explore how algorithmic traders provide liquidity "
                "and manage inventory risk."
            )

            st.markdown("""
            **Explore:**
            - Avellaneda–Stoikov framework
            - Fixed-spread market making
            - Inventory and risk management
            - Strategy performance comparison
            - Different market conditions
            """)

            st.caption(
                "Includes interactive simulations and strategy experiments."
            )

    st.divider()

    st.header("Learning Approach")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("### 01 · Understand")
        st.write(
            "Learn the fundamental concepts behind "
            "market microstructure."
        )

    with col2:
        st.markdown("### 02 · Experiment")
        st.write(
            "Change parameters, submit orders and "
            "observe simulated market behaviour."
        )

    with col3:
        st.markdown("### 03 · Analyse")
        st.write(
            "Compare outcomes and understand how "
            "different trading mechanisms perform."
        )

    st.divider()

    st.caption(
        "MarketLab | An Interactive Platform for Market "
        "Microstructure and Algorithmic Trading"
    )

elif page == "Order Book Explorer":

    render_order_book_explorer()

elif page == "Market Making":

    render_market_making()


elif page == "Intelligence Engine":

    render_intelligence_engine()
