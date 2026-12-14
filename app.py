
import streamlit as st
import pandas as pd
import numpy as np

try:
    from groq import Groq
except ImportError:
    Groq = None


# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="PSX Stock Analyzer V3",
    page_icon="📊",
    layout="wide"
)

st.title("PSX Stock Analyzer V3")
st.caption("Fundamental analysis, DCF valuation and investment risk assessment.")

st.info(
    "This is a research tool, not an automatic trading system. "
    "Its conclusions depend on the quality of the data and assumptions entered."
)


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def divide(a, b):
    if b is None or b == 0:
        return None
    return a / b


def pct_change(current, previous):
    if previous is None or previous == 0:
        return None
    return (current / abs(previous) - 1) * 100


def money(value):
    if value is None or not np.isfinite(value):
        return "N/A"
    return f"PKR {value:,.2f}"


def percentage(value):
    if value is None or not np.isfinite(value):
        return "N/A"
    return f"{value:.2f}%"


def calculate_fcff(ebit, tax_rate, depreciation, capex, change_nwc):
    """
    FCFF = EBIT * (1 - tax rate)
           + Depreciation
           - Capital expenditure
           - Increase in net working capital

    All financial figures must use the same currency unit.
    """

    tax_rate = max(0, min(tax_rate, 100)) / 100

    nopat = ebit * (1 - tax_rate)

    return nopat + depreciation - capex - change_nwc


def calculate_dcf(
    starting_fcff,
    shares,
    cash,
    debt,
    growth,
    wacc,
    terminal_growth,
    years=5
):
    """
    Enterprise DCF using FCFF.
    Returns equity value per share.
    """

    if starting_fcff <= 0:
        return None

    if shares <= 0:
        return None

    if wacc <= terminal_growth:
        return None

    if wacc <= 0:
        return None

    projected_fcff = []
    pv_fcff = 0

    for year in range(1, years + 1):

        future_fcff = starting_fcff * (
            (1 + growth / 100) ** year
        )

        discount_factor = (1 + wacc / 100) ** year

        pv_fcff += future_fcff / discount_factor

        projected_fcff.append(future_fcff)

    terminal_value = (
        projected_fcff[-1] * (1 + terminal_growth / 100)
    ) / ((wacc - terminal_growth) / 100)

    pv_terminal = terminal_value / (
        (1 + wacc / 100) ** years
    )

    enterprise_value = pv_fcff + pv_terminal

    equity_value = enterprise_value + cash - debt

    return {
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "per_share": equity_value / shares
    }


def get_relative_valuation(eps, historical_pe, sector_pe, peer_pe):
    """
    Relative valuation based on available P/E benchmarks.
    Uses the median of available positive multiples.
    """

    multiples = [
        x for x in [historical_pe, sector_pe, peer_pe]
        if x is not None and x > 0
    ]

    if eps is None or eps <= 0 or not multiples:
        return None, multiples

    benchmark_pe = float(np.median(multiples))

    return eps * benchmark_pe, multiples


def calculate_price_zones(fair_value, mos):
    if fair_value is None or fair_value <= 0:
        return None

    return {
        "strong_buy": fair_value * (1 - mos / 100),
        "accumulate": fair_value * 0.90,
        "hold": fair_value,
        "avoid": fair_value * 1.15,
        "review_sell": fair_value * 1.30
    }


def price_assessment(price, zones):
    if zones is None:
        return "Valuation unavailable"

    if price <= zones["strong_buy"]:
        return "Strong Buy Zone"

    if price <= zones["accumulate"]:
        return "Accumulate Zone"

    if price <= zones["hold"]:
        return "Fair Value / Hold"

    if price <= zones["avoid"]:
        return "Avoid New Buying"

    if price <= zones["review_sell"]:
        return "Overvalued - Review Position"

    return "Significantly Overvalued - Review Selling"


# =========================================================
# FUNDAMENTAL RATIOS
# =========================================================

