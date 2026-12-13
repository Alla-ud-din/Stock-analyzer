import math
import json
import streamlit as st

st.set_page_config(page_title="PSX Stock Analyzer", page_icon="📊", layout="wide")

# -----------------------------
# Helpers
# -----------------------------
def safe_div(a, b):
    if a is None or b in (None, 0):
        return None
    return a / b

def fmt_money(x):
    return "N/A" if x is None or not math.isfinite(x) else f"Rs. {x:,.2f}"

def fmt_pct(x):
    return "N/A" if x is None or not math.isfinite(x) else f"{x * 100:.1f}%"

def fmt_multiple(x):
    return "N/A" if x is None or not math.isfinite(x) else f"{x:.2f}x"

def dcf_fcff(base_fcff, growth, wacc, terminal_growth, years, cash, debt, shares):
    """Two-stage FCFF DCF. FCFF and balance-sheet figures are in Rs. million."""
    if base_fcff is None or base_fcff <= 0:
        return None, "Normalized FCFF must be positive."
    if wacc <= terminal_growth:
        return None, "WACC must be greater than terminal growth."
    if shares <= 0:
        return None, "Shares outstanding must be greater than zero."

    pv_forecast = 0.0
    for year in range(1, years + 1):
        projected_fcff = base_fcff * ((1 + growth) ** year)
        pv_forecast += projected_fcff / ((1 + wacc) ** year)

    terminal_fcff = base_fcff * ((1 + growth) ** years) * (1 + terminal_growth)
    terminal_value = terminal_fcff / (wacc - terminal_growth)
    pv_terminal = terminal_value / ((1 + wacc) ** years)

    enterprise_value = pv_forecast + pv_terminal
    equity_value = enterprise_value + cash - debt
    value_per_share = equity_value / shares
    if not math.isfinite(value_per_share):
        return None, "The DCF produced an invalid result."
    return value_per_share, None

def calculate_score(metrics):
    """Weighted score normalized only over metrics that are actually available."""
    rules = [
        ("roe", 20, lambda x: 20 if x >= .15 else 12 if x >= .10 else 5 if x > 0 else 0),
        ("net_margin", 15, lambda x: 15 if x >= .15 else 10 if x >= .08 else 5 if x > 0 else 0),
        ("revenue_growth", 15, lambda x: 15 if x >= .10 else 10 if x >= .03 else 5 if x >= 0 else 0),
        ("fcf_positive", 20, lambda x: 20 if x else 0),
        ("debt_equity", 15, lambda x: 15 if x <= .5 else 10 if x <= 1 else 5 if x <= 2 else 0),
        ("current_ratio", 15, lambda x: 15 if x >= 1.5 else 10 if x >= 1 else 5 if x >= .75 else 0),
    ]
    earned, available = 0.0, 0.0
    for key, weight, fn in rules:
        value = metrics.get(key)
        if value is not None:
            earned += fn(value)
            available += weight
    if available == 0:
        return None, 0
    return round(earned / available * 100, 1), round(available, 1)

# -----------------------------
# Header
# -----------------------------
st.title("📊 PSX Stock Analyzer")
st.caption("Version 2 · Manual financial data entry · Educational research tool")
st.info(
    "Enter verified figures from company reports. This app does not fetch live PSX prices or financial statements. "
    "DCF outputs are estimates, not exact values or guaranteed targets."
)

with st.sidebar:
    st.header("Company")
    ticker = st.text_input("PSX ticker", value="FFC").strip().upper()
    company = st.text_input("Company name", value="Fauji Fertilizer Company")
    business_type = st.selectbox(
        "Business type",
        ["Non-financial company", "Bank / financial institution", "REIT / property trust", "Other / unsure"],
        help="The FCFF DCF below is designed for non-financial operating companies. Banks and REITs need different valuation methods."
    )
    st.divider()
    st.subheader("DCF assumptions — non-financial companies")
    forecast_years = st.selectbox("Forecast period", [5, 7, 10], index=0)
    wacc = st.number_input("WACC / required return (%)", min_value=5.0, max_value=30.0, value=15.0, step=0.5) / 100
    terminal_growth = st.number_input("Long-term growth (%)", min_value=0.0, max_value=6.0, value=3.0, step=0.5) / 100
    margin_safety = st.slider("Margin of safety (%)", min_value=10, max_value=50, value=25, step=5) / 100
    st.caption("WACC should reflect the company's risk and financing mix. Long-term growth should normally be conservative and below WACC.")

