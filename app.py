
import streamlit as st
import pandas as pd
import numpy as np
from statistics import median

# =========================================================
# PSX STOCK ANALYZER - IMPROVED VERSION
# =========================================================

st.set_page_config(
    page_title="PSX Stock Analyzer",
    page_icon="📊",
    layout="wide"
)

st.title("PSX Stock Analyzer")
st.caption("Multi-year financial analysis, scenario DCF and valuation checks.")

st.warning(
    "Research tool, not a guaranteed investment predictor. "
    "Results depend on the quality of the data and assumptions entered."
)


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


def pct_change(current, previous):
    if previous is None or previous == 0:
        return None
    return (current / previous - 1) * 100


def fmt(value, decimals=2):
    if value is None or not np.isfinite(value):
        return "N/A"
    return f"{value:,.{decimals}f}"


def fmt_pct(value):
    if value is None or not np.isfinite(value):
        return "N/A"
    return f"{value:.2f}%"


def calculate_fcff(ebit, tax_rate, depreciation, capex, change_nwc):
    """
    FCFF = EBIT(1 - tax rate) + D&A - CapEx - change in NWC

    All inputs must use the same currency unit.
    """
    if ebit is None:
        return None

    tax = max(0, min(tax_rate, 100)) / 100

    return (
        ebit * (1 - tax)
        + depreciation
        - capex
        - change_nwc
    )


def calculate_dcf(
    starting_fcff,
    growth,
    wacc,
    terminal_growth,
    cash,
    debt,
    shares,
    years=5
):
    """
    FCFF DCF.
    Enterprise value = PV of forecast FCFF + PV of terminal value.
    Equity value = enterprise value + cash - debt.
    """

    if starting_fcff is None or starting_fcff <= 0:
        return None

    if shares <= 0:
        return None

    if wacc <= terminal_growth:
        return None

    if wacc <= -100 or growth <= -100:
        return None

    g = growth / 100
    discount = wacc / 100
    terminal = terminal_growth / 100

    pv_forecast = 0
    projected = []

    for year in range(1, years + 1):
        fcff = starting_fcff * ((1 + g) ** year)
        pv = fcff / ((1 + discount) ** year)

        projected.append(fcff)
        pv_forecast += pv

    final_fcff = projected[-1]

    terminal_value = (
        final_fcff * (1 + terminal)
        / (discount - terminal)
    )

    pv_terminal = terminal_value / ((1 + discount) ** years)

    enterprise_value = pv_forecast + pv_terminal
    equity_value = enterprise_value + cash - debt
    value_per_share = equity_value / shares

    if not np.isfinite(value_per_share):
        return None

    return {
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "value_per_share": value_per_share,
        "pv_forecast": pv_forecast,
        "pv_terminal": pv_terminal,
        "terminal_share": (
            pv_terminal / enterprise_value * 100
            if enterprise_value > 0 else None
        )
    }


def build_price_zones(intrinsic_value, mos):
    if intrinsic_value is None or intrinsic_value <= 0:
        return None

    return {
        "Strong Buy": intrinsic_value * (1 - mos / 100),
        "Accumulate": intrinsic_value * 0.90,
        "Fair Value": intrinsic_value,
        "Avoid New Buying": intrinsic_value * 1.15,
        "Consider Selling": intrinsic_value * 1.30
    }


def get_price_assessment(price, zones):
    if zones is None:
        return "Not available"

    if price <= zones["Strong Buy"]:
        return "Strong Buy valuation zone"

    if price <= zones["Accumulate"]:
        return "Accumulate valuation zone"

    if price <= zones["Fair Value"]:
        return "Fair value zone"

    if price <= zones["Avoid New Buying"]:
        return "Avoid new buying"

    if price <= zones["Consider Selling"]:
        return "Overvalued - review position"

    return "Significantly overvalued - consider selling"


def weighted_score(items):
    """
    Each item:
    name, value, weight, pass_condition, warning_condition

    Missing metrics are excluded from the denominator.
    """
    total_weight = 0
    earned_weight = 0
    detail = []

    for item in items:
        name, value, weight, condition, explanation = item

        if value is None or not np.isfinite(value):
            detail.append({
                "Metric": name,
                "Result": "Not available",
                "Weight": weight,
                "Reason": "Missing data"
            })
            continue

        total_weight += weight
        passed = condition(value)

        if passed:
            earned_weight += weight

        detail.append({
            "Metric": name,
            "Result": "Pass" if passed else "Needs attention",
            "Weight": weight,
            "Reason": explanation
        })

    if total_weight == 0:
        return None, detail

    return earned_weight / total_weight * 100, detail


