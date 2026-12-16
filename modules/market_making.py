import streamlit as st
import pandas as pd
from OrderBook import (MarketMaker, run_avellaneda_stoikov_simulation, generate_shared_scenario,run_strategy_comparison, run_market_conditions_experiment)
st.success("MarketMaker imported successfully!")

def save_market_parameter(name):
    st.session_state[f"saved_{name}"] = st.session_state[f"mm_{name}"]

def render():
    st.write(
    "DEBUG — Simulation results saved:",
    "mm_simulation_results" in st.session_state
)
    st.title("Market Making")
    st.write("Explore how market makers provide liquidity and manage inventory.")
    mm = MarketMaker("USER_MM")

    parameter_defaults = {
        "gamma": 0.1,
        "k": 1.5,
        "max_inventory": 20,
        "volatility": 0.5,
        "liquidity": 1
    }

    for name, default in parameter_defaults.items():
        st.session_state.setdefault(f"saved_{name}", default)

        widget_key = f"mm_{name}"

        if widget_key not in st.session_state:
            st.session_state[widget_key] = st.session_state[f"saved_{name}"]

    st.subheader("Market Maker Configuration")

    col1, col2, col3 = st.columns(3)

    with col1:
     gamma_value = st.slider("Risk Aversion (γ)", 0.01, 1.0, step=0.01, key="mm_gamma", on_change=save_market_parameter, args=("gamma",))

    with col2:
     k_value = st.slider("Order Book Depth (k)", 0.1, 5.0, step=0.1, key="mm_k", on_change=save_market_parameter, args=("k",))

    with col3:
     max_inventory_value = st.slider("Maximum Inventory", 10, 100, step=5, key="mm_max_inventory", on_change=save_market_parameter, args=("max_inventory",))


    st.subheader("Market Conditions")
    volatility = st.slider("Market Volatility", min_value=0.1, max_value=1.5, step=0.1, help="Controls the magnitude of fundamental price changes and market noise.", key="mm_volatility", on_change=save_market_parameter, args=("volatility",))
    liquidity_multiplier = st.slider("Market Liquidity", min_value=1, max_value=5, step=1, help="Controls the quantity of external liquidity available at the best bid and ask.", key="mm_liquidity", on_change=save_market_parameter, args=("liquidity",))
    st.subheader("Volatility Estimation")

    volatility_method = st.selectbox(
        "Choose Volatility Model",
        options=["ROLLING", "EWMA", "GARCH"],
        format_func=lambda x: {"ROLLING": "Rolling Volatility", "EWMA": "EWMA Volatility", "GARCH": "GARCH(1,1)"}[x], key="mm_volatility_method")


    st.subheader("Understand Your Parameters")

# Risk Aversion
    if gamma_value < 0.1:
     gamma_message = "Low risk aversion: the market maker is relatively tolerant of inventory risk."
    elif gamma_value < 0.5:
     gamma_message = "Moderate risk aversion: the market maker places meaningful importance on inventory risk."
    else:
     gamma_message = "High risk aversion: inventory risk has a stronger influence on the reservation price."

    st.markdown(f"**Risk Aversion (γ = {gamma_value:.2f})**")
    st.info(gamma_message)

# Order Book Depth
    if k_value < 1.5:
     k_message = "Lower k: order arrival intensity is less sensitive to quote distance."
    elif k_value < 3:
     k_message = "Moderate k: order arrival intensity responds moderately to quote distance."
    else:
     k_message = "Higher k: order arrival intensity decreases more rapidly as quotes move away from the market."

    st.markdown(f"**Order Book Depth (k = {k_value:.2f})**")
    st.info(k_message)

# Maximum Inventory
    st.markdown(f"**Maximum Inventory ({max_inventory_value})**")
    st.info(
    f"The market maker is restricted to a maximum absolute inventory "
    f"of {max_inventory_value} units. This constrains position exposure."
)

# Volatility
    if volatility < 0.5:
     volatility_message = "Low volatility: smaller fair-value changes and market noise are generated."
    elif volatility < 1:
     volatility_message = "Moderate volatility: larger price fluctuations are introduced."
    else:
     volatility_message = "High volatility: the magnitude of simulated fair-value changes and market noise is higher."

    st.markdown(f"**Market Volatility ({volatility:.1f})**")
    st.info(volatility_message)

# Liquidity
    st.markdown(f"**Market Liquidity (Multiplier = {liquidity_multiplier})**")
    st.info(
    f"External displayed quote quantity is "
    f"{10 * liquidity_multiplier} units per side in each simulation period."
)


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

     st.session_state["mm_simulation_results"] = run_avellaneda_stoikov_simulation(
        scenario,
        gamma=gamma_value,
        k=k_value,
        max_inventory=max_inventory_value,
        plot=False, volatility_method=volatility_method
    )
     st.write("SAVED:", "mm_simulation_results" in st.session_state)

    if "mm_simulation_results" in st.session_state:
      results = st.session_state["mm_simulation_results"]

      
      st.success("Simulation completed!")
      st.metric("Final P&L", f"{results['final_pnl']:.2f}")