st.header("1. Company and market information")
a, b, c = st.columns(3)
with a:
    price = st.number_input("Current share price (Rs.)", min_value=0.0, value=450.0, step=1.0)
    eps = st.number_input("TTM EPS (Rs.)", value=50.0, step=0.5)
    dividend_per_share = st.number_input("Annual dividend per share (Rs.)", min_value=0.0, value=20.0, step=0.5)
with b:
    revenue = st.number_input("Latest annual revenue (Rs. million)", min_value=0.0, value=150000.0, step=1000.0)
    previous_revenue = st.number_input("Previous annual revenue (Rs. million)", min_value=0.0, value=140000.0, step=1000.0)
    net_income = st.number_input("Latest annual net income (Rs. million)", value=18000.0, step=500.0)
with c:
    total_equity = st.number_input("Total shareholders' equity (Rs. million)", min_value=0.0, value=75000.0, step=1000.0)
    total_assets = st.number_input("Total assets (Rs. million)", min_value=0.0, value=150000.0, step=1000.0)
    total_debt = st.number_input("Total debt (Rs. million)", min_value=0.0, value=20000.0, step=1000.0)

st.subheader("2. Liquidity and share count")
d, e, f = st.columns(3)
with d:
    current_assets = st.number_input("Current assets (Rs. million)", min_value=0.0, value=65000.0, step=1000.0)
with e:
    current_liabilities = st.number_input("Current liabilities (Rs. million)", min_value=0.0, value=40000.0, step=1000.0)
with f:
    shares_m = st.number_input("Diluted shares outstanding (million)", min_value=0.001, value=1400.0, step=10.0)

st.subheader("3. Cash flow history — non-financial companies")
st.write(
    "Enter annual FCFF for the last three financial years, in Rs. million. "
    "Use the same FCFF definition for all years. If you do not have reliable FCFF figures, leave them at zero and the DCF will be unavailable."
)
g1, g2, g3 = st.columns(3)
with g1:
    fcff_y1 = st.number_input("FCFF — latest year (Rs. million)", value=17000.0, step=500.0)
with g2:
    fcff_y2 = st.number_input("FCFF — previous year (Rs. million)", value=15000.0, step=500.0)
with g3:
    fcff_y3 = st.number_input("FCFF — year before that (Rs. million)", value=13000.0, step=500.0)

st.subheader("4. Balance-sheet adjustments for DCF")
h1, h2 = st.columns(2)
with h1:
    cash_and_equivalents = st.number_input("Cash and cash equivalents (Rs. million)", min_value=0.0, value=5000.0, step=500.0)
with h2:
    debt_for_dcf = st.number_input("Interest-bearing debt (Rs. million)", min_value=0.0, value=20000.0, step=500.0)

st.caption("Sample values are placeholders only. Replace every figure with verified data before analyzing a real company.")
analyze = st.button("Analyze stock", type="primary", use_container_width=True)

