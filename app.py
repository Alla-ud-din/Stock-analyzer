import math
import streamlit as st
from groq import Groq

st.set_page_config(page_title="PSX Stock Analyzer", page_icon="📊", layout="wide")

st.title("📊 PSX Stock Analyzer")
st.caption("Version 1 · Manual financial data entry · Educational research tool")
st.info(
    "This starter app uses figures you enter manually. It does not fetch live PSX data. "
    "Its valuation and scoring rules are simplified and must be reviewed before making investment decisions."
)

def safe_div(a, b):
    return None if b in (0, None) else a / b

def money(x):
    return "N/A" if x is None or not math.isfinite(x) else f"Rs. {x:,.2f}"

def pct(x):
    return "N/A" if x is None or not math.isfinite(x) else f"{x * 100:.1f}%"

with st.sidebar:
    st.header("Company")
    ticker = st.text_input("PSX ticker", value="FFC").strip().upper()
    company = st.text_input("Company name", value="Fauji Fertilizer Company")
    st.divider()
    st.subheader("Valuation assumptions")
    years = st.selectbox("Forecast period", [5], index=0)
    discount_rate = st.number_input("Required return / discount rate (%)",  min_value=5.0, max_value=30.0, value=15.0, step=0.5) / 100
    terminal_growth = st.number_input("Long-term FCF growth (%)", min_value=0.0, max_value=8.0, value=5.0, step=0.5) / 100
    margin_safety = st.slider("Margin of safety (%)", min_value=10, max_value=50, value=25, step=5) / 100
    fcf_growth = st.number_input("Expected annual FCF growth (%)", min_value=-20.0, max_value=40.0, value=8.0, step=1.0) / 100

st.header("1. Enter financial information")
st.caption("Use figures from the same reporting period and currency. Enter capex as a positive number.")

c1, c2, c3 = st.columns(3)
with c1:
    price = st.number_input("Current share price (Rs.)", min_value=0.0, value=450.0, step=1.0)
    eps = st.number_input("TTM EPS (Rs.)", value=50.0, step=0.5)
    dividend_per_share = st.number_input("Annual dividend per share (Rs.)", min_value=0.0, value=20.0, step=0.5)
with c2:
    revenue = st.number_input("Latest annual revenue (Rs. million)", min_value=0.0, value=150000.0, step=1000.0)
    previous_revenue = st.number_input("Previous annual revenue (Rs. million)", min_value=0.0, value=140000.0, step=1000.0)
    net_income = st.number_input("Latest annual net income (Rs. million)", value=18000.0, step=500.0)
with c3:
    total_equity = st.number_input("Total shareholders' equity (Rs. million)", min_value=0.0, value=75000.0, step=1000.0)
    total_assets = st.number_input("Total assets (Rs. million)", min_value=0.0, value=150000.0, step=1000.0)
    total_debt = st.number_input("Total debt (Rs. million)", min_value=0.0, value=20000.0, step=1000.0)

st.subheader("Cash flow and liquidity")
c4, c5, c6 = st.columns(3)
with c4:
    operating_cash_flow = st.number_input("Operating cash flow (Rs. million)", value=25000.0, step=500.0)
with c5:
    capex = st.number_input("Capital expenditure / capex (Rs. million)", min_value=0.0, value=8000.0, step=500.0)
with c6:
    shares_m = st.number_input("Shares outstanding (million)", min_value=0.001, value=1400.0, step=10.0)

c7, c8 = st.columns(2)
with c7:
    current_assets = st.number_input("Current assets (Rs. million)", min_value=0.0, value=65000.0, step=1000.0)
with c8:
    current_liabilities = st.number_input("Current liabilities (Rs. million)", min_value=0.0, value=40000.0, step=1000.0)

st.caption("The sample values are placeholders to demonstrate the app. Replace them with verified company figures.")
run = st.button("Analyze stock", type="primary", use_container_width=True)

