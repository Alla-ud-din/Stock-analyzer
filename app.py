
import streamlit as st
import pandas as pd
import math

# Optional AI integration
try:
    from groq import Groq
except ImportError:
    Groq = None


# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="PSX Stock Analyzer",
    page_icon="📊",
    layout="wide"
)

st.title("📊 PSX Stock Analyzer")
st.caption("Fundamental analysis and valuation tool for Pakistan Stock Exchange stocks.")

st.info(
    "This tool supports investment research. Its calculations depend on the "
    "accuracy of the figures entered. It does not guarantee future returns."
)


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def safe_divide(a, b):
    if b is None or b == 0:
        return None
    return a / b


def percentage_change(current, previous):
    if previous is None or previous == 0:
        return None
    return ((current - previous) / abs(previous)) * 100


def format_number(value, decimals=2):
    if value is None:
        return "N/A"
    return f"{value:,.{decimals}f}"


def format_percent(value):
    if value is None:
        return "N/A"
    return f"{value:.2f}%"


def get_growth_rate(current, previous):
    if current is None or previous is None:
        return None

    if previous <= 0 or current <= 0:
        return None

    return ((current / previous) ** 0.5 - 1) * 100


def calculate_dcf(
    fcff,
    cash,
    debt,
    shares,
    growth_rate,
    wacc,
    terminal_growth,
    forecast_years=5
):
    """
    Simplified FCFF discounted cash flow model.

    FCFF is treated as the starting annual free cash flow.
    Cash is added and interest-bearing debt is subtracted
    to estimate equity value.
    """

    if fcff is None or fcff <= 0:
        return None

    if shares <= 0 or wacc <= terminal_growth:
        return None

    if wacc <= 0 or terminal_growth < 0:
        return None

    future_cash_flows = []
    total_present_value = 0

    for year in range(1, forecast_years + 1):
        future_fcff = fcff * (
            (1 + growth_rate / 100) ** year
        )

        present_value = future_fcff / (
            (1 + wacc / 100) ** year
        )

        future_cash_flows.append(future_fcff)
        total_present_value += present_value

    final_fcff = future_cash_flows[-1]

    terminal_value = (
        final_fcff * (1 + terminal_growth / 100)
    ) / (
        (wacc - terminal_growth) / 100
    )

    terminal_present_value = terminal_value / (
        (1 + wacc / 100) ** forecast_years
    )

    enterprise_value = (
        total_present_value + terminal_present_value
    )

    equity_value = enterprise_value + cash - debt

    intrinsic_value_per_share = equity_value / shares

    return {
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "intrinsic_value": intrinsic_value_per_share
    }


def get_price_zones(intrinsic_value, margin_of_safety):
    """
    Price zones are based on intrinsic value and margin of safety.
    These are valuation guidelines, not automatic trading signals.
    """

    if intrinsic_value is None or intrinsic_value <= 0:
        return None

    mos = margin_of_safety / 100

    strong_buy = intrinsic_value * (1 - mos)

    accumulate = intrinsic_value * 0.90

    fair_value = intrinsic_value

    avoid_buying = intrinsic_value * 1.15

    consider_selling = intrinsic_value * 1.30

    return {
        "strong_buy": strong_buy,
        "accumulate": accumulate,
        "fair_value": fair_value,
        "avoid_buying": avoid_buying,
        "consider_selling": consider_selling
    }


def get_price_action(current_price, zones):
    if zones is None:
        return "Unable to calculate"

    if current_price <= zones["strong_buy"]:
        return "Strong Buy Zone"

    elif current_price <= zones["accumulate"]:
        return "Accumulate Zone"

    elif current_price <= zones["fair_value"]:
        return "Fair Value / Hold Zone"

    elif current_price <= zones["avoid_buying"]:
        return "Avoid New Buying"

    elif current_price <= zones["consider_selling"]:
        return "Overvalued - Review Position"

    return "Consider Selling - Significantly Overvalued"