# ML Price Prediction Dashboard
      st.divider()
      st.subheader("ML Price Prediction")

      predictions = results.get("predictions", [])
      evaluated_predictions = results.get("evaluated_predictions", [])

      if predictions:
       latest = predictions[-1]

       col1, col2, col3 = st.columns(3)

       with col1:
        st.metric("Predicted Direction", latest["direction"])

       with col2:
        st.metric("UP Probability", f"{latest['probability_up']:.2%}")

       with col3:
        st.metric("DOWN Probability", f"{latest['probability_down']:.2%}")

       st.metric("Prediction Confidence", f"{latest['confidence']:.2%}")

       st.write(f"Predictions generated: {len(predictions)}")

       if evaluated_predictions:
        correct = sum(
            prediction["correct"]
            for prediction in evaluated_predictions
        )

        accuracy = correct / len(evaluated_predictions) * 100

        col1, col2 = st.columns(2)

        col1.metric("Evaluated Predictions", len(evaluated_predictions))
        col2.metric("Prediction Accuracy", f"{accuracy:.2f}%")

        st.subheader("Prediction Evaluation History")

        evaluation_df = pd.DataFrame(evaluated_predictions)

        st.dataframe(
            evaluation_df[
                [
                    "prediction_time",
                    "direction",
                    "actual_direction",
                    "probability_up",
                    "probability_down",
                    "correct"
                ]
            ],
            hide_index=True,
            use_container_width=True
        )
       else:
        st.info("Predictions have been generated, but none have been evaluated yet.")

       st.subheader("Prediction History")

       prediction_df = pd.DataFrame(predictions)

       st.dataframe(
        prediction_df[
            [
                "prediction_time",
                "direction",
                "probability_up",
                "probability_down",
                "confidence"
            ]
        ],
        hide_index=True,
        use_container_width=True
    )

      else:
       st.warning(
        "No ML predictions were generated. "
        "We will investigate the prediction-generation conditions."
    )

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
       st.session_state["mm_comparison_results"] = run_strategy_comparison(gamma=gamma_value, k=k_value, max_inventory=max_inventory_value, volatility=volatility, liquidity_multiplier=liquidity_multiplier, volatility_method=volatility_method)

    if "mm_comparison_results" in st.session_state:
     comparison_results = st.session_state["mm_comparison_results"]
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

    st.divider()

    st.subheader("Market Conditions Experiment")

    st.markdown("""
    This experiment examines how market conditions affect
    the performance of two market-making strategies.

    **Experiment design:**
    - Low, medium and high volatility are tested.
    - Different liquidity levels are tested.
    - Both strategies receive the same generated market scenario
     within each comparison.
   - Performance is evaluated using final P&L, inventory
     and maximum drawdown.

    **Objective:** Understand how market conditions influence
    the relative performance of market-making strategies.
    """)


    if st.button("Run Market Conditions Experiment"):

        st.session_state["mm_experiment_results"] = run_market_conditions_experiment(
            gamma=gamma_value,
            k=k_value,
            max_inventory=max_inventory_value, 
            volatility_method=volatility_method
        )

    if "mm_experiment_results" in st.session_state:

     experiment_results = st.session_state["mm_experiment_results"]

     rows = []

     for condition, comparison in experiment_results.items():

      for strategy, result in comparison.items():

        rows.append({ "Market Condition": condition, "Strategy": strategy, "Final P&L": round(result["final_pnl"], 2), "Maximum Inventory": result["max_inventory"], "Maximum Drawdown": round(result["max_drawdown"], 2)})

     df = pd.DataFrame(rows)

     st.dataframe(df, use_container_width=True)

     