def calculate_ratios(data, fcff_average):

    average_equity = (
        data["equity"] + data["previous_equity"]
    ) / 2

    average_assets = (
        data["assets"] + data["previous_assets"]
    ) / 2

    eps = divide(data["net_income"], data["shares"])

    pe = divide(data["price"], eps)

    roe = divide(data["net_income"], average_equity)

    roa = divide(data["net_income"], average_assets)

    net_margin = divide(data["net_income"], data["revenue"])

    revenue_growth = pct_change(
        data["revenue"], data["previous_revenue"]
    )

    profit_growth = pct_change(
        data["net_income"], data["previous_net_income"]
    )

    current_ratio = divide(
        data["current_assets"], data["current_liabilities"]
    )

    debt_equity = divide(data["debt"], data["equity"])

    interest_coverage = divide(
        data["ebit"], data["interest_expense"]
    )

    dividend_yield = divide(
        data["dividend"], data["price"]
    )

    growth = data["earnings_growth"]

    peg = divide(pe, growth) if growth and growth > 0 else None

    dividend_yield_pct = (
        dividend_yield * 100 if dividend_yield is not None else None
    )

    pegy_denominator = (
        growth + dividend_yield_pct
        if growth is not None and growth > 0
        and dividend_yield_pct is not None
        else None
    )

    pegy = divide(pe, pegy_denominator)

    return {
        "EPS": eps,
        "PE": pe,
        "ROE": roe,
        "ROA": roa,
        "Net Margin": net_margin,
        "Revenue Growth": revenue_growth,
        "Profit Growth": profit_growth,
        "Current Ratio": current_ratio,
        "Debt to Equity": debt_equity,
        "Interest Coverage": interest_coverage,
        "Dividend Yield": dividend_yield,
        "PEG": peg,
        "PEGY": pegy,
        "Average FCFF": fcff_average
    }


# =========================================================
# WEIGHTED FUNDAMENTAL SCORE
# =========================================================

def fundamental_score(ratios):

    checks = [
        ("ROE", ratios["ROE"], 15, lambda x: x >= 0.15),
        ("ROA", ratios["ROA"], 10, lambda x: x >= 0.05),
        ("Net Margin", ratios["Net Margin"], 10, lambda x: x >= 0.10),
        ("Revenue Growth", ratios["Revenue Growth"], 10, lambda x: x > 0),
        ("Profit Growth", ratios["Profit Growth"], 10, lambda x: x > 0),
        ("Positive FCFF", ratios["Average FCFF"], 15, lambda x: x > 0),
        ("Debt to Equity", ratios["Debt to Equity"], 10, lambda x: x <= 1),
        ("Current Ratio", ratios["Current Ratio"], 10, lambda x: x >= 1.5),
        ("Interest Coverage", ratios["Interest Coverage"], 10, lambda x: x >= 3)
    ]

    earned = 0
    available_weight = 0
    rows = []

    for name, value, weight, test in checks:

        if value is None:
            rows.append({
                "Check": name,
                "Weight": weight,
                "Result": "Missing data",
                "Points": "Not scored"
            })
            continue

        available_weight += weight

        passed = test(value)

        if passed:
            earned += weight

        rows.append({
            "Check": name,
            "Weight": weight,
            "Result": "Pass" if passed else "Needs attention",
            "Points": weight if passed else 0
        })

    score = (
        earned / available_weight * 100
        if available_weight > 0 else None
    )

    coverage = available_weight

    return score, coverage, rows


# =========================================================
# QUALITATIVE BUSINESS AND THESIS CHECKS
# =========================================================

def assess_business_thesis(answers):

    strengths = []
    deterioration = []
    critical_issues = []

    strength_questions = {
        "Competitive advantage": answers["moat"],
        "Pricing power": answers["pricing"],
        "Strong customer demand": answers["demand"],
        "Consistent market position": answers["market_position"]
    }

    for label, answer in strength_questions.items():

        if answer == "Yes":
            strengths.append(label)

    deterioration_questions = {
        "Declining market share": answers["market_share_decline"],
        "Falling profit margins": answers["margin_decline"],
        "Repeated revenue decline": answers["revenue_decline"],
        "Increasing debt pressure": answers["debt_pressure"],
        "Weak cash-flow trend": answers["cashflow_decline"]
    }

    for label, answer in deterioration_questions.items():

        if answer == "Yes":
            deterioration.append(label)

    if answers["governance"] == "Yes":
        critical_issues.append("Serious governance concerns")

    if answers["regulatory"] == "Yes":
        critical_issues.append("Serious regulatory or legal concerns")

    return strengths, deterioration, critical_issues