# =========================================================
# FUNDAMENTAL ANALYSIS
# =========================================================

def calculate_fundamentals(data):

    results = {}

    # Profitability
    results["ROE"] = safe_divide(
        data["net_income"], data["equity"]
    )

    results["ROA"] = safe_divide(
        data["net_income"], data["total_assets"]
    )

    results["Net Profit Margin"] = safe_divide(
        data["net_income"], data["revenue"]
    )

    # Growth
    results["Revenue Growth"] = percentage_change(
        data["revenue"], data["previous_revenue"]
    )

    results["Profit Growth"] = percentage_change(
        data["net_income"], data["previous_net_income"]
    )

    # Liquidity and debt
    results["Current Ratio"] = safe_divide(
        data["current_assets"], data["current_liabilities"]
    )

    results["Debt to Equity"] = safe_divide(
        data["total_debt"], data["equity"]
    )

    # Valuation
    results["EPS"] = safe_divide(
        data["net_income"], data["shares"]
    )

    results["PE Ratio"] = safe_divide(
        data["current_price"], results["EPS"]
    )

    results["Dividend Yield"] = safe_divide(
        data["dividend_per_share"], data["current_price"]
    )

    results["Earnings Growth"] = data["earnings_growth"]

    results["PEG"] = safe_divide(
        results["PE Ratio"], results["Earnings Growth"]
    )

    if results["Dividend Yield"] is not None:
        dividend_yield_percent = (
            results["Dividend Yield"] * 100
        )
    else:
        dividend_yield_percent = None

    results["PEGY"] = safe_divide(
        results["PE Ratio"],
        results["Earnings Growth"] + dividend_yield_percent
        if results["Earnings Growth"] is not None
        and dividend_yield_percent is not None
        else None
    )

    # FCF
    results["FCF"] = data["fcf"]

    return results


# =========================================================
# BASIC FUNDAMENTAL WARNINGS
# =========================================================

def fundamental_warnings(data, ratios):

    warnings = []

    if data["net_income"] < 0:
        warnings.append("The company is reporting a net loss.")

    if data["fcf"] < 0:
        warnings.append("Free cash flow is negative.")

    if ratios["ROE"] is not None and ratios["ROE"] < 0.10:
        warnings.append("ROE is below 10%.")

    if ratios["Net Profit Margin"] is not None:
        if ratios["Net Profit Margin"] < 0.05:
            warnings.append("Net profit margin is below 5%.")

    if ratios["Current Ratio"] is not None:
        if ratios["Current Ratio"] < 1:
            warnings.append(
                "Current ratio is below 1. The company may face liquidity pressure."
            )

    if ratios["Debt to Equity"] is not None:
        if ratios["Debt to Equity"] > 1:
            warnings.append(
                "Debt-to-equity is above 1. Check the company's debt burden."
            )

    if ratios["Revenue Growth"] is not None:
        if ratios["Revenue Growth"] < 0:
            warnings.append("Revenue has declined compared with the previous year.")

    if ratios["Profit Growth"] is not None:
        if ratios["Profit Growth"] < 0:
            warnings.append("Profit has declined compared with the previous year.")

    return warnings


# =========================================================
# SIMPLE FUNDAMENTAL SCORE
# =========================================================

def calculate_score(ratios):

    score = 0
    possible_points = 0
    details = []

    checks = [
        ("ROE", ratios["ROE"], lambda x: x >= 0.15),
        ("ROA", ratios["ROA"], lambda x: x >= 0.05),
        (
            "Net Profit Margin",
            ratios["Net Profit Margin"],
            lambda x: x >= 0.10
        ),
        (
            "Revenue Growth",
            ratios["Revenue Growth"],
            lambda x: x > 0
        ),
        (
            "Profit Growth",
            ratios["Profit Growth"],
            lambda x: x > 0
        ),
        (
            "Current Ratio",
            ratios["Current Ratio"],
            lambda x: x >= 1.5
        ),
        (
            "Debt to Equity",
            ratios["Debt to Equity"],
            lambda x: x <= 1
        ),
        (
            "FCF",
            ratios["FCF"],
            lambda x: x > 0
        )
    ]

    for name, value, condition in checks:

        if value is None:
            continue

        possible_points += 1

        passed = condition(value)

        if passed:
            score += 1

        details.append({
            "Metric": name,
            "Result": "Pass" if passed else "Needs Attention"
        })

    if possible_points == 0:
        return None, details

    final_score = (score / possible_points) * 100

    return final_score, details


