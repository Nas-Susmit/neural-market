"""Mutual fund research and personal finance screens."""

import logging

import pandas as pd
import streamlit as st

from src.data_pipeline.downloader import IST
from src.data_pipeline.research import AMFI_MONTHLY, fund_catalog, fund_history, monthly_flows, stock_news
from src.utils.finance import annualized_return, future_value, loan_payment

catalog = st.cache_data(ttl=86400)(fund_catalog)
history = st.cache_data(ttl=3600)(fund_history)
flows = st.cache_data(ttl=86400)(monthly_flows)
news = st.cache_data(ttl=600)(stock_news)


def show_news(symbol):
    try:
        articles = news(symbol)
    except Exception:
        logging.exception("News feed failed")
        articles = []
    if not articles:
        st.info("No headlines are available from the news feeds.")
    for date, title, publisher, link in articles:
        if link.startswith(("https://", "http://")):
            st.link_button(title, link)
            st.caption(f"{publisher} | {date.astimezone(IST):%d %b %Y, %H:%M} IST")


def show_funds():
    st.title("Mutual funds")
    performance, activity = st.tabs(["NAV and performance", "Subscriptions and redemptions"])
    with performance:
        query = st.text_input("Search by fund name or scheme code", "122639").strip().casefold()
        try:
            schemes = catalog()
            matches = {code: name for code, name in schemes.items()
                       if query in name.casefold() or query == str(code)} if query else {}
            if not matches:
                st.info("Enter a fund name or scheme code to find a scheme.")
            else:
                code = st.selectbox("Scheme", list(matches)[:100], format_func=matches.get)
                meta, nav = history(code)
                st.caption(f"{meta.get('scheme_category', '')} | NAV as of {nav.index[-1]:%d %b %Y}")
                columns = st.columns(4)
                columns[0].metric("Latest NAV", money(nav.iloc[-1]))
                for column, months in zip(columns[1:], (1, 6, 12)):
                    cutoff = nav.index[-1] - pd.DateOffset(months=months)
                    earlier = nav.loc[:cutoff]
                    value = f"{nav.iloc[-1] / earlier.iloc[-1] - 1:+.2%}" if len(earlier) else "Unavailable"
                    column.metric(f"{months}-month NAV change", value)
                years = st.radio("NAV history", [1, 3, 5], horizontal=True, format_func=lambda value: f"{value}Y")
                st.line_chart(nav.loc[nav.index[-1] - pd.DateOffset(years=years):], y_label="NAV (INR)")
                st.caption("Source: MFAPI.in. NAV changes are for the selected plan and may exclude cash distributions.")
        except Exception:
            logging.exception("Fund NAV feed failed")
            st.warning("The NAV feed is temporarily unavailable.")
    with activity:
        st.caption("Open-ended fund category totals, including gross subscriptions and redemptions in INR crore. "
                   "The report measures money flows by category.")
        if st.button("Load latest AMFI flows"):
            try:
                month, url, report = flows()
                st.subheader(month)
                st.bar_chart(report.nlargest(10, "Subscriptions"), x="Category", y="Subscriptions",
                             horizontal=True, x_label="Gross subscriptions (INR crore)")
                st.dataframe(report, hide_index=True, width="stretch")
                st.link_button("Download source report", url)
            except Exception:
                logging.exception("AMFI report unavailable")
                st.warning("AMFI flow figures are temporarily unavailable.")
        st.link_button("AMFI monthly reports and history", AMFI_MONTHLY)


def money(amount):
    return f"\u20B9{amount:,.2f}"


def show_learn():
    st.title("Learn personal finance")
    with st.expander("Build a budget and emergency fund", expanded=True):
        st.write("List take-home income and track a month of spending. Group expenses into essentials, debt "
                 "payments and flexible spending. Use the budget calculator to see how much remains. "
                 "Choose how many months of essential expenses your emergency fund should cover.")
    with st.expander("Set goals, understand risk and diversify"):
        st.write("Give each goal a target amount and a date. Near-term goals leave less time to recover from "
                 "losses. Spreading exposure across investments reduces dependence on a single company or sector.")
    with st.expander("Read a mutual-fund factsheet"):
        st.write("Check the scheme's objective, risk rating, plan, expense ratio and exit load. The NAV is the "
                 "value per unit. Compare performance for the same type of scheme, plan and period. A SIP is a "
                 "schedule for investing, and each instalment buys units at the applicable NAV.")
    with st.expander("Evaluate forecasts and backtests"):
        st.write("Compare forecast error with a simple baseline, such as carrying forward the last close. "
                 "Backtest results depend on the sample, trading rules and costs. SHAP describes contributions "
                 "within the XGBoost model and cannot establish what caused a market move.")
    st.link_button("SEBI investor education", "https://investor.sebi.gov.in/moneymatters.html")


def show_calculators():
    st.title("Finance calculators")
    tool = st.selectbox("Calculator", ["SIP and lump sum", "Loan EMI", "CAGR", "Monthly budget"])
    if tool == "SIP and lump sum":
        principal = st.number_input("Starting amount (INR)", min_value=0.0, value=10000.0)
        monthly = st.number_input("Monthly contribution (INR)", min_value=0.0, value=5000.0)
        rate = st.number_input("Assumed annual return (%)", -99.0, 100.0, 8.0) / 100
        years = st.slider("Years", 1, 40, 10)
        balance = future_value(principal, monthly, rate, years)
        invested = principal + monthly * 12 * years
        st.metric("Projected value", money(balance))
        st.metric("Total contributions", money(invested))
        st.line_chart(pd.Series({year: future_value(principal, monthly, rate, year)
                                 for year in range(years + 1)}, name="Value"), x_label="Year", y_label="INR")
        st.caption("Constant effective annual return, with month-end contributions. Fees, taxes and inflation are excluded.")
    elif tool == "Loan EMI":
        amount = st.number_input("Loan principal (INR)", min_value=0.0, value=500000.0)
        rate = st.number_input("Fixed annual interest rate (%)", 0.0, 100.0, 9.0) / 100
        months = st.number_input("Term in months", 1, 600, 60)
        payment = loan_payment(amount, rate, months)
        st.metric("Monthly payment", money(payment))
        st.metric("Total interest", money(payment * months - amount))
        st.caption("Assumes equal monthly payments and excludes fees.")
    elif tool == "CAGR":
        start = st.number_input("Starting value (INR)", min_value=0.01, max_value=1e12, value=10000.0)
        end = st.number_input("Ending value (INR)", min_value=0.0, max_value=1e12, value=15000.0)
        years = st.number_input("Years", min_value=0.1, max_value=100.0, value=3.0)
        st.metric("Compound annual growth rate", f"{annualized_return(start, end, years):.2%}")
        st.caption("Use for a starting and ending balance without additional cash flows.")
    else:
        income = st.number_input("Monthly take-home income (INR)", min_value=0.0, value=50000.0)
        essential = st.number_input("Essential expenses (INR)", min_value=0.0, value=20000.0)
        spending = st.number_input("Other expenses and debt payments (INR)", min_value=0.0, value=10000.0)
        months = st.slider("Months of essential expenses to cover", 1, 24, 3)
        st.metric("Monthly amount left", money(income - essential - spending))
        st.metric("Emergency fund target", money(months * essential))