# =========================================================
# INPUTS
# =========================================================

st.header("1. Company information")

with st.form("analysis_form"):

    c1, c2, c3 = st.columns(3)

    with c1:
        company = st.text_input("Company name", "FFC")
        ticker = st.text_input("PSX ticker", "FFC")
        sector = st.selectbox(
            "Company type",
            [
                "Non-financial company",
                "Bank / Financial institution",
                "REIT"
            ]
        )

    with c2:
        price = st.number_input(
            "Current share price (PKR)",
            min_value=0.0,
            value=400.0
        )
        shares = st.number_input(
            "Weighted average shares (millions)",
            min_value=0.0,
            value=1000.0
        )
        dividend = st.number_input(
            "Annual dividend per share (PKR)",
            min_value=0.0,
            value=20.0
        )

    with c3:
        cash = st.number_input(
            "Cash and cash equivalents (PKR million)",
            min_value=0.0,
            value=10000.0
        )
        debt = st.number_input(
            "Interest-bearing debt (PKR million)",
            min_value=0.0,
            value=5000.0
        )
        mos = st.slider(
            "Margin of safety (%)",
            10, 50, 25, 5
        )

    st.divider()
    st.subheader("Three years of financial information")

    st.caption(
        "Enter Year 1 as the oldest year and Year 3 as the latest year. "
        "Use consistent PKR million units."
    )

    years = ["Year 1 - Oldest", "Year 2", "Year 3 - Latest"]
    financials = {}

    for i, year in enumerate(years):
        st.markdown(f"**{year}**")
        a, b, c = st.columns(3)

        with a:
            revenue = st.number_input(
                f"Revenue {i+1}",
                value=float([100000, 110000, 120000][i]),
                key=f"revenue_{i}"
            )
            ebit = st.number_input(
                f"EBIT {i+1}",
                value=float([18000, 20000, 22000][i]),
                key=f"ebit_{i}"
            )
            net_income = st.number_input(
                f"Net income {i+1}",
                value=float([12000, 14000, 16000][i]),
                key=f"net_income_{i}"
            )

        with b:
            depreciation = st.number_input(
                f"Depreciation and amortization {i+1}",
                min_value=0.0,
                value=float([3000, 3200, 3500][i]),
                key=f"depreciation_{i}"
            )
            capex = st.number_input(
                f"Capital expenditure {i+1}",
                min_value=0.0,
                value=float([4000, 4500, 5000][i]),
                key=f"capex_{i}"
            )
            change_nwc = st.number_input(
                f"Change in net working capital {i+1}",
                value=float([500, 600, 700][i]),
                key=f"nwc_{i}",
                help="An increase in NWC is entered as a positive number."
            )

        with c:
            tax_rate = st.number_input(
                f"Effective tax rate (%) {i+1}",
                min_value=0.0,
                max_value=100.0,
                value=29.0,
                key=f"tax_{i}"
            )
            equity = st.number_input(
                f"Shareholders' equity {i+1}",
                min_value=0.0,
                value=float([60000, 65000, 70000][i]),
                key=f"equity_{i}"
            )
            assets = st.number_input(
                f"Total assets {i+1}",
                min_value=0.0,
                value=float([100000, 110000, 120000][i]),
                key=f"assets_{i}"
            )

        financials[i] = {
            "revenue": revenue,
            "ebit": ebit,
            "net_income": net_income,
            "depreciation": depreciation,
            "capex": capex,
            "change_nwc": change_nwc,
            "tax_rate": tax_rate,
            "equity": equity,
            "assets": assets
        }

    st.divider()
    st.subheader("Valuation assumptions")

    a, b, c = st.columns(3)

    with a:
        conservative_growth = st.number_input(
            "Conservative FCFF growth (%)",
            value=3.0,
            min_value=-20.0,
            max_value=50.0
        )
        base_growth = st.number_input(
            "Base FCFF growth (%)",
            value=7.0,
            min_value=-20.0,
            max_value=50.0
        )
        optimistic_growth = st.number_input(
            "Optimistic FCFF growth (%)",
            value=11.0,
            min_value=-20.0,
            max_value=50.0
        )

    with b:
        conservative_wacc = st.number_input(
            "Conservative WACC (%)",
            value=17.0,
            min_value=1.0,
            max_value=50.0
        )
        base_wacc = st.number_input(
            "Base WACC (%)",
            value=15.0,
            min_value=1.0,
            max_value=50.0
        )
        optimistic_wacc = st.number_input(
            "Optimistic WACC (%)",
            value=13.0,
            min_value=1.0,
            max_value=50.0
        )

    with c:
        terminal_growth = st.number_input(
            "Terminal growth (%)",
            value=4.0,
            min_value=0.0,
            max_value=10.0
        )
        historical_pe = st.number_input(
            "Historical normal P/E (optional; 0 = unavailable)",
            min_value=0.0,
            value=0.0
        )
        sector_pe = st.number_input(
            "Sector comparable P/E (optional; 0 = unavailable)",
            min_value=0.0,
            value=0.0
        )

    st.caption(
        "Historical and sector P/E must be based on comparable, "
        "reliable information. Do not enter arbitrary multiples."
    )

    submitted = st.form_submit_button(
        "Analyze company",
        type="primary",
        use_container_width=True
    )