# =========================================================
# INPUT FORM
# =========================================================

st.header("1. Company Information")

with st.form("analysis_form"):

    col1, col2, col3 = st.columns(3)

    with col1:
        company = st.text_input("Company Name", "FFC")
        ticker = st.text_input("PSX Ticker", "FFC")

        sector = st.selectbox(
            "Business Type",
            [
                "Non-Financial Company",
                "Bank / Financial Institution",
                "REIT"
            ]
        )

    with col2:
        price = st.number_input(
            "Current Share Price (PKR)",
            min_value=0.01,
            value=500.0
        )

        shares = st.number_input(
            "Shares Outstanding (million)",
            min_value=0.01,
            value=100.0
        )

        dividend = st.number_input(
            "Annual Dividend Per Share (PKR)",
            min_value=0.0,
            value=20.0
        )

    with col3:
        earnings_growth = st.number_input(
            "Expected / Historical Earnings Growth (%)",
            min_value=-100.0,
            max_value=200.0,
            value=10.0
        )

        historical_pe = st.number_input(
            "Historical Median P/E",
            min_value=0.0,
            value=0.0,
            help="Enter 0 if unavailable."
        )

        sector_pe = st.number_input(
            "Sector Median P/E",
            min_value=0.0,
            value=0.0
        )

    peer_pe = st.number_input(
        "Comparable Companies' Median P/E",
        min_value=0.0,
        value=0.0
    )

    st.divider()
    st.subheader("2. Three Years of Financial Data")

    st.caption(
        "Enter all financial amounts in PKR million. "
        "Use consistent accounting periods and definitions."
    )

    years = ["Latest Year", "Previous Year", "Two Years Ago"]

    financial_inputs = {}

    for year in years:

        st.markdown(f"**{year}**")

        c1, c2, c3 = st.columns(3)

        with c1:
            ebit = st.number_input(
                f"{year}: EBIT",
                value=200.0,
                key=f"{year}_ebit"
            )

            tax = st.number_input(
                f"{year}: Effective Tax Rate (%)",
                min_value=0.0,
                max_value=100.0,
                value=29.0,
                key=f"{year}_tax"
            )

        with c2:
            depreciation = st.number_input(
                f"{year}: Depreciation and Amortization",
                min_value=0.0,
                value=30.0,
                key=f"{year}_da"
            )

            capex = st.number_input(
                f"{year}: Capital Expenditure",
                min_value=0.0,
                value=40.0,
                key=f"{year}_capex"
            )

        with c3:
            change_nwc = st.number_input(
                f"{year}: Increase in Net Working Capital",
                value=5.0,
                key=f"{year}_nwc",
                help="Enter a decrease as a negative number."
            )

            financial_inputs[year] = {
                "ebit": ebit,
                "tax": tax,
                "da": depreciation,
                "capex": capex,
                "nwc": change_nwc
            }

    st.divider()
    st.subheader("3. Latest Financial Position")

    c1, c2, c3 = st.columns(3)

    with c1:
        net_income = st.number_input(
            "Latest Net Income (PKR million)",
            value=150.0
        )

        previous_net_income = st.number_input(
            "Previous Net Income (PKR million)",
            value=130.0
        )

        revenue = st.number_input(
            "Latest Revenue (PKR million)",
            min_value=0.0,
            value=1200.0
        )

        previous_revenue = st.number_input(
            "Previous Revenue (PKR million)",
            min_value=0.0,
            value=1100.0
        )

    with c2:
        equity = st.number_input(
            "Latest Shareholders' Equity",
            min_value=0.01,
            value=800.0
        )

        previous_equity = st.number_input(
            "Previous Shareholders' Equity",
            min_value=0.01,
            value=750.0
        )

        assets = st.number_input(
            "Latest Total Assets",
            min_value=0.01,
            value=1500.0
        )

        previous_assets = st.number_input(
            "Previous Total Assets",
            min_value=0.01,
            value=1400.0
        )

    with c3:
        current_assets = st.number_input(
            "Current Assets",
            min_value=0.0,
            value=500.0
        )

        current_liabilities = st.number_input(
            "Current Liabilities",
            min_value=0.0,
            value=300.0
        )

        debt = st.number_input(
            "Interest-Bearing Debt",
            min_value=0.0,
            value=200.0
        )

        cash = st.number_input(
            "Cash and Cash Equivalents",
            min_value=0.0,
            value=100.0
        )

    interest_expense = st.number_input(
        "Annual Interest Expense (PKR million)",
        min_value=0.0,
        value=20.0
    )

    st.divider()
    st.subheader("4. DCF Assumptions")

    c1, c2, c3 = st.columns(3)

    with c1:
        base_growth = st.number_input(
            "Base FCFF Growth (%)",
            min_value=-20.0,
            max_value=50.0,
            value=8.0
        )

        wacc = st.number_input(
            "Base WACC (%)",
            min_value=1.0,
            max_value=50.0,
            value=15.0
        )

    with c2:
        terminal_growth = st.number_input(
            "Terminal Growth (%)",
            min_value=0.0,
            max_value=10.0,
            value=5.0
        )

        mos = st.slider(
            "Margin of Safety (%)",
            10,
            50,
            25,
            step=5
        )

    with c3:
        dcf_weight = st.slider(
            "DCF Weight in Blended Valuation (%)",
            50,
            100,
            70,
            step=5
        )

    st.divider()
    st.subheader("5. Business Quality Assessment")

    st.caption(
        "Answer using evidence from annual reports, industry research "
        "and company performance. Do not guess."
    )

    c1, c2 = st.columns(2)

    with c1:
        moat = st.selectbox(
            "Does the company have a competitive advantage?",
            ["Unknown", "Yes", "No"]
        )

        pricing = st.selectbox(
            "Does it have pricing power?",
            ["Unknown", "Yes", "No"]
        )

        demand = st.selectbox(
            "Is customer demand strong?",
            ["Unknown", "Yes", "No"]
        )

        market_position = st.selectbox(
            "Is its market position consistent?",
            ["Unknown", "Yes", "No"]
        )

    with c2:
        market_share_decline = st.selectbox(
            "Is market share declining?",
            ["Unknown", "Yes", "No"]
        )

        margin_decline = st.selectbox(
            "Are profit margins deteriorating?",
            ["Unknown", "Yes", "No"]
        )

        revenue_decline = st.selectbox(
            "Is revenue declining repeatedly?",
            ["Unknown", "Yes", "No"]
        )

        debt_pressure = st.selectbox(
            "Is debt pressure increasing?",
            ["Unknown", "Yes", "No"]
        )

        cashflow_decline = st.selectbox(
            "Is cash flow deteriorating?",
            ["Unknown", "Yes", "No"]
        )

    governance = st.selectbox(
        "Are there serious governance concerns?",
        ["Unknown", "Yes", "No"]
    )

    regulatory = st.selectbox(
        "Are there serious regulatory or legal concerns?",
        ["Unknown", "Yes", "No"]
    )

    submitted = st.form_submit_button(
        "Analyze Company",
        type="primary",
        use_container_width=True
    )