if run:
    errors = []
    if not ticker:
        errors.append("Enter a PSX ticker.")
    if price <= 0:
        errors.append("Share price must be greater than zero.")
    if shares_m <= 0:
        errors.append("Shares outstanding must be greater than zero.")
    if discount_rate <= terminal_growth:
        errors.append("Discount rate must be higher than terminal growth.")
    if eps <= 0:
        errors.append("EPS is zero or negative. P/E and some profitability interpretations will be unavailable.")

    if errors:
        for e in errors:
            st.error(e)
        st.stop()

    pe = safe_div(price, eps) if eps > 0 else None
    revenue_growth = safe_div(revenue - previous_revenue, previous_revenue) if previous_revenue > 0 else None
    net_margin = safe_div(net_income, revenue) if revenue > 0 else None
    roe = safe_div(net_income, total_equity) if total_equity > 0 else None
    roa = safe_div(net_income, total_assets) if total_assets > 0 else None
    debt_equity = safe_div(total_debt, total_equity) if total_equity > 0 else None
    current_ratio = safe_div(current_assets, current_liabilities) if current_liabilities > 0 else None
    fcf = operating_cash_flow - capex
    fcf_per_share = safe_div(fcf, shares_m)
    dividend_yield = safe_div(dividend_per_share, price)

    # Five-year DCF of free cash flow per share. This is a simplified model,
    # not a substitute for a full company-specific valuation.
    intrinsic_value = None
    dcf_note = ""
    if fcf_per_share is not None and fcf_per_share > 0:
        projected = 0.0
        for year in range(1, years + 1):
            projected_fcf = fcf_per_share * ((1 + fcf_growth) ** year)
            projected += projected_fcf / ((1 + discount_rate) ** year)
        terminal_fcf = fcf_per_share * ((1 + fcf_growth) ** years) * (1 + terminal_growth)
        terminal_value = terminal_fcf / (discount_rate - terminal_growth)
        discounted_terminal = terminal_value / ((1 + discount_rate) ** years)
        intrinsic_value = projected + discounted_terminal
        dcf_note = "Simplified five-year per-share FCF DCF."
    else:
        dcf_note = "DCF unavailable because free cash flow per share is zero or negative."

    strong_buy = intrinsic_value * (1 - margin_safety) if intrinsic_value else None
    accumulate_low = intrinsic_value * (1 - margin_safety) if intrinsic_value else None
    accumulate_high = intrinsic_value * 0.85 if intrinsic_value else None
    hold_low = intrinsic_value * 0.85 if intrinsic_value else None
    hold_high = intrinsic_value * 1.15 if intrinsic_value else None
    avoid_above = intrinsic_value * 1.15 if intrinsic_value else None
    sell_consider = intrinsic_value * 1.30 if intrinsic_value else None

    # Transparent starter score. These are provisional rules, not universal sector benchmarks.
    score_parts = []
    if roe is not None:
        score_parts.append(20 if roe >= 0.15 else 12 if roe >= 0.10 else 5 if roe > 0 else 0)
    if net_margin is not None:
        score_parts.append(15 if net_margin >= 0.15 else 10 if net_margin >= 0.08 else 5 if net_margin > 0 else 0)
    if revenue_growth is not None:
        score_parts.append(15 if revenue_growth >= 0.10 else 10 if revenue_growth >= 0.03 else 5 if revenue_growth >= 0 else 0)
    score_parts.append(20 if fcf > 0 else 0)
    if debt_equity is not None:
        score_parts.append(15 if debt_equity <= 0.5 else 10 if debt_equity <= 1 else 5 if debt_equity <= 2 else 0)
    if current_ratio is not None:
        score_parts.append(15 if current_ratio >= 1.5 else 10 if current_ratio >= 1 else 5 if current_ratio >= 0.75 else 0)
    score = round(sum(score_parts) / (sum([20,15,15,20,15,15]) / 100), 1) if score_parts else 0
    score = min(100, score)

    # Fundamental warning flag: used as a prompt to review, not an automatic sell signal.
    fundamental_warning = (
        (fcf <= 0 and (net_income <= 0 or (roe is not None and roe < 0.05)))
        or (net_income <= 0)
        or (roe is not None and roe < 0)
    )

    if intrinsic_value is None:
        action = "INSUFFICIENT VALUATION DATA"
        action_color = "orange"
        action_reason = "Positive free cash flow is required for this starter DCF. Review cash flows or use another valuation method."
    elif fundamental_warning:
        action = "REVIEW / POTENTIAL SELL"
        action_color = "red"
        action_reason = "A fundamental warning was triggered. Verify whether the business thesis has deteriorated before acting."
    elif price <= strong_buy:
        action = "STRONG BUY ZONE"
        action_color = "green"
        action_reason = "Price is at or below the selected margin-of-safety level and no major starter-rule warning was triggered."
    elif price <= accumulate_high:
        action = "ACCUMULATE ZONE"
        action_color = "green"
        action_reason = "Price is below the estimated value with a meaningful valuation discount."
    elif price <= hold_high:
        action = "HOLD / FAIR VALUE ZONE"
        action_color = "blue"
        action_reason = "Price is around the estimated fair-value range. Avoid assuming it is automatically a buy."
    elif price < sell_consider:
        action = "AVOID NEW BUYING"
        action_color = "orange"
        action_reason = "Price is above the estimated fair-value range. Reassess if earnings or cash flows improve."
    else:
        action = "CONSIDER SELLING — OVERVALUED"
        action_color = "red"
        action_reason = "Price is materially above estimated value. Compare with your original thesis, tax and transaction costs."

    st.divider()
    st.header(f"2. Analysis results — {ticker}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("P/E ratio", f"{pe:.2f}x" if pe is not None else "N/A")
    m2.metric("ROE", pct(roe))
    m3.metric("Revenue growth", pct(revenue_growth))
    m4.metric("Dividend yield", pct(dividend_yield))

    m5, m6, m7, m8 = st.columns(4)
    m5.metric("Net profit margin", pct(net_margin))
    m6.metric("Debt / equity", f"{debt_equity:.2f}x" if debt_equity is not None else "N/A")
    m7.metric("Current ratio", f"{current_ratio:.2f}x" if current_ratio is not None else "N/A")
    m8.metric("Free cash flow", f"Rs. {fcf:,.0f}m")

    st.subheader("Fundamental score")
    st.metric("Starter score (out of 100)", f"{score:.1f}/100")
    st.caption("The score uses provisional, simple rules. It is not yet sector-adjusted and is not a probability of investment success.")

    st.subheader("3. Valuation and price zones")
    if intrinsic_value is None:
        st.warning(dcf_note)
    else:
        v1, v2, v3 = st.columns(3)
        v1.metric("Estimated intrinsic value", money(intrinsic_value))
        v2.metric("Current price", money(price))
        v2.metric("Upside / downside to value", pct((intrinsic_value - price) / price if price else None))
        v3.metric("Selected margin of safety", f"{margin_safety*100:.0f}%")
        zones = [
            ("Strong buy reference", strong_buy, accumulate_high),
            ("Accumulate zone", accumulate_low, accumulate_high),
            ("Hold / fair-value zone", hold_low, hold_high),
            ("Avoid new buying above", avoid_above, None),
            ("Consider selling above", sell_consider, None),
        ]
        for label, low, high in zones:
            if high is None:
                st.write(f"**{label}:** {money(low)}")
            else:
                st.write(f"**{label}:** {money(low)} – {money(high)}")
        st.caption(dcf_note + " Price zones are rule-based illustrations from the DCF estimate, not guaranteed support/resistance levels.")

    st.subheader("4. Overall assessment")
    if action_color == "green":
        st.success(f"**{action}** — {action_reason}")
    elif action_color == "blue":
        st.info(f"**{action}** — {action_reason}")
    elif action_color == "orange":
        st.warning(f"**{action}** — {action_reason}")
    else:
        st.error(f"**{action}** — {action_reason}")

    st.write("**Fundamental review flag:**", "Triggered — investigate business deterioration." if fundamental_warning else "Not triggered by the limited starter rules.")
    st.caption("A valuation-based sell flag and a fundamental deterioration flag are separate checks. This MVP does not yet assess competitive advantage, management quality, accounting quality, sector cycles or qualitative risks.")

    st.subheader("5. AI explanation (optional)")
    st.write("Add your Groq API key to request a plain-English explanation of the figures. The deterministic calculations and price zones above do not depend on AI.")
    api_key = st.text_input("Groq API key", type="password", help="Get a key from the Groq Console. Do not share it with anyone.")
    model = st.text_input("Groq model ID", value="llama-3.3-70b-versatile")
    if st.button("Generate AI explanation"):
        if not api_key:
            st.error("Enter your Groq API key first.")
        else:
            facts = {
                "ticker": ticker, "company": company, "current_price": price, "eps": eps,
                "pe": pe, "roe": roe, "roa": roa, "revenue_growth": revenue_growth,
                "net_margin": net_margin, "debt_equity": debt_equity, "current_ratio": current_ratio,
                "operating_cash_flow_m": operating_cash_flow, "capex_m": capex, "fcf_m": fcf,
                "fcf_per_share": fcf_per_share, "dividend_yield": dividend_yield,
                "intrinsic_value_per_share": intrinsic_value, "margin_of_safety": margin_safety,
                "recommendation_from_rules": action, "price_zones": {
                    "strong_buy_reference": strong_buy, "accumulate": [accumulate_low, accumulate_high],
                    "hold": [hold_low, hold_high], "avoid_new_buying_above": avoid_above,
                    "consider_selling_above": sell_consider
                },
                "fundamental_warning": fundamental_warning, "starter_score": score
            }
            prompt = f"""
You are an educational equity research assistant. Explain the following user-entered PSX stock data in plain, cautious English.
Use ONLY the supplied facts. Do not invent missing data, benchmarks, news, forecasts, or prices.
Do not change the rule-based recommendation or calculate a different target price.
Clearly distinguish facts, assumptions, and limitations. Mention that the data is manually entered and may be inaccurate.
Explain the key strengths, weaknesses, valuation, risks, and what additional information an investor should verify.
Do not claim to be a financial adviser and do not present the output as personalized financial advice.
Data:
{facts}
"""
            try:
                client = Groq(api_key=api_key)
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "Be precise, skeptical, concise, and transparent about uncertainty."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.2,
                    max_tokens=1200
                )
                st.markdown(response.choices[0].message.content)
            except Exception as e:
                st.error(f"Groq request failed: {e}")

st.divider()
st.caption("PSX Stock Analyzer MVP · Not investment advice · Verify all inputs against audited reports and reliable market sources.")