# =========================================================
# MAIN INPUT FORM
# =========================================================

st.header("1. Enter Company Information")

with st.form("stock_analysis_form"):

    col1, col2, col3 = st.columns(3)

    with col1:
        company_name = st.text_input(
            "Company Name",
            placeholder="e.g. FFC"
        )

        ticker = st.text_input(
            "PSX Ticker",
            placeholder="e.g. FFC"
        )

        sector = st.selectbox(
            "Sector",
            [
                "Non-Financial Company",
                "Bank / Financial Institution",
                "REIT",
                "Other"
            ]
        )

    with col2:
        current_price = st.number_input(
            "Current Share Price (PKR)",
            min_value=0.0,
            value=100.0,
            step=1.0
        )

        shares = st.number_input(
            "Number of Shares (in millions)",
            min_value=0.0,
            value=100.0,
            step=1.0
        )

        dividend_per_share = st.number_input(
            "Annual Dividend Per Share (PKR)",
            min_value=0.0,
            value=0.0,
            step=0.5
        )

    with col3:
        earnings_growth = st.number_input(
            "Expected / Historical Earnings Growth (%)",
            min_value=-100.0,
            max_value=200.0,
            value=10.0,
            step=1.0,
            help="Enter a percentage, not a decimal. For example, 12 means 12%."
        )

        previous_revenue = st.number_input(
            "Previous Year's Revenue (PKR million)",
            min_value=0.0,
            value=1000.0,
            step=100.0
        )

        previous_net_income = st.number_input(
            "Previous Year's Net Income (PKR million)",
            min_value=-1000000.0,
            value=100.0,
            step=10.0
        )

    st.divider()

    st.subheader("Financial Statements")

    st.caption("Enter the latest full-year figures. Use the same currency unit for all financial amounts.")

    col1, col2, col3 = st.columns(3)

    with col1:
        revenue = st.number_input(
            "Revenue (PKR million)",
            min_value=0.0,
            value=1200.0,
            step=100.0
        )

        net_income = st.number_input(
            "Net Income (PKR million)",
            min_value=-1000000.0,
            value=150.0,
            step=10.0
        )

        equity = st.number_input(
            "Shareholders' Equity (PKR million)",
            min_value=0.0,
            value=800.0,
            step=50.0
        )

    with col2:
        total_assets = st.number_input(
            "Total Assets (PKR million)",
            min_value=0.0,
            value=1500.0,
            step=100.0
        )

        current_assets = st.number_input(
            "Current Assets (PKR million)",
            min_value=0.0,
            value=500.0,
            step=50.0
        )

        current_liabilities = st.number_input(
            "Current Liabilities (PKR million)",
            min_value=0.0,
            value=300.0,
            step=50.0
        )

    with col3:
        total_debt = st.number_input(
            "Total Debt (PKR million)",
            min_value=0.0,
            value=300.0,
            step=50.0
        )

        cash = st.number_input(
            "Cash and Cash Equivalents (PKR million)",
            min_value=0.0,
            value=100.0,
            step=10.0
        )

        fcf = st.number_input(
            "Free Cash Flow / FCFF (PKR million)",
            value=120.0,
            step=10.0,
            help="Enter annual FCFF for the latest year. Do not enter FCF per share."
        )

    st.divider()

    st.subheader("Valuation Assumptions")

    col1, col2, col3 = st.columns(3)

    with col1:
        growth_rate = st.number_input(
            "Forecast FCFF Growth (%)",
            min_value=-20.0,
            max_value=50.0,
            value=8.0,
            step=1.0
        )

    with col2:
        wacc = st.number_input(
            "Discount Rate / WACC (%)",
            min_value=1.0,
            max_value=50.0,
            value=15.0,
            step=0.5
        )

    with col3:
        terminal_growth = st.number_input(
            "Terminal Growth (%)",
            min_value=0.0,
            max_value=10.0,
            value=5.0,
            step=0.5
        )

    margin_of_safety = st.slider(
        "Margin of Safety (%)",
        min_value=10,
        max_value=50,
        value=25,
        step=5
    )

    submitted = st.form_submit_button(
        "Analyze Stock",
        type="primary",
        use_container_width=True
    )