# =========================================================
# ANALYSIS
# =========================================================

if submitted:

    fcff_values = []

    for year in years:

        item = financial_inputs[year]

        fcff = calculate_fcff(
            item["ebit"],
            item["tax"],
            item["da"],
            item["capex"],
            item["nwc"]
        )

        fcff_values.append(fcff)

    # Average only positive and negative actual annual FCFF values.
    average_fcff = float(np.mean(fcff_values))

    data = {
        "price": price,
        "shares": shares,
        "net_income": net_income,
        "previous_net_income": previous_net_income,
        "revenue": revenue,
        "previous_revenue": previous_revenue,
        "equity": equity,
        "previous_equity": previous_equity,
        "assets": assets,
        "previous_assets": previous_assets,
        "current_assets": current_assets,
        "current_liabilities": current_liabilities,
        "debt": debt,
        "cash": cash,
        "dividend": dividend,
        "earnings_growth": earnings_growth,
        "ebit": financial_inputs["Latest Year"]["ebit"],
        "interest_expense": interest_expense
    }

    ratios = calculate_ratios(data, average_fcff)

    score, coverage, score_rows = fundamental_score(ratios)

    strengths, deterioration, critical_issues = assess_business_thesis({
        "moat": moat,
        "pricing": pricing,
        "demand": demand,
        "market_position": market_position,
        "market_share_decline": market_share_decline,
        "margin_decline": margin_decline,
        "revenue_decline": revenue_decline,
        "debt_pressure": debt_pressure,
        "cashflow_decline": cashflow_decline,
        "governance": governance,
        "regulatory": regulatory
    })

    # DCF and relative valuation
    dcf_scenarios = {}
    relative_value = None
    blended_value = None
    zones = None

    if sector == "Non-Financial Company":

        # Conservative scenario
        conservative = calculate_dcf(
            average_fcff,
            shares,
            cash,
            debt,
            base_growth - 3,
            wacc + 2,
            terminal_growth
        )

        # Base scenario
        base = calculate_dcf(
            average_fcff,
            shares,
            cash,
            debt,
            base_growth,
            wacc,
            terminal_growth
        )

        # Optimistic scenario
        optimistic = calculate_dcf(
            average_fcff,
            shares,
            cash,
            debt,
            base_growth + 3,
            wacc - 1,
            terminal_growth
        )

        dcf_scenarios = {
            "Conservative": conservative,
            "Base": base,
            "Optimistic": optimistic
        }

        relative_value, multiples = get_relative_valuation(
            ratios["EPS"],
            historical_pe if historical_pe > 0 else None,
            sector_pe if sector_pe > 0 else None,
            peer_pe if peer_pe > 0 else None
        )

        if base is not None:

            dcf_value = base["per_share"]

            if relative_value is not None:

                weight = dcf_weight / 100

                blended_value = (
                    dcf_value * weight
                    + relative_value * (1 - weight)
                )

            else:
                blended_value = dcf_value

            zones = calculate_price_zones(
                blended_value,
                mos
            )

    # Save results
    st.session_state["v3_result"] = {
        "company": company,
        "ticker": ticker,
        "sector": sector,
        "price": price,
        "fcff_values": fcff_values,
        "average_fcff": average_fcff,
        "ratios": ratios,
        "score": score,
        "coverage": coverage,
        "score_rows": score_rows,
        "scenarios": dcf_scenarios,
        "relative_value": relative_value,
        "blended_value": blended_value,
        "zones": zones,
        "strengths": strengths,
        "deterioration": deterioration,
        "critical_issues": critical_issues,
        "growth": base_growth,
        "wacc": wacc,
        "terminal_growth": terminal_growth,
        "dcf_weight": dcf_weight
    }


