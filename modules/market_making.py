import streamlit as st
from OrderBook import (MarketMaker, run_avellaneda_stoikov_simulation, generate_shared_scenario,run_strategy_comparison)
st.success("MarketMaker imported successfully!")

def render():
    st.title("Market Making")
    st.write("Explore how market makers provide liquidity and manage inventory.")
    mm = MarketMaker("USER_MM")

    st.subheader("Market Maker Configuration")

    col1, col2, col3 = st.columns(3)

    with col1:
     gamma_value = st.slider("Risk Aversion (γ)", 0.01, 1.0, 0.1, 0.01)

    with col2:
     k_value = st.slider("Order Book Depth (k)", 0.1, 5.0, 1.5, 0.1)

    with col3:
     max_inventory_value = st.slider("Maximum Inventory", 10, 100, 20, 5)

    st.subheader("Market Conditions")
    volatility = st.slider("Market Volatility", min_value=0.1, max_value=1.5, value=0.5, step=0.1, help="Controls the magnitude of fundamental price changes and market noise.")
    liquidity_multiplier = st.slider("Market Liquidity", min_value=1, max_value=5, value=1, step=1, help="Controls the quantity of external liquidity available at the best bid and ask.")

    st.subheader("Understanding the Parameters")

    st.write(f"""
- **Risk Aversion (γ):** {mm.gamma} — Controls how strongly the market maker
  penalises inventory risk. Higher values mean more conservative quoting.

- **Order Book Depth (k):** {mm.k} — Controls the sensitivity of the optimal
  spread to market conditions.

- **Maximum Inventory:** {mm.max_inventory} — The maximum permitted inventory
  exposure of the market maker.
""")

    st.divider()

    if st.button("Run Market Making Simulation"):
     scenario = generate_shared_scenario(seed=42)

     results = run_avellaneda_stoikov_simulation(
        scenario,
        gamma=gamma_value,
        k=k_value,
        max_inventory=max_inventory_value,
        plot=False
    )

     st.success("Simulation completed!")
     st.metric("Final P&L", f"{results['final_pnl']:.2f}")

     history = results["history"]

# Prepare simulation data
     chart_data = {
     "Time": [item["time"] for item in history],
     "Inventory": [item["inventory"] for item in history],
     "Cash": [item["cash"] for item in history],
    "Market Price": [item["mid_price"] for item in history],
     "Realized P&L": [item["realized_pnl"] for item in history],
     "Unrealized P&L": [item["unrealized_pnl"] for item in history],
    "Total P&L": [item["total_pnl"] for item in history]
 }

# 1. Inventory
     st.subheader("1. Inventory Over Time")
     st.line_chart(chart_data, x="Time", y="Inventory")

# 2. Total P&L
     st.subheader("2. Total P&L Over Time")
     st.line_chart(chart_data, x="Time", y="Total P&L")

# 3. Realized vs Unrealized P&L
     st.subheader("3. P&L Breakdown")
     st.line_chart(
    chart_data,
    x="Time",
    y=["Realized P&L", "Unrealized P&L"]
)

# 4. Market Price
     st.subheader("4. Market Price Over Time")
     st.line_chart(chart_data, x="Time", y="Market Price")

# 5. Cash
     st.subheader("5. Cash Position Over Time")
     st.line_chart(chart_data, x="Time", y="Cash")

# Additional performance metrics
     st.subheader("Simulation Performance")

     col1, col2, col3 = st.columns(3)

     with col1:
      st.metric("Maximum Inventory", results["max_inventory"])

     with col2:
      st.metric("Maximum P&L", f"{results['max_pnl']:.2f}")

     with col3:
      st.metric("Maximum Drawdown", f"{results['max_drawdown']:.2f}")

    st.divider()

    st.subheader("Strategy Comparison")

    if st.button("Compare Both Strategies"):
     comparison_results = run_strategy_comparison(gamma=gamma_value, k=k_value, max_inventory=max_inventory_value, volatility=volatility, liquidity_multiplier=liquidity_multiplier)

     as_results = comparison_results["Avellaneda-Stoikov"]
     fixed_results = comparison_results["Fixed-Spread"]

     st.success("Both strategies completed successfully!")

     comparison_data = {
     "Metric": [
        "Final P&L",
        "Maximum Inventory",
        "Minimum P&L",
        "Maximum P&L",
        "Maximum Drawdown"
    ],
     "Avellaneda-Stoikov": [
        as_results["final_pnl"],
        as_results["max_inventory"],
        as_results["min_pnl"],
        as_results["max_pnl"],
        as_results["max_drawdown"]
    ],
     "Fixed-Spread": [
        fixed_results["final_pnl"],
        fixed_results["max_inventory"],
        fixed_results["min_pnl"],
        fixed_results["max_pnl"],
        fixed_results["max_drawdown"]
    ]
}

     st.subheader("Performance Comparison")
     st.dataframe(
    comparison_data,
    hide_index=True,
    use_container_width=True
)

     
     st.subheader("Strategy Performance Comparison")

     as_history = as_results["history"]
     fixed_history = fixed_results["history"]

# Prepare comparison data
     comparison_charts = {
     "Time": [item["time"] for item in as_history],

     "A-S P&L": [
        item["total_pnl"] for item in as_history
     ],
     "Fixed P&L": [
        item["total_pnl"] for item in fixed_history
     ],

     "A-S Inventory": [
        item["inventory"] for item in as_history
     ],
     "Fixed Inventory": [
        item["inventory"] for item in fixed_history
     ],

     "A-S Realized P&L": [
        item["realized_pnl"] for item in as_history
     ],
     "Fixed Realized P&L": [
        item["realized_pnl"] for item in fixed_history
     ],

     "A-S Unrealized P&L": [
        item["unrealized_pnl"] for item in as_history
     ],
     "Fixed Unrealized P&L": [
        item["unrealized_pnl"] for item in fixed_history
     ],

     "A-S Cash": [
        item["cash"] for item in as_history
     ],
     "Fixed Cash": [
        item["cash"] for item in fixed_history
     ],

     "A-S Market Price": [
        item["mid_price"] for item in as_history
     ],
     "Fixed Market Price": [
        item["mid_price"] for item in fixed_history
     ]
}

# 1. Total P&L
     st.subheader("1. Total P&L Comparison")
     st.line_chart(
    comparison_charts,
    x="Time",
    y=["A-S P&L", "Fixed P&L"]
)

# 2. Inventory
     st.subheader("2. Inventory Comparison")
     st.line_chart(
    comparison_charts,
    x="Time",
    y=["A-S Inventory", "Fixed Inventory"]
)

# 3. Realized P&L
     st.subheader("3. Realized P&L Comparison")
     st.line_chart(
    comparison_charts,
    x="Time",
    y=["A-S Realized P&L", "Fixed Realized P&L"]
)

# 4. Unrealized P&L
     st.subheader("4. Unrealized P&L Comparison")
     st.line_chart(
    comparison_charts,
    x="Time",
    y=["A-S Unrealized P&L", "Fixed Unrealized P&L"]
)

# 5. Cash position
     st.subheader("5. Cash Position Comparison")
     st.line_chart(
    comparison_charts,
    x="Time",
    y=["A-S Cash", "Fixed Cash"]
)

# 6. Market price
     st.subheader("6. Market Price Comparison")
     st.line_chart(
    comparison_charts,
    x="Time",
    y=["A-S Market Price", "Fixed Market Price"]
)