# =========================================================
# RUN ANALYSIS AND SAVE RESULTS
# =========================================================

if submitted:

    if not company_name.strip() or not ticker.strip():
        st.error("Please enter the company name and ticker.")

    elif shares <= 0:
        st.error("Number of shares must be greater than zero.")

    elif equity <= 0:
        st.error("Shareholders' equity must be greater than zero.")

    elif total_assets <= 0:
        st.error("Total assets must be greater than zero.")

    elif wacc <= terminal_growth:
        st.error("WACC must be greater than terminal growth.")

    else:

        data = {
            "net_income": net_income,
            "equity": equity,
            "total_assets": total_assets,
            "revenue": revenue,
            "previous_revenue": previous_revenue,
            "previous_net_income": previous_net_income,
            "current_assets": current_assets,
            "current_liabilities": current_liabilities,
            "total_debt": total_debt,
            "shares": shares,
            "current_price": current_price,
            "dividend_per_share": dividend_per_share,
            "earnings_growth": earnings_growth,
            "fcf": fcf
        }

        ratios = calculate_fundamentals(data)

        warnings = fundamental_warnings(data, ratios)

        score, score_details = calculate_score(ratios)

        dcf = None
        zones = None
        price_action = "Not calculated"

        # DCF is not applied to banks or REITs
        if sector == "Non-Financial Company":

            dcf = calculate_dcf(
                fcff=fcf,
                cash=cash,
                debt=total_debt,
                shares=shares,
                growth_rate=growth_rate,
                wacc=wacc,
                terminal_growth=terminal_growth
            )

            if dcf is not None:
                zones = get_price_zones(
                    dcf["intrinsic_value"],
                    margin_of_safety
                )

                price_action = get_price_action(
                    current_price,
                    zones
                )

        # Save results so they remain available after Streamlit reruns
        st.session_state["analysis"] = {
            "company_name": company_name,
            "ticker": ticker,
            "sector": sector,
            "current_price": current_price,
            "ratios": ratios,
            "warnings": warnings,
            "score": score,
            "score_details": score_details,
            "dcf": dcf,
            "zones": zones,
            "price_action": price_action,
            "margin_of_safety": margin_of_safety,
            "growth_rate": growth_rate,
            "wacc": wacc,
            "terminal_growth": terminal_growth
        }


# =========================================================
# DISPLAY RESULTS
# =========================================================