# Comparison Charts

     chart_metrics = [("Final P&L", "Final P&L Across Market Conditions"), ("Maximum Inventory", "Maximum Inventory Across Market Conditions"), ("Maximum Drawdown", "Maximum Drawdown Across Market Conditions")]

     for metric, chart_title in chart_metrics:

      st.subheader(chart_title)

      chart_data = df.pivot(
        index="Market Condition",
        columns="Strategy",
        values=metric
    )

      st.line_chart(chart_data)


      st.subheader("Experiment Insights")

     for condition, comparison in experiment_results.items():

      as_pnl = comparison["Avellaneda-Stoikov"]["final_pnl"]
      fixed_pnl = comparison["Fixed-Spread"]["final_pnl"]

      difference = abs(as_pnl - fixed_pnl)

      st.markdown(f"### {condition}")

      if as_pnl > fixed_pnl:
        st.success(
            f"Avellaneda-Stoikov performed better by {difference:.2f} P&L."
        )

      elif fixed_pnl > as_pnl:
        st.success(
            f"Fixed-Spread performed better by {difference:.2f} P&L."
        )

      else:
        st.info("Both strategies achieved the same final P&L.")

     
     st.divider()
     st.subheader("Overall Strategy Performance")

     strategies = ["Avellaneda-Stoikov", "Fixed-Spread"]

     for strategy in strategies:

      pnls = [
        comparison[strategy]["final_pnl"]
        for comparison in experiment_results.values()
    ]

      drawdowns = [
        comparison[strategy]["max_drawdown"]
        for comparison in experiment_results.values()
    ]

      wins = sum(
        1
        for comparison in experiment_results.values()
        if comparison[strategy]["final_pnl"] >
        comparison[
            "Fixed-Spread" if strategy == "Avellaneda-Stoikov"
            else "Avellaneda-Stoikov"
        ]["final_pnl"]
    )

      st.markdown(f"### {strategy}")

      col1, col2, col3 = st.columns(3)

      col1.metric("Experiments Won", f"{wins}/5")
      col2.metric("Average Final P&L", f"{sum(pnls)/len(pnls):.2f}")
      col3.metric("Average Drawdown", f"{sum(drawdowns)/len(drawdowns):.2f}")

     
     st.divider()

     st.title("Market Making Learning Centre")

     st.markdown("""
Understand the mathematics and concepts behind algorithmic
market making. Explore each topic before experimenting with
the simulator.
""")

# 1. Market Making Fundamentals
    with st.expander("1. Introduction to Market Making", expanded=True):

     st.markdown("""
    Market making involves continuously quoting buy and sell prices
    for a financial asset.

    A market maker attempts to earn the bid-ask spread while
    managing inventory and execution risk.

    **Important concepts:**
    - Bid: Highest price a buyer is willing to pay.
    - Ask: Lowest price a seller is willing to accept.
    - Mid-price: Average of the best bid and best ask.
    - Spread: Difference between the best ask and best bid.
    - Inventory: Net quantity of the asset held by the market maker.
    """)

# 2. Risk Aversion
    with st.expander("2. Risk Aversion (Gamma)"):

     st.markdown("""
    Risk aversion (γ) measures how strongly a market maker
    dislikes holding inventory risk.

    - Low γ: More willingness to hold inventory.
    - High γ: Greater caution about inventory exposure.

    **Reservation price:**

    \\[
    r = S - q\\gamma\\sigma^2(T-t)
    \\]

    Where:
    - S = Mid-market price
    - q = Current inventory
    - γ = Risk aversion
    - σ = Volatility
    - T − t = Remaining time

    Higher risk aversion increases the inventory-related
    adjustment to the reservation price.
    """)

# 3. Order Book Depth
    with st.expander("3. Order Book Depth (k)"):

     st.markdown("""
    Order book depth describes the available quantity of buy
    and sell orders at different price levels.

    In the Avellaneda–Stoikov model, k represents the order
    arrival intensity's sensitivity to quote distance.

    A higher k means order arrival intensity decreases more
    rapidly as quotes move away from the market price.

    A lower k means order arrival intensity is less sensitive
    to quote distance.
    """)

# 4. Inventory Management
    with st.expander("4. Inventory and Inventory Risk"):

     st.markdown("""
    Inventory is the net position accumulated by a market maker.

    - Positive inventory: Net long position.
    - Negative inventory: Net short position.
    - Zero inventory: No net position.

    Large inventory positions expose market makers to price
    movements.

    Market makers adjust their quotes to encourage trades
    that reduce unwanted inventory.

    **Maximum inventory** sets a limit on the position the
    market maker is allowed to accumulate.
    """)

# 5. Volatility
    with st.expander("5. Market Volatility"):

     st.markdown("""
    Volatility measures the magnitude of price fluctuations.

    - Low volatility: Smaller price movements.
    - High volatility: Larger price movements.

    In the Avellaneda–Stoikov framework, volatility affects
    both inventory risk and optimal quote placement.

    Higher volatility generally increases the risk of holding
    an inventory position.
    """)

# 6. Liquidity
    with st.expander("6. Market Liquidity"):

     st.markdown("""
    Liquidity describes how easily an asset can be traded
    without significantly affecting its price.

    Important aspects include:
    - Available order quantity.
    - Bid-ask spread.
    - Market depth.
    - Ability to execute orders.

    In this simulator, the liquidity multiplier changes
    the quantity of external orders placed at the best bid
    and best ask.

    Higher multiplier values therefore represent greater
    displayed external quote size in this model.
    """)