# =========================================================
# ANALYSIS
# =========================================================

if submitted:

    errors = []

    if not company.strip() or not ticker.strip():
        errors.append("Company name and ticker are required.")

    if price <= 0:
        errors.append("Share price must be greater than zero.")

    if shares <= 0:
        errors.append("Shares must be greater than zero.")

    if base_wacc <= terminal_growth:
        errors.append("Base WACC must be greater than terminal growth.")

    if conservative_wacc <= terminal_growth:
        errors.append("Conservative WACC must be greater than terminal growth.")

    if optimistic_wacc <= terminal_growth:
        errors.append("Optimistic WACC must be greater than terminal growth.")

    if not (
        conservative_growth <= base_growth <= optimistic_growth
    ):
        errors.append(
            "Growth assumptions must be ordered from conservative to optimistic."
        )

    if errors:
        for error in errors:
            st.error(error)

    else:

        # -------------------------------------------------
        # Calculate FCFF for each year
        # -------------------------------------------------

        fcff_values = []

        for i in range(3):
            f = financials[i]

            fcff = calculate_fcff(
                f["ebit"],
                f["tax_rate"],
                f["depreciation"],
                f["capex"],
                f["change_nwc"]
            )

            fcff_values.append(fcff)

        normalized_fcff = median(fcff_values)

        latest = financials[2]
        previous = financials[1]
        oldest = financials[0]

        # -------------------------------------------------
        # Ratios
        # -------------------------------------------------

        average_equity = (
            latest["equity"] + previous["equity"]
        ) / 2

        average_assets = (
            latest["assets"] + previous["assets"]
        ) / 2

        eps = latest["net_income"] / shares

        pe = div(price, eps)

        roe = div(latest["net_income"], average_equity)

        roa = div(latest["net_income"], average_assets)

        margin = div(
            latest["net_income"],
            latest["revenue"]
        )

        revenue_growth = pct_change(
            latest["revenue"],
            previous["revenue"]
        )

        profit_growth = pct_change(
            latest["net_income"],
            previous["net_income"]
        )

        dividend_yield = div(dividend, price)

        earnings_growth = None

        if oldest["net_income"] > 0 and latest["net_income"] > 0:
            earnings_growth = (
                (latest["net_income"] / oldest["net_income"]) ** 0.5 - 1
            ) * 100

        peg = None

        if pe is not None and earnings_growth is not None and earnings_growth > 0:
            peg = pe / earnings_growth

        pegy = None

        if (
            peg is not None
            and dividend_yield is not None
        ):
            pegy = pe / (
                earnings_growth + dividend_yield * 100
            )

        # -------------------------------------------------
        # Fundamental score with weights
        # -------------------------------------------------

        score_items = [
            (
                "ROE",
                roe,
                20,
                lambda x: x >= 0.15,
                "Target ROE >= 15%"
            ),
            (
                "ROA",
                roa,
                10,
                lambda x: x >= 0.05,
                "Target ROA >= 5%"
            ),
            (
                "Net profit margin",
                margin,
                15,
                lambda x: x >= 0.10,
                "Target margin >= 10%"
            ),
            (
                "Revenue growth",
                None if revenue_growth is None else revenue_growth / 100,
                15,
                lambda x: x > 0,
                "Positive revenue growth preferred"
            ),
            (
                "Profit growth",
                None if profit_growth is None else profit_growth / 100,
                15,
                lambda x: x > 0,
                "Positive profit growth preferred"
            ),
            (
                "FCFF",
                normalized_fcff,
                15,
                lambda x: x > 0,
                "Positive normalized FCFF preferred"
            ),
            (
                "Debt burden",
                div(debt, latest["equity"]),
                10,
                lambda x: x <= 1,
                "Debt/equity <= 1 used as a basic screening threshold"
            )
        ]

        score, score_detail = weighted_score(score_items)

        # -------------------------------------------------
        # DCF scenarios
        # -------------------------------------------------

        scenarios = {}

        if sector == "Non-financial company":

            scenarios["Conservative"] = calculate_dcf(
                normalized_fcff,
                conservative_growth,
                conservative_wacc,
                terminal_growth,
                cash,
                debt,
                shares
            )

            scenarios["Base"] = calculate_dcf(
                normalized_fcff,
                base_growth,
                base_wacc,
                terminal_growth,
                cash,
                debt,
                shares
            )

            scenarios["Optimistic"] = calculate_dcf(
                normalized_fcff,
                optimistic_growth,
                optimistic_wacc,
                terminal_growth,
                cash,
                debt,
                shares
            )

        # -------------------------------------------------
        # Relative valuation
        # -------------------------------------------------

        normalized_eps = median([
            financials[0]["net_income"] / shares,
            financials[1]["net_income"] / shares,
            financials[2]["net_income"] / shares
        ])

        valid_multiples = [
            x for x in [historical_pe, sector_pe]
            if x > 0
        ]

        relative_value = None

        if normalized_eps > 0 and valid_multiples:
            relative_value = normalized_eps * median(valid_multiples)

        # -------------------------------------------------
        # Blended valuation
        # -------------------------------------------------

        base_dcf = scenarios.get("Base")

        blended_value = None

        if base_dcf is not None:

            if relative_value is not None and relative_value > 0:

                # Equal weighting is a starting assumption,
                # not a universal rule.
                blended_value = (
                    base_dcf["value_per_share"] * 0.60
                    + relative_value * 0.40
                )

            else:
                blended_value = base_dcf["value_per_share"]

        zones = build_price_zones(blended_value, mos)

        price_assessment = get_price_assessment(price, zones)

        # -------------------------------------------------
        # Fundamental deterioration warnings
        # -------------------------------------------------

        warnings = []

        if latest["net_income"] < 0:
            warnings.append("Latest year shows a net loss.")

        if latest["revenue"] < previous["revenue"]:
            warnings.append("Revenue declined in the latest year.")

        if (
            latest["net_income"] < previous["net_income"]
            and previous["net_income"] < oldest["net_income"]
        ):
            warnings.append("Profit has declined for two consecutive years.")

        if fcff_values[-1] < 0:
            warnings.append("Latest year's FCFF is negative.")

        if fcff_values[-1] < 0 and fcff_values[-2] < 0:
            warnings.append("FCFF was negative for two consecutive years.")

        if roe is not None and roe < 0.08:
            warnings.append("ROE is below 8%.")

        if normalized_fcff <= 0:
            warnings.append(
                "Normalized FCFF is zero or negative; DCF valuation is unavailable."
            )

        if relative_value is None:
            warnings.append(
                "Relative valuation is unavailable. Historical and sector P/E were not both sufficiently supplied."
            )

        # -------------------------------------------------
        # Save result
        # -------------------------------------------------

        st.session_state["result"] = {
            "company": company,
            "ticker": ticker,
            "sector": sector,
            "price": price,
            "fcff": fcff_values,
            "normalized_fcff": normalized_fcff,
            "ratios": {
                "EPS": eps,
                "P/E": pe,
                "ROE": roe,
                "ROA": roa,
                "Net profit margin": margin,
                "Revenue growth": revenue_growth,
                "Profit growth": profit_growth,
                "Dividend yield": dividend_yield,
                "PEG": peg,
                "PEGY": pegy
            },
            "score": score,
            "score_detail": score_detail,
            "scenarios": scenarios,
            "relative_value": relative_value,
            "blended_value": blended_value,
            "zones": zones,
            "price_assessment": price_assessment,
            "warnings": warnings,
            "normalized_eps": normalized_eps,
            "sensitivity_wacc": base_wacc,
            "sensitivity_growth": base_growth,
            "sensitivity_terminal": terminal_growth,
            "sensitivity_cash": cash,
            "sensitivity_debt": debt,
            "sensitivity_shares": shares
        }