if "analysis" in st.session_state:

    result = st.session_state["analysis"]

    st.divider()

    st.header(
        f"2. Analysis Results: {result['company_name']} ({result['ticker']})"
    )

    st.caption(f"Sector: {result['sector']}")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Current Share Price",
        f"PKR {result['current_price']:,.2f}"
    )

    if result["score"] is not None:
        col2.metric(
            "Fundamental Score",
            f"{result['score']:.1f}/100"
        )
    else:
        col2.metric("Fundamental Score", "N/A")

    col3.metric(
        "Price Assessment",
        result["price_action"]
    )

    # -----------------------------------------------------
    # RATIOS
    # -----------------------------------------------------

    st.subheader("Fundamental Ratios")

    r = result["ratios"]

    ratio_table = pd.DataFrame([
        ["ROE", format_percent(r["ROE"] * 100 if r["ROE"] is not None else None)],
        ["ROA", format_percent(r["ROA"] * 100 if r["ROA"] is not None else None)],
        ["Net Profit Margin", format_percent(r["Net Profit Margin"] * 100 if r["Net Profit Margin"] is not None else None)],
        ["Revenue Growth", format_percent(r["Revenue Growth"])],
        ["Profit Growth", format_percent(r["Profit Growth"])],
        ["Current Ratio", format_number(r["Current Ratio"])],
        ["Debt to Equity", format_number(r["Debt to Equity"])],
        ["EPS", format_number(r["EPS"])],
        ["P/E Ratio", format_number(r["PE Ratio"])],
        ["Dividend Yield", format_percent(r["Dividend Yield"] * 100 if r["Dividend Yield"] is not None else None)],
        ["PEG", format_number(r["PEG"])],
        ["PEGY", format_number(r["PEGY"])],
        ["Free Cash Flow", format_number(r["FCF"])]
    ], columns=["Metric", "Result"])

    st.dataframe(
        ratio_table,
        use_container_width=True,
        hide_index=True
    )

    st.caption(
        "PEG and PEGY use the earnings growth percentage entered above. "
        "They are meaningful only when earnings growth is positive and reasonably sustainable."
    )

    # -----------------------------------------------------
    # FUNDAMENTAL SCORE
    # -----------------------------------------------------

    st.subheader("Fundamental Health Checks")

    if result["score"] is not None:

        st.progress(int(result["score"]))

        st.write(
            f"**Score: {result['score']:.1f}/100**"
        )

        st.caption(
            "This is a simple screening score, not a complete measure of business quality."
        )

        st.dataframe(
            pd.DataFrame(result["score_details"]),
            use_container_width=True,
            hide_index=True
        )

    # -----------------------------------------------------
    # VALUATION
    # -----------------------------------------------------

    st.divider()
    st.subheader("3. Intrinsic Value and Price Zones")

    if result["sector"] != "Non-Financial Company":

        st.warning(
            "DCF valuation is not provided for banks, financial institutions, "
            "or REITs. These businesses require different valuation methods."
        )

    elif result["dcf"] is None:

        st.error(
            "Intrinsic value could not be calculated. Check FCFF, shares, "
            "WACC and terminal growth assumptions."
        )

    else:

        dcf = result["dcf"]
        zones = result["zones"]

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Estimated Intrinsic Value",
            f"PKR {dcf['intrinsic_value']:,.2f}"
        )

        col2.metric(
            "Enterprise Value",
            f"PKR {dcf['enterprise_value']:,.2f} million"
        )

        col3.metric(
            "Equity Value",
            f"PKR {dcf['equity_value']:,.2f} million"
        )

        difference = (
            (result["current_price"] / dcf["intrinsic_value"]) - 1
        ) * 100

        st.write(
            f"Current price is **{difference:.1f}%** "
            "above or below the estimated intrinsic value."
        )

        zone_table = pd.DataFrame([
            ["Strong Buy", zones["strong_buy"]],
            ["Accumulate", zones["accumulate"]],
            ["Fair Value / Hold", zones["fair_value"]],
            ["Avoid New Buying", zones["avoid_buying"]],
            ["Consider Selling", zones["consider_selling"]]
        ], columns=["Price Zone", "Price (PKR)"])

        zone_table["Price (PKR)"] = zone_table["Price (PKR)"].map(
            lambda x: f"{x:,.2f}"
        )

        st.dataframe(
            zone_table,
            use_container_width=True,
            hide_index=True
        )

        st.info(
            "These zones are calculated from one simplified DCF estimate. "
            "They are not independent confirmation of fair value. "
            "Review assumptions and compare with historical and sector valuations."
        )

        with st.expander("View DCF assumptions"):

            st.write(f"Starting FCFF: PKR {fcf:,.2f} million")
            st.write(f"Forecast growth: {result['growth_rate']:.2f}%")
            st.write(f"WACC: {result['wacc']:.2f}%")
            st.write(f"Terminal growth: {result['terminal_growth']:.2f}%")
            st.write(f"Margin of safety: {result['margin_of_safety']}%")
            st.write("Forecast period: 5 years")

    # -----------------------------------------------------
    # FUNDAMENTAL WARNINGS
    # -----------------------------------------------------

    st.divider()
    st.subheader("4. Fundamental Warning Signs")

    if result["warnings"]:

        for warning in result["warnings"]:
            st.warning(warning)

    else:
        st.success(
            "No warning was triggered by the limited checks in this tool. "
            "This does not mean the company has no risks."
        )

    st.caption(
        "A falling share price alone is not a reason to sell. "
        "Review whether the company's business, financial position, "
        "competitive position or long-term earnings outlook has deteriorated."
    )

    # -----------------------------------------------------
    # AI EXPLANATION
    # -----------------------------------------------------

    st.divider()
    st.header("5. AI Explanation")

    st.write(
        "AI explains the calculated results in simple language. "
        "It does not calculate or change intrinsic value."
    )

    if st.button(
        "Generate AI Explanation",
        type="primary",
        use_container_width=True
    ):

        try:

            api_key = st.secrets.get("GROQ_API_KEY", "")
            model_name = st.secrets.get(
                "GROQ_MODEL",
                "openai/gpt-oss-120b"
            )

        except Exception:
            api_key = ""
            model_name = "openai/gpt-oss-120b"

        if not api_key:

            st.error(
                "Groq API key is not configured. "
                "Add GROQ_API_KEY in Streamlit Secrets."
            )

        elif Groq is None:

            st.error(
                "Groq package is missing. Add groq to requirements.txt."
            )

        else:

            try:

                client = Groq(api_key=api_key)

                analysis_text = f"""
Company: {result['company_name']}
Ticker: {result['ticker']}
Sector: {result['sector']}

Current Price: PKR {result['current_price']}

Fundamental Ratios:
{r}

Fundamental Score:
{result['score']}

Fundamental Warnings:
{result['warnings']}

DCF Result:
{result['dcf']}

Price Zones:
{result['zones']}

Price Assessment:
{result['price_action']}
"""

                system_prompt = """
You are a careful financial research assistant specializing in Pakistan Stock Exchange companies.

Explain the supplied stock analysis in simple English for a beginner.

Rules:
1. Use only the figures supplied in the analysis.
2. Never invent financial data, prices, ratios or assumptions.
3. Do not recalculate or change the intrinsic value or price zones.
4. Explain strengths and weaknesses separately.
5. Explain whether the business fundamentals appear healthy based on the available checks.
6. Explain valuation and current price assessment.
7. Clearly mention important missing information.
8. Do not give guaranteed returns or present a buy/sell decision as certain.
9. If the sector is a bank or REIT, explain that the ordinary FCFF DCF valuation was not applied.
10. Keep the answer concise and beginner-friendly.
"""

                with st.spinner("Generating explanation..."):

                    response = client.chat.completions.create(
                        model=model_name,
                        messages=[
                            {
                                "role": "system",
                                "content": system_prompt
                            },
                            {
                                "role": "user",
                                "content": analysis_text
                            }
                        ],
                        temperature=0.2,
                        max_tokens=1500
                    )

                st.markdown(
                    response.choices[0].message.content
                )

            except Exception as e:

                st.error(
                    f"AI explanation failed: {str(e)}"
                )

    # -----------------------------------------------------
    # CLEAR RESULTS
    # -----------------------------------------------------

    st.divider()

    if st.button("Clear Results / Start New Analysis"):

        del st.session_state["analysis"]

        st.rerun()


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "PSX Stock Analyzer | For educational and research purposes only. "
    "Always verify financial statements and valuation assumptions before investing."
)