# 7. Reservation Price
    with st.expander("7. Reservation Price"):

     st.markdown("""
    The reservation price is the price at which a market maker
    is indifferent to buying or selling one additional unit,
    according to the model.

    It adjusts the mid-market price based on inventory risk.

    When the market maker is long, the reservation price
    generally moves downward.

    When the market maker is short, it generally moves upward.

    This encourages inventory reduction.
    """)

# 8. Optimal Spread
    with st.expander("8. Optimal Bid-Ask Spread"):

     st.markdown("""
    The optimal spread determines how far the market maker's
    quotes should be placed around the reservation price.

    In the Avellaneda–Stoikov framework, the spread depends
    on volatility, risk aversion, order arrival characteristics
    and time remaining.

    Wider quotes can increase potential earnings per execution
    but may reduce the probability of getting filled.

    Narrower quotes may attract more executions but provide
    less spread per trade.
    """)

# 9. P&L
    with st.expander("9. Understanding Profit and Loss"):

     st.markdown("""
    A market maker's performance is not determined solely
    by the number of profitable trades.

    Important measures include:

    - Realized P&L: Profit or loss from completed trades.
    - Unrealized P&L: Mark-to-market profit or loss on
      the remaining inventory.
    - Total P&L: Realized plus unrealized P&L.
    - Maximum drawdown: Largest peak-to-trough decline
      in the P&L curve.

    A strategy with high final P&L may still experience
    substantial drawdowns along the way.
    """)

# 10. Strategy Comparison
    with st.expander("10. Avellaneda-Stoikov vs Fixed-Spread"):

     st.markdown("""
    **Avellaneda–Stoikov**

    - Dynamically adjusts quotes according to inventory risk.
    - Incorporates volatility and remaining time.
    - Uses a reservation price and optimal spread.

    **Fixed-Spread**

    - Quotes around the reference market price using
      a predetermined spread.
    - Does not dynamically adjust its spread based
      on inventory risk in the same way.

    Comparing these strategies helps demonstrate how
    inventory-aware quoting differs from fixed quoting.
    """)

# 11. Market Microstructure
    with st.expander("11. Market Microstructure and Order Execution"):

     st.markdown("""
    Market microstructure studies how trading takes place
    and how prices are formed.

    Important concepts:

    - Price-time priority: Better-priced orders execute first;
      orders at the same price are generally executed by arrival time.
    - Market orders: Execute against available resting orders.
    - Limit orders: Specify a maximum buying price or minimum
      selling price.
    - Partial fills: An order may execute only partially.
    - Order flow: The sequence and direction of incoming orders.
    - Adverse selection: The risk of trading against someone
      with better information about future prices.
    """)

   
    st.divider()

    st.title("Guided Experiments")

    st.markdown("""
Follow these experiments to understand how market-making
parameters influence trading performance.
""")

    experiments = {
    "Experiment 1: Risk Aversion": {
        "objective": "Understand how risk aversion influences inventory management and profitability.",
        "change": "Run the simulation with gamma values of 0.05, 0.1 and 0.5.",
        "observe": "Observe reservation prices, inventory and total P&L.",
        "question": "Does higher risk aversion necessarily lead to higher final P&L?"
    },
    "Experiment 2: Market Volatility": {
        "objective": "Investigate how market uncertainty affects market-making performance.",
        "change": "Compare volatility values of 0.2, 0.5 and 1.0.",
        "observe": "Observe inventory fluctuations, drawdown and final P&L.",
        "question": "Which strategy appears more resilient under higher volatility?"
    },
    "Experiment 3: Market Liquidity": {
        "objective": "Understand how external displayed liquidity affects trading outcomes.",
        "change": "Compare liquidity multipliers of 1, 3 and 5.",
        "observe": "Observe execution activity, inventory and final P&L.",
        "question": "How does greater displayed quote quantity affect strategy performance?"
    },
    "Experiment 4: Inventory Limits": {
        "objective": "Understand the role of position limits in controlling inventory exposure.",
        "change": "Compare maximum inventory values of 10, 20 and 40.",
        "observe": "Observe maximum inventory, P&L and drawdown.",
        "question": "Does allowing larger inventory always improve profitability?"
    },
    "Experiment 5: Strategy Comparison": {
        "objective": "Compare adaptive market making against fixed-spread quoting.",
        "change": "Run the market conditions experiment across different volatility and liquidity settings.",
        "observe": "Compare final P&L, maximum inventory and maximum drawdown.",
        "question": "Under which market conditions does each strategy perform better?"
    }
}

    selected_experiment = st.selectbox(
    "Choose a Guided Experiment",
    list(experiments.keys())
)

    experiment = experiments[selected_experiment]

    st.subheader(experiment["objective"])

    st.markdown("**What to change**")
    st.write(experiment["change"])

    st.markdown("**What to observe**")
    st.write(experiment["observe"])

    st.markdown("**Think about it**")
    st.info(experiment["question"])
