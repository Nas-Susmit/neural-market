"""Public market research feeds for fund NAVs, subscriptions and headlines."""

import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from time import time
from email.utils import parsedate_to_datetime
from io import BytesIO
from xml.etree import ElementTree

import pandas as pd
import requests
import yfinance as yf

AMFI_MONTHLY = "https://www.amfiindia.com/research-information/amfi-monthly"
MF_API = "https://api.mfapi.in"
NEWS_NAMES = {
    "TCS": "Tata Consultancy Services", "M&M": "Mahindra & Mahindra",
    "ITC": "ITC Limited", "MARUTI": "Maruti Suzuki", "HINDUNILVR": "Hindustan Unilever",
    "BHARTIARTL": "Bharti Airtel", "TATASTEEL": "Tata Steel",
    "INFY": "Infosys", "HCLTECH": "HCLTech", "RELIANCE": "Reliance Industries",
    "POWERGRID": "Power Grid Corporation", "PIDILITIND": "Pidilite Industries",
    "HDFCBANK": "HDFC Bank", "ICICIBANK": "ICICI Bank", "SBIN": "State Bank of India",
    "SUNPHARMA": "Sun Pharma", "DRREDDY": "Dr Reddy",
}


def get(url, **kwargs):
    response = requests.get(url, timeout=12, **kwargs)
    response.raise_for_status()
    return response


def fund_catalog():
    return {item["schemeCode"]: item["schemeName"] for item in get(f"{MF_API}/mf").json()}


def fund_history(code):
    payload = get(f"{MF_API}/mf/{int(code)}").json()
    frame = pd.DataFrame(payload["data"], columns=["date", "nav"])
    frame["Date"] = pd.to_datetime(frame.date, format="%d-%m-%Y", errors="coerce")
    frame["NAV"] = pd.to_numeric(frame.nav, errors="coerce")
    nav = frame.dropna(subset=["Date", "NAV"]).loc[lambda rows: rows.NAV.gt(0)]
    nav = nav.drop_duplicates("Date").set_index("Date").NAV.sort_index()
    if nav.empty:
        raise ValueError("No daily NAVs available")
    return payload["meta"], nav


def google_news(query):
    response = get("https://news.google.com/rss/search",
                   params={"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    articles = []
    for item in ElementTree.fromstring(response.content).findall("./channel/item"):
        stamp, title, link = (item.findtext(key) for key in ("pubDate", "title", "link"))
        if stamp and title and link and link.startswith(("https://", "http://")):
            articles.append((parsedate_to_datetime(stamp), title, item.findtext("source") or "Google News", link))
    return articles


@lru_cache(maxsize=6)
def _market_headlines(period, refresh_bucket):
    from src.data_pipeline.downloader import IST

    now = datetime.now(IST)
    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        lookback = "when:2d"
    else:
        start = now - timedelta(days=7)
        lookback = "when:7d"
    stories = google_news(f'(Nifty OR Sensex OR "Indian stock market" OR "NSE India") {lookback}')
    seen = set()
    result = []
    for date, title, publisher, url in stories:
        if not start <= date.astimezone(IST) <= now:
            continue
        headline = title.removesuffix(f" - {publisher}").strip()
        key = re.sub(r"[^a-z0-9]+", " ", headline.casefold()).strip()
        if key in seen:
            continue
        seen.add(key)
        result.append({"title": headline, "publisher": publisher, "published_at": date, "url": url})
    return result[:20]


def market_headlines(period):
    return _market_headlines(period, int(time() // 600))


def stock_news(symbol):
    try:
        items = yf.Ticker(f"{symbol}.NS").get_news(count=10, tab="news")
    except Exception:
        items = []
    stories = []
    for item in items:
        article = item.get("content") or item
        link = (article.get("canonicalUrl") or {}).get("url") or article.get("link")
        published = article.get("pubDate") or article.get("providerPublishTime")
        if not link or not article.get("title") or not published:
            continue
        date = (datetime.fromtimestamp(published, timezone.utc) if isinstance(published, (int, float))
                else datetime.fromisoformat(published))
        stories.append((date, article["title"], (article.get("provider") or {}).get("displayName")
                        or article.get("publisher") or "Yahoo Finance", link))
    if not stories:
        company = NEWS_NAMES.get(symbol, symbol)
        query = f'"{company}" stock when:30d'
        stories = google_news(query)
    return sorted(stories, key=lambda article: article[0], reverse=True)[:10]


def monthly_flows():
    """Read the latest category-level subscriptions and redemptions from AMFI."""
    page = get(AMFI_MONTHLY).text
    match = re.search(r"https://portal\.amfiindia\.com/spages/am[a-z]{3}\d{4}repo(?:revised)?\.xls\b",
                      page, re.IGNORECASE)
    if not match:
        raise ValueError("AMFI did not publish a downloadable monthly report")
    url = match[0]
    sheet = pd.read_excel(BytesIO(get(url).content), header=None, engine="xlrd")
    titles = sheet.iloc[:, 0].astype(str)
    month = titles[titles.str.contains("Monthly Report for the month of", case=False)]
    if month.empty:
        raise ValueError("AMFI report month was not found")
    header = sheet.index[sheet.iloc[:, 1].astype(str).str.strip().eq("Scheme Name")][0]
    columns = {"Category": "Scheme Name", "Subscriptions": "Funds Mobilized",
               "Redemptions": "Repurchase/Redemption", "Net flows": "Net Inflow"}
    indices = {name: next(i for i, value in enumerate(sheet.iloc[header]) if str(value).startswith(prefix))
               for name, prefix in columns.items()}
    section = ""
    rows = []
    for row in sheet.iloc[header + 1:].itertuples(index=False, name=None):
        name = str(row[indices["Category"]]).strip()
        if str(row[0]).strip() == "B":
            break
        if name.endswith("Schemes"):
            section = name
        if not re.fullmatch("[ivxlcdm]+", str(row[0]).strip(), re.IGNORECASE):
            continue
        amounts = pd.to_numeric([row[indices[key]] for key in tuple(columns)[1:]], errors="coerce")
        if not pd.isna(amounts).any():
            rows.append((f"{name} ({section})", *amounts))
    result = pd.DataFrame(rows, columns=columns)
    if result.empty:
        raise ValueError("AMFI flow figures were not found")
    return month.iloc[0], url, result