# =========================================================
# DISPLAY RESULTS
# =========================================================

if "v3_result" in st.session_state:

    result = st.session_state["v3_result"]

    st.divider()

    st.header(
        f"Analysis: {result['company']} ({result['ticker']})"
    )

    st.metric(
        "Current Share Price",
        money(result["price"])
    )

    # -----------------------------------------------------
    # FCFF
    # -----------------------------------------------------

    st.subheader("1. Three-Year FCFF Calculation")

    fcff_table = pd.DataFrame({
        "Financial Year": [
            "Latest Year",
            "Previous Year",
            "Two Years Ago"
        ],
        "Calculated FCFF (PKR million)": result["fcff_values"]
    })

    st.dataframe(
        fcff_table,
        use_container_width=True,
        hide_index=True
    )

    st.metric(
        "Average FCFF",
        f"{result['average_fcff']:,.2f} million"
    )

    st.caption(
        "FCFF = EBIT × (1 − tax rate) + depreciation "
        "− capital expenditure − increase in net working capital."
    )

    if any(x <= 0 for x in result["fcff_values"]):
        st.warning(
            "At least one year has zero or negative FCFF. "
            "The average may not represent sustainable cash generation. "
            "Investigate the reason before relying on DCF."
        )

    # -----------------------------------------------------
    # RATIOS
    # -----------------------------------------------------

    st.subheader("2. Financial Ratios")

    rows = []

    for name, value in result["ratios"].items():

        if name in [
            "ROE", "ROA", "Net Margin", "Dividend Yield"
        ]:
            display = percentage(
                value * 100 if value is not None else None
            )

        elif name in [
            "Revenue Growth", "Profit Growth"
        ]:
            display = percentage(value)

        else:
            display = (
                f"{value:,.2f}"
                if value is not None else "N/A"
            )

        rows.append([name, display])

    st.dataframe(
        pd.DataFrame(rows, columns=["Metric", "Result"]),
        use_container_width=True,
        hide_index=True
    )

    # -----------------------------------------------------
    # SCORE
    # -----------------------------------------------------

    st.subheader("3. Weighted Fundamental Score")

    if result["score"] is not None:

        st.metric(
            "Fundamental Score",
            f"{result['score']:.1f}/100"
        )

        st.metric(
            "Data Coverage",
            f"{result['coverage']}/100"
        )

        st.dataframe(
            pd.DataFrame(result["score_rows"]),
            use_container_width=True,
            hide_index=True
        )

        if result["coverage"] < 80:
            st.warning(
                "Data coverage is below 80%. The score is based on "
                "incomplete information and should be treated cautiously."
            )

    else:
        st.warning("Insufficient data to calculate a score.")

    st.caption(
        "The score is a weighted screening tool. It is not a probability "
        "of investment success and does not measure every aspect of business quality."
    )

    # -----------------------------------------------------
    # DCF SCENARIOS
    # -----------------------------------------------------

    st.divider()
    st.subheader("4. DCF Valuation Scenarios")

    if result["sector"] != "Non-Financial Company":

        st.warning(
            "Ordinary FCFF DCF is not applied to banks or REITs. "
            "Use sector-specific valuation methods."
        )

    else:

        scenario_rows = []

        for name, value in result["scenarios"].items():

            scenario_rows.append({
                "Scenario": name,
                "Intrinsic Value Per Share": (
                    round(value["per_share"], 2)
                    if value is not None else None
                )
            })

        st.dataframe(
            pd.DataFrame(scenario_rows),
            use_container_width=True,
            hide_index=True
        )

        if result["blended_value"] is not None:

            st.metric(
                "Blended Fair Value",
                money(result["blended_value"])
            )

            st.metric(
                "Relative P/E Value",
                money(result["relative_value"])
            )

            st.caption(
                f"DCF weight: {result['dcf_weight']}%. "
                f"Relative valuation weight: {100-result['dcf_weight']}%."
            )

            # -------------------------------------------------
            # SENSITIVITY ANALYSIS
            # -------------------------------------------------

            st.subheader("5. DCF Sensitivity Analysis")

            sensitivity = []

            for growth in [
                result["growth"] - 2,
                result["growth"],
                result["growth"] + 2
            ]:

                row = {"FCFF Growth": f"{growth:.1f}%"}

                for discount in [
                    result["wacc"] - 2,
                    result["wacc"],
                    result["wacc"] + 2
                ]:

                    value = calculate_dcf(
                        result["average_fcff"],
                        shares,
                        cash,
                        debt,
                        growth,
                        discount,
                        result["terminal_growth"]
                    )

                    row[f"WACC {discount:.1f}%"] = (
                        round(value["per_share"], 2)
                        if value is not None else None
                    )

                sensitivity.append(row)

            st.dataframe(
                pd.DataFrame(sensitivity),
                use_container_width=True,
                hide_index=True
            )

            st.caption(
                "This table shows how the DCF estimate changes when "
                "growth and discount-rate assumptions change."
            )

        else:
            st.error(
                "DCF valuation unavailable. Check FCFF and assumptions."
            )

    # -----------------------------------------------------
    # PRICE ZONES
    # -----------------------------------------------------

    st.divider()
    st.subheader("6. Price Zones")

    if result["zones"] is not None:

        zones = result["zones"]

        zone_table = pd.DataFrame([
            ["Strong Buy", zones["strong_buy"]],
            ["Accumulate", zones["accumulate"]],
            ["Fair Value / Hold", zones["hold"]],
            ["Avoid New Buying", zones["avoid"]],
            ["Review Selling", zones["review_sell"]]
        ], columns=["Zone", "Price (PKR)"])

        zone_table["Price (PKR)"] = zone_table["Price (PKR)"].map(
            lambda x: f"{x:,.2f}"
        )

        st.dataframe(
            zone_table,
            use_container_width=True,
            hide_index=True
        )

        assessment = price_assessment(
            result["price"],
            zones
        )

        st.info(f"Valuation Assessment: **{assessment}**")

    else:
        st.warning("Price zones cannot be calculated.")

    # -----------------------------------------------------
    # BUSINESS QUALITY
    # -----------------------------------------------------

    st.divider()
    st.subheader("7. Business Quality and Competitive Advantage")

    if result["strengths"]:

        st.write("**Positive business characteristics reported:**")

        for item in result["strengths"]:
            st.write(f"- {item}")

    else:
        st.write("No competitive advantages were confirmed.")

    if result["deterioration"]:

        st.warning("**Potential business deterioration:**")

        for item in result["deterioration"]:
            st.write(f"- {item}")

    else:
        st.write("No deterioration was reported in the selected checks.")

    if result["critical_issues"]:

        st.error("**Critical issues requiring investigation:**")

        for item in result["critical_issues"]:
            st.write(f"- {item}")

    # -----------------------------------------------------
    # SEPARATE SELLING ASSESSMENTS
    # -----------------------------------------------------

    st.divider()
    st.subheader("8. Separate Selling Assessments")

    valuation_sell = (
        result["zones"] is not None
        and result["price"] > result["zones"]["review_sell"]
    )

    thesis_sell = (
        len(result["deterioration"]) >= 2
        or len(result["critical_issues"]) >= 1
    )

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("**Valuation-based selling review**")

        if valuation_sell:
            st.warning(
                "The share price is significantly above the estimated "
                "fair value. Review whether the valuation leaves enough upside."
            )
        else:
            st.write(
                "The current valuation does not trigger this selling threshold."
            )

    with col2:

        st.markdown("**Fundamental-based selling review**")

        if thesis_sell:
            st.error(
                "Multiple deterioration signals or a critical issue were reported. "
                "Reassess the original investment thesis."
            )
        else:
            st.write(
                "The entered information does not trigger the fundamental "
                "deterioration threshold."
            )

    st.caption(
        "These are review triggers, not automatic sell orders. "
        "Confirm the underlying facts before making a decision."
    )

    # -----------------------------------------------------
    # AI EXPLANATION
    # -----------------------------------------------------

    st.divider()
    st.subheader("9. AI Explanation")

    if st.button("Generate AI Explanation"):

        try:
            api_key = st.secrets.get("GROQ_API_KEY", "")
            model = st.secrets.get(
                "GROQ_MODEL",
                "openai/gpt-oss-120b"
            )
        except Exception:
            api_key = ""
            model = "openai/gpt-oss-120b"

        if not api_key:
            st.error("Configure GROQ_API_KEY in Streamlit Secrets.")

        elif Groq is None:
            st.error("Install the Groq package in requirements.txt.")

        else:

            try:

                client = Groq(api_key=api_key)

                prompt = f"""
Analyze the following PSX company information.

Company: {result['company']}
Ticker: {result['ticker']}
Sector: {result['sector']}

Current price: {result['price']}

FCFF values: {result['fcff_values']}
Average FCFF: {result['average_fcff']}

Financial ratios: {result['ratios']}

Fundamental score: {result['score']}
Data coverage: {result['coverage']}

DCF scenarios: {result['scenarios']}
Relative valuation: {result['relative_value']}
Blended fair value: {result['blended_value']}

Business strengths: {result['strengths']}
Deterioration signals: {result['deterioration']}
Critical issues: {result['critical_issues']}

Rules:
- Do not invent or change figures.
- Do not recalculate intrinsic value.
- Explain assumptions and risks.
- Separate valuation risk from business deterioration.
- Explain missing information.
- Do not give guaranteed buy or sell instructions.
- Use simple English suitable for a beginner.
"""

                with st.spinner("Generating explanation..."):

                    response = client.chat.completions.create(
                        model=model,
                        messages=[
                            {
                                "role": "system",
                                "content": (
                                    "You are a careful PSX financial research "
                                    "assistant. Explain results objectively."
                                )
                            },
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        temperature=0.2,
                        max_tokens=1500
                    )

                st.markdown(
                    response.choices[0].message.content
                )

            except Exception as error:
                st.error(f"AI error: {error}")

    # -----------------------------------------------------
    # RESET
    # -----------------------------------------------------

    st.divider()

    if st.button("Clear Analysis / Start Again"):
        del st.session_state["v3_result"]
        st.rerun()


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "PSX Stock Analyzer V3 | Educational research tool. "
    "Verify company financial statements and assumptions independently."
)