if analyze:
    errors = []
    if not ticker:
        errors.append("Enter a PSX ticker.")
    if price <= 0:
        errors.append("Current share price must be greater than zero.")
    if shares_m <= 0:
        errors.append("Diluted shares outstanding must be greater than zero.")
    if business_type == "Non-financial company" and wacc <= terminal_growth:
        errors.append("WACC must be greater than long-term growth.")
    if errors:
        for err in errors:
            st.error(err)
        st.stop()

    # Fundamental metrics
    pe = safe_div(price, eps) if eps > 0 else None
    revenue_growth = safe_div(revenue - previous_revenue, previous_revenue) if previous_revenue > 0 else None
    net_margin = safe_div(net_income, revenue) if revenue > 0 else None
    roe = safe_div(net_income, total_equity) if total_equity > 0 else None
    roa = safe_div(net_income, total_assets) if total_assets > 0 else None
    debt_equity = safe_div(total_debt, total_equity) if total_equity > 0 else None
    current_ratio = safe_div(current_assets, current_liabilities) if current_liabilities > 0 else None
    dividend_yield = safe_div(dividend_per_share, price)

    # Normalize three years of FCFF using a simple average.
    historical_fcff = [fcff_y1, fcff_y2, fcff_y3]
    normalized_fcff = sum(historical_fcff) / len(historical_fcff)
    positive_years = sum(1 for x in historical_fcff if x > 0)
    fcff_consistency = positive_years / 3

    # Three scenario valuations, with transparent growth assumptions.
    dcf_values = None
    dcf_error = None
    scenario_growth = {
        "Conservative": max(-0.05, min(0.02, (fcff_y1 / fcff_y3 - 1) / 2 if fcff_y3 > 0 else -0.02)),
        "Base": max(-0.02, min(0.10, (fcff_y1 / fcff_y3) ** 0.5 - 1 if fcff_y1 > 0 and fcff_y3 > 0 else 0.02)),
        "Optimistic": max(0.00, min(0.15, (fcff_y1 / fcff_y3) ** 0.5 - 1 + 0.03 if fcff_y1 > 0 and fcff_y3 > 0 else 0.05)),
    }
    # Conservative case uses a higher discount rate and lower growth.
    if business_type == "Non-financial company":
        vals = {}
        for label, growth in scenario_growth.items():
            scenario_wacc = wacc + (0.02 if label == "Conservative" else 0 if label == "Base" else -0.01)
            scenario_wacc = max(0.05, scenario_wacc)
            scenario_terminal = min(terminal_growth, 0.02) if label == "Conservative" else terminal_growth
            if label == "Optimistic":
                scenario_terminal = min(terminal_growth + 0.01, 0.06)
            value, err = dcf_fcff(
                normalized_fcff, growth, scenario_wacc, scenario_terminal,
                forecast_years, cash_and_equivalents, debt_for_dcf, shares_m
            )
            vals[label] = value
            if err:
                dcf_error = err
        if all(v is not None for v in vals.values()):
            dcf_values = vals

    # Score: available metrics only; FCF check only applies to operating companies.
    score_metrics = {
        "roe": roe,
        "net_margin": net_margin,
        "revenue_growth": revenue_growth,
        "fcf_positive": normalized_fcff > 0 if business_type == "Non-financial company" else None,
        "debt_equity": debt_equity,
        "current_ratio": current_ratio,
    }
    score, score_coverage = calculate_score(score_metrics)

    # A limited warning prompt, not an automatic sell instruction.
    fundamental_flags = []
    if net_income <= 0:
        fundamental_flags.append("Latest annual net income is zero or negative.")
    if roe is not None and roe < 0:
        fundamental_flags.append("ROE is negative.")
    if business_type == "Non-financial company" and positive_years == 0:
        fundamental_flags.append("FCFF was negative in all three entered years.")
    if revenue_growth is not None and revenue_growth < -0.10:
        fundamental_flags.append("Revenue declined by more than 10% year over year.")
    fundamental_warning = bool(fundamental_flags)

    # Price zones are based on the base-case value; strong-buy reference uses conservative value.
    zones = None
    action = "VALUATION NOT AVAILABLE"
    action_reason = "A suitable valuation could not be calculated from the supplied figures."
    if dcf_values:
        conservative_value = dcf_values["Conservative"]
        base_value = dcf_values["Base"]
        optimistic_value = dcf_values["Optimistic"]
        strong_buy_max = conservative_value * (1 - margin_safety)
        accumulate_max = base_value * (1 - margin_safety)
        hold_max = base_value * 1.15
        avoid_max = base_value * 1.30
        zones = {
            "Strong Buy": (None, strong_buy_max),
            "Accumulate": (strong_buy_max, accumulate_max),
            "Hold / Fair Value": (accumulate_max, hold_max),
            "Avoid New Buying": (hold_max, avoid_max),
            "Consider Selling — valuation": (avoid_max, None),
        }
        if price <= strong_buy_max:
            action = "STRONG BUY PRICE ZONE"
            action_reason = "The market price is at or below the conservative value after the selected margin of safety. This is a valuation screen, not a complete buy decision."
        elif price <= accumulate_max:
            action = "ACCUMULATE PRICE ZONE"
            action_reason = "The price is below the base-case value after the selected margin of safety."
        elif price <= hold_max:
            action = "HOLD / FAIR VALUE ZONE"
            action_reason = "The price is within the model's broad fair-value range."
        elif price <= avoid_max:
            action = "AVOID NEW BUYING"
            action_reason = "The price is above the model's fair-value range."
        else:
            action = "CONSIDER SELLING — OVERVALUATION FLAG"
            action_reason = "The price is more than 30% above the base-case DCF estimate. Recheck assumptions and your investment thesis; this is not an automatic sell order."

    st.divider()
    st.header(f"5. Analysis results — {ticker}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("P/E ratio", fmt_multiple(pe))
    m2.metric("ROE", fmt_pct(roe))
    m3.metric("Revenue growth", fmt_pct(revenue_growth))
    m4.metric("Dividend yield", fmt_pct(dividend_yield))

    m5, m6, m7, m8 = st.columns(4)
    m5.metric("Net profit margin", fmt_pct(net_margin))
    m6.metric("Debt / equity", fmt_multiple(debt_equity))
    m7.metric("Current ratio", fmt_multiple(current_ratio))
    m8.metric("ROA", fmt_pct(roa))

    st.subheader("6. Fundamental score")
    if score is None:
        st.metric("Score", "N/A")
        st.caption("Not enough usable metrics were entered to calculate a score.")
    else:
        st.metric("Available-metric score", f"{score:.1f}/100")
        st.caption(f"Score coverage: {score_coverage:.0f}% of the possible metric weights. The score is a basic screening aid, not a probability of success and not sector-adjusted.")

    st.subheader("7. Intrinsic value — scenario analysis")
    if business_type != "Non-financial company":
        st.warning(
            "The FCFF DCF is intentionally disabled for this business type. Banks and financial institutions are usually assessed using methods such as residual-income or dividend-discount models. "
            "REITs often need NAV, FFO/AFFO and distribution analysis. Do not use this ordinary-company DCF for them."
        )
    elif not dcf_values:
        st.warning(
            f"DCF unavailable: {dcf_error or 'The three-year average FCFF is not positive.'} "
            "Check the historical FCFF inputs and balance-sheet figures. Do not force a valuation from negative or unreliable cash flows."
        )
    else:
        v1, v2, v3 = st.columns(3)
        v1.metric("Conservative value / share", fmt_money(dcf_values["Conservative"]))
        v2.metric("Base-case value / share", fmt_money(dcf_values["Base"]))
        v3.metric("Optimistic value / share", fmt_money(dcf_values["Optimistic"]))
        st.metric("Current market price", fmt_money(price))
        st.metric("Upside / downside to base value", fmt_pct(safe_div(dcf_values["Base"] - price, price)))
        st.write(f"**Normalized FCFF (3-year average):** Rs. {normalized_fcff:,.0f} million")
        st.write(f"**FCFF-positive years:** {positive_years} out of 3")
        st.write("**Growth assumptions used:**")
        for label, growth in scenario_growth.items():
            st.write(f"- {label}: {fmt_pct(growth)}")
        st.caption(
            "Method: projected FCFF is discounted at scenario WACC; terminal value is calculated using perpetual growth; "
            "cash is added and interest-bearing debt is subtracted to move from enterprise value to equity value; "
            "equity value is divided by diluted shares. The three-year average is a simple normalization, not a full forecast of the business."
        )

        st.subheader("8. Price zones")
        st.write(f"**Strong Buy reference:** Up to {fmt_money(zones['Strong Buy'][1])}")
        st.write(f"**Accumulate:** {fmt_money(zones['Accumulate'][0])} to {fmt_money(zones['Accumulate'][1])}")
        st.write(f"**Hold / Fair Value:** {fmt_money(zones['Hold / Fair Value'][0])} to {fmt_money(zones['Hold / Fair Value'][1])}")
        st.write(f"**Avoid New Buying:** Above {fmt_money(zones['Avoid New Buying'][0])} up to {fmt_money(zones['Avoid New Buying'][1])}")
        st.write(f"**Consider Selling — valuation flag:** Above {fmt_money(zones['Consider Selling — valuation'][0])}")
        st.caption("These are model-based reference zones, not technical support/resistance levels. The strong-buy reference uses the conservative case; other upper limits use the base case.")

    st.subheader("9. Overall assessment")
    if action == "STRONG BUY PRICE ZONE" or action == "ACCUMULATE PRICE ZONE":
        st.success(f"**{action}** — {action_reason}")
    elif action == "HOLD / FAIR VALUE ZONE":
        st.info(f"**{action}** — {action_reason}")
    elif action == "AVOID NEW BUYING":
        st.warning(f"**{action}** — {action_reason}")
    elif action.startswith("CONSIDER SELLING"):
        st.error(f"**{action}** — {action_reason}")
    else:
        st.warning(action_reason)

    st.write("**Fundamental deterioration review:**")
    if fundamental_warning:
        st.error("Warning flags raised — investigate before making any decision.")
        for flag in fundamental_flags:
            st.write(f"- {flag}")
    else:
        st.success("No warning was triggered by this limited set of rules.")
    st.caption(
        "Valuation-based overpricing and fundamental deterioration are separate checks. "
        "A stock can be overvalued while its business remains healthy, or undervalued while its business is deteriorating. "
        "This app does not yet assess management quality, competitive advantage, accounting quality, sector cycles or governance."
    )

    st.subheader("10. Optional AI explanation")
    st.write("Groq is optional. AI may explain the entered figures, but it must not create or change valuation figures.")
    api_key = st.text_input("Groq API key (optional)", type="password")
    model = st.text_input("Groq model ID", value="llama-3.3-70b-versatile")
    if st.button("Generate AI explanation"):
        if not api_key:
            st.error("Enter a Groq API key first.")
        else:
            try:
                from groq import Groq
                facts = {
                    "ticker": ticker,
                    "company": company,
                    "business_type": business_type,
                    "current_price": price,
                    "EPS": eps,
                    "P_E": pe,
                    "ROE": roe,
                    "ROA": roa,
                    "revenue_growth": revenue_growth,
                    "net_margin": net_margin,
                    "debt_equity": debt_equity,
                    "current_ratio": current_ratio,
                    "dividend_yield": dividend_yield,
                    "three_year_FCFF_million": historical_fcff,
                    "normalized_FCFF_million": normalized_fcff,
                    "scenario_growth_assumptions": scenario_growth,
                    "DCF_values_per_share": dcf_values,
                    "rule_based_assessment": action,
                    "fundamental_warning_flags": fundamental_flags,
                    "score": score,
                }
                prompt = (
                    "Explain these manually entered PSX company figures in plain, cautious English. "
                    "Use only the supplied facts. Do not invent data, benchmarks, forecasts, or prices. "
                    "Do not calculate a new intrinsic value or change the rule-based assessment. "
                    "Clearly separate entered facts from assumptions and limitations. "
                    "Mention what an investor should verify in the annual reports. Data:\n"
                    + json.dumps(facts, default=str)
                )
                client = Groq(api_key=api_key)
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "Be precise, skeptical, concise, and transparent about uncertainty."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.2,
                    max_tokens=1200,
                )
                st.markdown(response.choices[0].message.content)
            except ImportError:
                st.error("Groq package is not installed. Install the packages from requirements.txt.")
            except Exception as exc:
                st.error(f"Groq request failed: {exc}")

st.divider()
st.caption(
    "PSX Stock Analyzer V2 · Educational research tool, not investment advice. "
    "Verify all figures against audited reports and reliable market sources. "
    "The model is not sector-adjusted and should not be treated as a professional equity valuation."
)