# =========================================================
# RESULTS
# =========================================================

if "result" in st.session_state:

    result = st.session_state["result"]

    st.divider()
    st.header(
        f"2. Results: {result['company']} ({result['ticker']})"
    )

    a, b, c = st.columns(3)

    a.metric("Current price", f"PKR {result['price']:,.2f}")

    if result["score"] is not None:
        b.metric("Fundamental score", f"{result['score']:.1f}/100")
    else:
        b.metric("Fundamental score", "N/A")

    c.metric("Price assessment", result["price_assessment"])

    # -----------------------------------------------------
    # RATIOS
    # -----------------------------------------------------

    st.subheader("Financial ratios")

    ratio_rows = []

    for name, value in result["ratios"].items():

        if name in [
            "ROE",
            "ROA",
            "Net profit margin",
            "Dividend yield"
        ]:
            display_value = fmt_pct(
                value * 100 if value is not None else None
            )
        elif name in ["Revenue growth", "Profit growth"]:
            display_value = fmt_pct(value)
        else:
            display_value = fmt(value)

        ratio_rows.append({
            "Metric": name,
            "Result": display_value
        })

    st.dataframe(
        pd.DataFrame(ratio_rows),
        use_container_width=True,
        hide_index=True
    )

    # -----------------------------------------------------
    # FCFF
    # -----------------------------------------------------

    st.subheader("Three-year FCFF analysis")

    fcff_table = pd.DataFrame({
        "Year": ["Oldest", "Middle", "Latest"],
        "Calculated FCFF (PKR million)": result["fcff"]
    })

    st.dataframe(
        fcff_table,
        use_container_width=True,
        hide_index=True
    )

    st.metric(
        "Normalized FCFF",
        f"PKR {result['normalized_fcff']:,.2f} million"
    )

    st.caption(
        "The median of three years is used to reduce the effect of an unusual year. "
        "This is a simple normalization method, not a substitute for reviewing "
        "the reasons behind unusual cash flows."
    )

    # -----------------------------------------------------
    # SCORE
    # -----------------------------------------------------

    st.subheader("Weighted fundamental score")

    if result["score"] is not None:

        st.progress(int(result["score"]))

        st.write(f"**{result['score']:.1f}/100**")

        st.dataframe(
            pd.DataFrame(result["score_detail"]),
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "This score uses screening thresholds, not a complete business-quality "
            "or competitive-advantage assessment. Missing metrics are excluded."
        )

    # -----------------------------------------------------
    # DCF
    # -----------------------------------------------------

    st.divider()
    st.subheader("3. DCF valuation")

    if result["sector"] != "Non-financial company":

        st.warning(
            "Ordinary FCFF DCF is not applied to banks or REITs. "
            "They require sector-specific valuation methods."
        )

    else:

        scenario_rows = []

        for name, data in result["scenarios"].items():

            scenario_rows.append({
                "Scenario": name,
                "Intrinsic value per share": (
                    data["value_per_share"] if data else None
                ),
                "Enterprise value (PKR million)": (
                    data["enterprise_value"] if data else None
                ),
                "Terminal value share (%)": (
                    data["terminal_share"] if data else None
                )
            })

        st.dataframe(
            pd.DataFrame(scenario_rows),
            use_container_width=True,
            hide_index=True
        )

        if result["scenarios"]["Base"]:

            base = result["scenarios"]["Base"]

            a, b, c = st.columns(3)

            a.metric(
                "Base DCF value",
                f"PKR {base['value_per_share']:,.2f}"
            )

            b.metric(
                "Relative value",
                (
                    f"PKR {result['relative_value']:,.2f}"
                    if result["relative_value"] is not None
                    else "Not available"
                )
            )

            c.metric(
                "Blended value",
                (
                    f"PKR {result['blended_value']:,.2f}"
                    if result["blended_value"] is not None
                    else "Not available"
                )
            )

            if base["terminal_share"] is not None and base["terminal_share"] > 75:
                st.warning(
                    "More than 75% of enterprise value comes from terminal value. "
                    "The DCF is highly sensitive to long-term assumptions."
                )

       # -----------------------------------------------------
    # SENSITIVITY
    # -----------------------------------------------------

    st.subheader("4. DCF sensitivity analysis")

    if result["sector"] == "Non-financial company":

        center_wacc = result["sensitivity_wacc"]
        center_growth = result["sensitivity_growth"]
        center_terminal = result["sensitivity_terminal"]

        sensitivity_rows = []

        for w in [
            center_wacc - 2,
            center_wacc - 1,
            center_wacc,
            center_wacc + 1,
            center_wacc + 2
        ]:

            row = {"WACC": f"{w:.1f}%"}

            for g in [
                center_growth - 2,
                center_growth - 1,
                center_growth,
                center_growth + 1,
                center_growth + 2
            ]:

                sensitivity = calculate_dcf(
                    result["normalized_fcff"],
                    g,
                    w,
                    center_terminal,
                    result["sensitivity_cash"],
                    result["sensitivity_debt"],
                    result["sensitivity_shares"]
                )

                row[f"Growth {g:.1f}%"] = (
                    round(sensitivity["value_per_share"], 2)
                    if sensitivity else None
                )

            sensitivity_rows.append(row)

        st.dataframe(
            pd.DataFrame(sensitivity_rows),
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Sensitivity analysis uses the actual base-case assumptions "
            "entered for this company."
        )
    # -----------------------------------------------------
    # PRICE ZONES
    # -----------------------------------------------------

    st.subheader("5. Price zones")

    if result["zones"]:

        zone_rows = [
            {"Zone": key, "Price (PKR)": value}
            for key, value in result["zones"].items()
        ]

        st.dataframe(
            pd.DataFrame(zone_rows),
            use_container_width=True,
            hide_index=True
        )

        st.info(
            "Price zones are based on the blended valuation, where available. "
            "The margin-of-safety thresholds are policy choices and need backtesting."
        )

    else:
        st.warning("A reliable positive intrinsic value could not be calculated.")

    # -----------------------------------------------------
    # SELLING CHECKS
    # -----------------------------------------------------

    st.divider()
    st.subheader("6. Separate selling checks")

    st.markdown("**Valuation-based warning**")

    if (
        result["blended_value"] is not None
        and result["price"] > result["blended_value"] * 1.30
    ):
        st.warning(
            "The current price is more than 30% above the estimated blended value. "
            "Review valuation and position size."
        )
    else:
        st.write(
            "The available valuation does not trigger the 30% overvaluation warning."
        )

    st.markdown("**Fundamental deterioration warnings**")

    if result["warnings"]:
        for warning in result["warnings"]:
            st.warning(warning)
    else:
        st.success(
            "No warning was triggered by the limited fundamental checks."
        )

    st.caption(
        "These checks do not establish that a company's competitive advantage "
        "has strengthened or weakened. That requires additional industry, "
        "competitor, management and business research."
    )

    # -----------------------------------------------------
    # DATA QUALITY
    # -----------------------------------------------------

    st.divider()
    st.subheader("7. Data and model limitations")

    st.write(
        "- Financial figures are manually entered and have not been independently verified."
    )
    st.write(
        "- The model uses only three years of FCFF, not a full business-cycle history."
    )
    st.write(
        "- Historical and sector P/E are supplied by the user."
    )
    st.write(
        "- Relative valuation is based on median P/E if both multiples are provided."
    )
    st.write(
        "- The fundamental score is a screening tool, not a measure of competitive advantage."
    )
    st.write(
        "- The price zones have not yet been validated through historical backtesting."
    )

    st.divider()

    if st.button("Clear analysis and start again"):
        del st.session_state["result"]
        st.rerun()


st.divider()

st.caption(
    "PSX Stock Analyzer | Educational research tool. "
    "Verify all financial data against original company reports."
)
