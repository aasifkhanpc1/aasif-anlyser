from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st
import yfinance as yf

APP_TITLE = "TAMEER MONEY FLOW PRO"
NSE_REPORTS_URLS = [
    "https://www.nseindia.com/all-reports",
    "https://www.nseindia.in/all-reports",
]
NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}

SECTOR_MAP = {
    "RELIANCE":"Energy","ONGC":"Energy","BPCL":"Energy","NTPC":"Power","POWERGRID":"Power",
    "COALINDIA":"Metals & Mining","HINDALCO":"Metals & Mining","TATASTEEL":"Metals & Mining",
    "JSWSTEEL":"Metals & Mining","HDFCBANK":"Banking","ICICIBANK":"Banking","SBIN":"Banking",
    "AXISBANK":"Banking","KOTAKBANK":"Banking","INDUSINDBK":"Banking","BAJFINANCE":"Financials",
    "BAJAJFINSV":"Financials","SHRIRAMFIN":"Financials","JIOFIN":"Financials","HDFCLIFE":"Insurance",
    "SBILIFE":"Insurance","HINDUNILVR":"FMCG","ITC":"FMCG","NESTLEIND":"FMCG","BRITANNIA":"FMCG",
    "TATACONSUM":"FMCG","MARUTI":"Auto","M&M":"Auto","TATAMOTORS":"Auto","EICHERMOT":"Auto",
    "BAJAJ-AUTO":"Auto","HEROMOTOCO":"Auto","INFY":"IT","TCS":"IT","HCLTECH":"IT","WIPRO":"IT",
    "TECHM":"IT","LTIM":"IT","SUNPHARMA":"Pharma","CIPLA":"Pharma","DRREDDY":"Pharma",
    "APOLLOHOSP":"Healthcare","BHARTIARTL":"Telecom","BEL":"Defence","LT":"Infrastructure",
    "ADANIPORTS":"Infrastructure","ADANIENT":"Diversified","ASIANPAINT":"Consumer",
    "TITAN":"Consumer","TRENT":"Consumer","ULTRACEMCO":"Cement","GRASIM":"Cement"
}

st.set_page_config(page_title=f"{APP_TITLE} | Swing Edition", page_icon="📈", layout="wide")
st.markdown("""
<style>
.stApp {background:#08111f;color:#e8eef7}
[data-testid="stMetric"] {background:#111d2e;border:1px solid #26364c;padding:13px;border-radius:13px}
section[data-testid="stSidebar"] {background:#101a2a}
.block-container {padding-top:1.5rem;max-width:1500px}
div[data-testid="stDataFrame"] {border:1px solid #26364c;border-radius:10px}
.small-note {color:#9aabc0;font-size:.82rem}
</style>
""", unsafe_allow_html=True)

def nse_session():
    s = requests.Session()
    s.headers.update(NSE_HEADERS)
    for home in ["https://www.nseindia.com", "https://www.nseindia.in"]:
        try:
            s.get(home, timeout=12)
        except requests.RequestException:
            continue
    return s

def get_nse_report_page():
    last_error = None
    for page_url in NSE_REPORTS_URLS:
        try:
            s = nse_session()
            r = s.get(page_url, timeout=20)
            r.raise_for_status()
            return s, r.text, page_url
        except requests.RequestException as exc:
            last_error = exc
    raise RuntimeError(f"NSE report page could not be reached: {type(last_error).__name__ if last_error else 'unknown error'}")

def find_report_link(soup, keywords):
    for a in soup.find_all("a", href=True):
        label = " ".join(a.get_text(" ", strip=True).lower().split())
        href = a["href"].strip()
        if all(k.lower() in label for k in keywords):
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = "https://www.nseindia.com" + href
            return href, label
    # Fallback: some page layouts put report filename in the href/title.
    for a in soup.find_all("a", href=True):
        blob = (a.get("title", "") + " " + a["href"]).lower()
        if all(k.lower() in blob for k in keywords):
            href = a["href"]
            if href.startswith("/"):
                href = "https://www.nseindia.com" + href
            return href, blob
    return None, None

def read_csv_payload(payload: bytes) -> pd.DataFrame:
    if not payload:
        return pd.DataFrame()
    # NSE report links may be direct CSV or ZIP containing CSV.
    if payload[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as zf:
                csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
                if not csv_names:
                    return pd.DataFrame()
                payload = zf.read(csv_names[0])
        except zipfile.BadZipFile:
            return pd.DataFrame()
    for encoding in ("utf-8-sig", "latin1"):
        try:
            df = pd.read_csv(io.BytesIO(payload), encoding=encoding, low_memory=False)
            if not df.empty:
                return df
        except Exception:
            pass
    return pd.DataFrame()

def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [
        re.sub(r"[^A-Z0-9]+", "_", str(c).strip().upper()).strip("_")
        for c in out.columns
    ]
    return out

def choose_column(df: pd.DataFrame, aliases: list[str]) -> Optional[str]:
    for alias in aliases:
        if alias in df.columns:
            return alias
    return None

def parse_nse_bhavcopy(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    d = normalize_columns(df)
    aliases = {
        "symbol": ["SYMBOL", "TCKR_SYMBOL", "TRADING_SYMBOL"],
        "series": ["SERIES"],
        "date": ["DATE1", "DATE", "TIMESTAMP"],
        "prev_close": ["PREV_CLOSE", "PREVIOUS_CLOSE"],
        "open": ["OPEN_PRICE", "OPEN"],
        "high": ["HIGH_PRICE", "HIGH"],
        "low": ["LOW_PRICE", "LOW"],
        "close": ["CLOSE_PRICE", "CLOSE"],
        "volume": ["TTL_TRD_QNTY", "TOTTRDQTY", "TOTAL_TRADED_QUANTITY", "VOLUME"],
        "turnover_lakh": ["TURNOVER_LACS", "TURNOVER_LAKHS", "TURNOVER"],
        "trades": ["NO_OF_TRADES", "TOTAL_TRADES"],
        "delivery_qty": ["DELIV_QTY", "DELIVERABLE_QTY", "DELIVERY_QTY"],
        "delivery_pct": ["DELIV_PER", "DELIVERY_PERCENT", "DELIVERY_PCT"],
    }
    selected = {key: choose_column(d, names) for key, names in aliases.items()}
    required = ["symbol", "close", "volume"]
    if any(selected[k] is None for k in required):
        return pd.DataFrame()
    out = pd.DataFrame()
    for key, col in selected.items():
        if col is not None:
            out[key] = d[col]
        else:
            out[key] = np.nan
    out["symbol"] = out["symbol"].astype(str).str.upper().str.strip()
    out["series"] = out["series"].astype(str).str.upper().str.strip()
    # Keep ordinary equity series for a swing-trading stock universe.
    if out["series"].notna().any():
        out = out[out["series"].isin(["EQ", "BE", "BZ"])]
    for col in ["prev_close", "open", "high", "low", "close", "volume",
                "turnover_lakh", "trades", "delivery_qty", "delivery_pct"]:
        out[col] = pd.to_numeric(out[col].astype(str).str.replace(",", "", regex=False), errors="coerce")
    out = out.dropna(subset=["symbol", "close", "volume"])
    out = out[(out["close"] > 0) & (out["volume"] > 0)]
    out = out[~out["symbol"].isin(["", "NAN", "NONE"])]
    if out["turnover_lakh"].isna().all():
        out["turnover_lakh"] = out["close"] * out["volume"] / 100000
    if out["delivery_pct"].isna().all() and out["delivery_qty"].notna().any():
        out["delivery_pct"] = 100 * out["delivery_qty"] / out["volume"].replace(0, np.nan)
    if out["delivery_qty"].isna().all() and out["delivery_pct"].notna().any():
        out["delivery_qty"] = out["volume"] * out["delivery_pct"] / 100
    if out["prev_close"].notna().any():
        out["change_pct"] = (out["close"] / out["prev_close"] - 1) * 100
    else:
        out["change_pct"] = np.nan
    out["sector"] = out["symbol"].map(SECTOR_MAP).fillna("Other")
    out["date"] = out["date"].astype(str)
    out = out.drop_duplicates(subset=["symbol"], keep="last")
    return out.reset_index(drop=True)

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_latest_nse_eod():
    session, html, page_url = get_nse_report_page()
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    link, label = find_report_link(soup, ["full bhavcopy", "security deliverable"])
    if not link:
        # Alternate display text used by NSE in some page versions.
        link, label = find_report_link(soup, ["bhavcopy", "security deliverable"])
    if not link:
        raise RuntimeError("Latest 'Full Bhavcopy and Security Deliverable data' link was not found on NSE All Reports.")
    response = session.get(link, timeout=30)
    response.raise_for_status()
    raw_df = read_csv_payload(response.content)
    parsed = parse_nse_bhavcopy(raw_df)
    if parsed.empty:
        raise RuntimeError("NSE file downloaded, but its columns/format were not recognised. Use the manual CSV fallback.")
    return parsed, datetime.now().strftime("%d-%b-%Y %H:%M:%S"), link, label or "NSE Full Bhavcopy"

def score_universe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    x = df.copy()
    # Percentile ranks make scores comparable across the downloaded day's universe.
    x["turnover_rank"] = np.log1p(x["turnover_lakh"].clip(lower=0)).rank(pct=True).fillna(0)
    x["delivery_rank"] = x["delivery_pct"].clip(0, 100).rank(pct=True).fillna(0)
    x["change_rank"] = x["change_pct"].rank(pct=True).fillna(0.5)
    if {"open", "high", "low", "close"}.issubset(x.columns):
        candle_range = (x["high"] - x["low"]).replace(0, np.nan)
        x["close_strength"] = ((x["close"] - x["low"]) / candle_range).clip(0, 1).fillna(0.5)
    else:
        x["close_strength"] = 0.5
    # Scores rank candidates; they do not measure literal institutional net buying/selling.
    x["bull_score"] = (
        35 * x["change_rank"] +
        25 * x["delivery_rank"] +
        25 * x["turnover_rank"] +
        15 * x["close_strength"]
    ).round(1)
    x["bear_score"] = (
        35 * (1 - x["change_rank"]) +
        25 * x["delivery_rank"] +
        25 * x["turnover_rank"] +
        15 * (1 - x["close_strength"])
    ).round(1)
    x["flow_read"] = np.select(
        [x["change_pct"] > 0.5, x["change_pct"] < -0.5],
        ["Positive price + delivery activity", "Negative price + delivery activity"],
        default="Mixed / low directional move"
    )
    return x

def get_history(symbol: str, period: str = "9mo") -> pd.DataFrame:
    try:
        hist = yf.download(
            f"{symbol}.NS", period=period, interval="1d",
            auto_adjust=False, progress=False, threads=False, timeout=20
        )
        if hist is None or hist.empty:
            return pd.DataFrame()
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        hist.columns = [str(c).title() for c in hist.columns]
        needed = ["Open", "High", "Low", "Close", "Volume"]
        if not all(c in hist.columns for c in needed):
            return pd.DataFrame()
        hist = hist[needed].apply(pd.to_numeric, errors="coerce").dropna(subset=["Close"])
        hist["EMA20"] = hist["Close"].ewm(span=20, adjust=False).mean()
        hist["EMA50"] = hist["Close"].ewm(span=50, adjust=False).mean()
        hist["AvgVol20"] = hist["Volume"].rolling(20).mean()
        hist["RelVol20"] = hist["Volume"] / hist["AvgVol20"].replace(0, np.nan)
        return hist
    except Exception:
        return pd.DataFrame()

def make_price_volume_chart(symbol: str, hist: pd.DataFrame):
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        row_heights=[0.72, 0.28], subplot_titles=(f"{symbol} — Daily price", "Daily traded volume"))
    fig.add_trace(go.Candlestick(
        x=hist.index, open=hist["Open"], high=hist["High"], low=hist["Low"], close=hist["Close"],
        name="Daily candles", increasing_line_color="#19c37d", decreasing_line_color="#ef5350"
    ), row=1, col=1)
    fig.add_trace(go.Scatter(x=hist.index, y=hist["EMA20"], name="EMA 20", line=dict(color="#f5b942", width=1.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=hist.index, y=hist["EMA50"], name="EMA 50", line=dict(color="#48a6ff", width=1.5)), row=1, col=1)
    colors = np.where(hist["Close"] >= hist["Open"], "#19c37d", "#ef5350")
    fig.add_trace(go.Bar(x=hist.index, y=hist["Volume"], name="Volume", marker_color=colors), row=2, col=1)
    fig.update_layout(
        template="plotly_dark", height=650, margin=dict(l=10, r=10, t=55, b=10),
        paper_bgcolor="#08111f", plot_bgcolor="#08111f",
        xaxis_rangeslider_visible=False, legend=dict(orientation="h", y=1.02, x=0),
        hovermode="x unified"
    )
    fig.update_yaxes(title_text="Price ₹", row=1, col=1)
    fig.update_yaxes(title_text="Shares", row=2, col=1)
    return fig

def show_nse_activity():
    st.markdown("### NSE bulk and block deal reports")
    st.caption("These are exchange disclosures, not a complete real-time view of institutional positions.")
    try:
        session, html, _ = get_nse_report_page()
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        links = []
        for key in ["bulk", "block"]:
            link, label = find_report_link(soup, [key, "deals"])
            if link:
                links.append((key.title() + " deals", link))
        if links:
            for label, url in links:
                st.markdown(f"- [{label} — open/download official report]({url})")
        else:
            st.info("NSE deal-report links were not found automatically. Use NSE All Reports directly.")
    except Exception as exc:
        st.info(f"Automatic NSE report discovery unavailable: {type(exc).__name__}. Open NSE All Reports manually.")
    st.link_button("Open NSE All Reports", "https://www.nseindia.com/all-reports")

def render_table(df: pd.DataFrame, score_col: str):
    cols = ["symbol", "close", "change_pct", "volume", "turnover_lakh",
            "delivery_qty", "delivery_pct", score_col, "sector"]
    cols = [c for c in cols if c in df.columns]
    view = df[cols].copy()
    view = view.rename(columns={
        "symbol":"Stock", "close":"Close ₹", "change_pct":"Change %",
        "volume":"Traded Qty", "turnover_lakh":"Turnover ₹ lakh",
        "delivery_qty":"Delivery Qty", "delivery_pct":"Delivery %",
        "bull_score":"Bull Score", "bear_score":"Bear Score", "sector":"Sector"
    })
    st.dataframe(view, use_container_width=True, hide_index=True, height=560)
    st.download_button(
        "Download this list (CSV)", view.to_csv(index=False).encode("utf-8"),
        file_name="tameer_swing_stock_list.csv", mime="text/csv"
    )

def main():
    st.title("📈 TAMEER MONEY FLOW PRO")
    st.caption("SWING TRADING EDITION • INDIA • DAILY MARKET INTELLIGENCE")

    st.sidebar.title("TAMEER PRO")
    st.sidebar.caption("Simple daily swing-trading dashboard")
    manual_file = st.sidebar.file_uploader(
        "NSE Full Bhavcopy CSV (fallback only)", type=["csv"], help="Use only if automatic NSE download fails."
    )
    shariah_file = st.sidebar.file_uploader(
        "Latest Shariah constituents CSV (optional)", type=["csv"], key="shariah"
    )
    st.sidebar.caption("Primary market data: NSE official daily Full Bhavcopy / Security Deliverable report.")
    st.sidebar.caption("Chart history: Yahoo Finance daily candles (secondary source).")

    if "eod_data" not in st.session_state:
        st.session_state["eod_data"] = pd.DataFrame()
    if st.button("↻ Refresh latest daily NSE data", type="primary"):
        fetch_latest_nse_eod.clear()
        st.session_state.pop("eod_data", None)

    if manual_file is not None:
        try:
            raw = pd.read_csv(manual_file)
            parsed = parse_nse_bhavcopy(raw)
            if parsed.empty:
                st.error("Uploaded file columns could not be recognised. Please upload NSE Full Bhavcopy and Security Deliverable CSV.")
            else:
                st.session_state["eod_data"] = parsed
                st.session_state["data_source"] = "Manual NSE CSV upload"
                st.session_state["data_time"] = datetime.now().strftime("%d-%b-%Y %H:%M:%S")
        except Exception as exc:
            st.error(f"CSV read error: {type(exc).__name__}")

    if st.session_state["eod_data"].empty:
        try:
            with st.spinner("Fetching latest NSE daily Full Bhavcopy and delivery data..."):
                data, fetched_at, source_url, report_name = fetch_latest_nse_eod()
            st.session_state["eod_data"] = data
            st.session_state["data_source"] = "NSE official report"
            st.session_state["data_time"] = fetched_at
            st.session_state["source_url"] = source_url
            st.session_state["report_name"] = report_name
        except Exception as exc:
            st.warning(
                "Automatic NSE download did not complete. NSE may block automated requests or the report layout may have changed. "
                "Upload the latest official Full Bhavcopy CSV in the left sidebar, or use the Refresh button to retry."
            )
            st.caption(f"Technical status: {type(exc).__name__}: {str(exc)[:220]}")
            st.link_button("Open official NSE All Reports", "https://www.nseindia.com/all-reports")
            st.stop()

    raw_data = st.session_state["eod_data"]
    data = score_universe(raw_data)
    if data.empty:
        st.error("No valid equity rows found in the daily report. Please check the uploaded/downloaded file.")
        st.stop()

    data_date = raw_data["date"].dropna().iloc[0] if raw_data["date"].notna().any() else "Date not supplied"
    st.success(
        f"Data source: {st.session_state.get('data_source','NSE report')}  |  "
        f"Report date: {data_date}  |  Loaded: {len(data):,} securities  |  "
        f"Fetched: {st.session_state.get('data_time','Unknown')}"
    )
    st.warning(
        "Money-flow interpretation is an estimate: delivery %, turnover and price movement can indicate participation, "
        "but cannot identify the actual buyer/seller or prove institutional accumulation. This is a swing-trading research tool, not a trade guarantee."
    )

    # Five sections only.
    tabs = st.tabs([
        "① Market Overview",
        "② Top 20 Stocks",
        "③ Stock Analysis",
        "④ Big Money Activity",
        "⑤ Shariah & Data"
    ])

    with tabs[0]:
        st.subheader("Daily market overview")
        adv = int((data["change_pct"] > 0).sum())
        dec = int((data["change_pct"] < 0).sum())
        unchanged = int((data["change_pct"].fillna(0) == 0).sum())
        total_turnover = data["turnover_lakh"].sum() / 100  # ₹ crore
        avg_delivery = data["delivery_pct"].mean()
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Stocks scanned", f"{len(data):,}")
        c2.metric("Advancers / Decliners", f"{adv:,} / {dec:,}")
        c3.metric("Total turnover", f"₹{total_turnover:,.0f} Cr")
        c4.metric("Average delivery", f"{avg_delivery:.1f}%" if pd.notna(avg_delivery) else "N/A")
        st.markdown("#### Market breadth")
        breadth = pd.DataFrame({"Market": ["Advancers","Decliners","Unchanged"], "Stocks":[adv,dec,unchanged]})
        fig = go.Figure(go.Bar(
            x=breadth["Market"], y=breadth["Stocks"],
            marker_color=["#16a36a","#e05260","#8492a6"],
            text=breadth["Stocks"], textposition="outside"
        ))
        fig.update_layout(template="plotly_dark", height=300, margin=dict(l=10,r=10,t=25,b=10),
                          paper_bgcolor="#08111f", plot_bgcolor="#08111f", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("#### Where activity is concentrated")
        sector = data.groupby("sector", as_index=False).agg(
            Stocks=("symbol","count"),
            AvgChange=("change_pct","mean"),
            TurnoverLakh=("turnover_lakh","sum"),
            AvgDelivery=("delivery_pct","mean")
        ).sort_values("TurnoverLakh", ascending=False).head(12)
        sector["Turnover ₹ Cr"] = sector["TurnoverLakh"] / 100
        sf = go.Figure(go.Bar(
            x=sector["sector"], y=sector["Turnover ₹ Cr"],
            marker_color="#3987d7", text=sector["Turnover ₹ Cr"].round(0), textposition="outside",
            hovertemplate="%{x}<br>Turnover ₹%{y:.0f} Cr<extra></extra>"
        ))
        sf.update_layout(template="plotly_dark", height=380, margin=dict(l=10,r=10,t=25,b=80),
                         paper_bgcolor="#08111f", plot_bgcolor="#08111f", xaxis_tickangle=-25)
        st.plotly_chart(sf, use_container_width=True)
        st.caption("Sector mapping is a starter map for well-known NSE stocks. Unmapped securities are grouped under Other.")

    with tabs[1]:
        st.subheader("Top 20 bullish and bearish swing candidates")
        st.caption("Ranked from latest daily price move, delivery percentage, turnover and candle close strength. Scores are screening ranks, not buy/sell calls.")
        left,right=st.columns(2)
        bull=data.sort_values(["bull_score","change_pct"],ascending=[False,False]).head(20)
        bear=data.sort_values(["bear_score","change_pct"],ascending=[False,True]).head(20)
        with left:
            st.markdown("### 🟢 Bullish candidates")
            render_table(bull,"bull_score")
        with right:
            st.markdown("### 🔴 Bearish candidates")
            render_table(bear,"bear_score")
        st.caption("A stock may appear on a list due to a one-day move. Check its daily chart, liquidity, trend and news before making a decision.")

    with tabs[2]:
        st.subheader("Stock analysis — daily price + volume")
        symbols = sorted(data["symbol"].dropna().unique().tolist())
        default_symbol = bull.iloc[0]["symbol"] if not bull.empty else symbols[0]
        selected = st.selectbox("Select NSE stock", symbols, index=symbols.index(default_symbol))
        row = data[data["symbol"] == selected].iloc[0]
        k1,k2,k3,k4=st.columns(4)
        k1.metric("Latest close", f"₹{row['close']:,.2f}")
        k2.metric("Daily change", f"{row['change_pct']:+.2f}%" if pd.notna(row["change_pct"]) else "N/A")
        k3.metric("Delivery", f"{row['delivery_pct']:.1f}%" if pd.notna(row["delivery_pct"]) else "N/A")
        k4.metric("Turnover", f"₹{row['turnover_lakh']/100:,.1f} Cr")
        st.markdown("#### Daily candlestick and volume chart")
        with st.spinner(f"Loading daily chart history for {selected}..."):
            history = get_history(selected)
        if not history.empty:
            st.plotly_chart(make_price_volume_chart(selected, history), use_container_width=True)
            latest = history.iloc[-1]
            trend = "Above EMA20 and EMA50" if latest["Close"] > latest["EMA20"] and latest["Close"] > latest["EMA50"] else (
                "Below EMA20 and EMA50" if latest["Close"] < latest["EMA20"] and latest["Close"] < latest["EMA50"] else "Mixed EMA trend")
            st.info(f"Daily trend check: **{trend}**. Chart source: Yahoo Finance daily history; latest EOD quote and delivery figures above are from the NSE report.")
            st.caption("EMA20/EMA50 and historical candles are secondary-source chart indicators, not NSE-certified values.")
        else:
            st.info("Historical chart data is unavailable from the secondary chart provider. NSE latest-day figures above remain available.")
        st.markdown("#### NSE daily delivery and turnover")
        detail = pd.DataFrame({
            "Metric":["Traded quantity","Deliverable quantity","Delivery %","Turnover ₹ crore","Daily close"],
            "Value":[
                f"{row['volume']:,.0f}",
                f"{row['delivery_qty']:,.0f}" if pd.notna(row["delivery_qty"]) else "Not supplied",
                f"{row['delivery_pct']:.2f}%" if pd.notna(row["delivery_pct"]) else "Not supplied",
                f"{row['turnover_lakh']/100:,.2f}",
                f"₹{row['close']:,.2f}"
            ]
        })
        st.dataframe(detail,use_container_width=True,hide_index=True)

    with tabs[3]:
        st.subheader("Big money activity — exchange disclosures")
        st.markdown("""
**What this section can show:** NSE-published bulk deals and block deals when the official report is available.

**What it cannot show:** every institutional order, intraday fund flow, or the complete position of an FII, DII or mutual fund.
""")
        try:
            session, html, _ = get_nse_report_page()
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            found = []
            for keyword in ["bulk", "block"]:
                link, label = find_report_link(soup, [keyword, "deals"])
                if link:
                    found.append((keyword.title() + " deals", link))
            if found:
                for label, link in found:
                    st.markdown(f"- [{label} — latest NSE report]({link})")
            else:
                st.info("Bulk/block deal download links were not detected automatically.")
        except Exception:
            st.info("NSE report page is temporarily unavailable. Use the official report page link below.")
        st.link_button("Open NSE All Reports", "https://www.nseindia.com/all-reports")
        st.markdown("#### High delivery activity from today's report")
        delivery_view = data.dropna(subset=["delivery_pct"]).sort_values(
            ["delivery_pct","turnover_lakh"], ascending=[False,False]
        ).head(20)
        if not delivery_view.empty:
            render_table(delivery_view,"bull_score")
        st.caption("High delivery percentage is a participation clue, not proof of buying. Each executed trade has both a buyer and a seller.")

    with tabs[4]:
        st.subheader("Shariah screening and data health")
        shariah_set = set()
        if shariah_file is not None:
            try:
                shdf = pd.read_csv(shariah_file)
                shcols = {str(c).strip().lower(): c for c in shdf.columns}
                scol = next((shcols[k] for k in ["symbol","ticker","tradingsymbol"] if k in shcols), None)
                if scol is None and len(shdf.columns) == 1:
                    scol = shdf.columns[0]
                if scol:
                    shariah_set = set(shdf[scol].astype(str).str.upper().str.strip())
                    shariah_set = {s.replace(".NS","") for s in shariah_set}
                else:
                    st.error("Shariah CSV must contain a SYMBOL column.")
            except Exception as exc:
                st.error(f"Could not read Shariah file: {type(exc).__name__}")
        sh_view = data.copy()
        sh_view["Shariah status"] = sh_view["symbol"].apply(
            lambda s: "Index constituent — verify list date" if s in shariah_set else "Unverified"
        )
        if shariah_set:
            st.success(f"{len(shariah_set)} symbols loaded from your Shariah constituent file.")
        else:
            st.warning("No current Shariah constituent file loaded. All stocks remain Unverified; not listed does not mean non-compliant.")
        st.dataframe(sh_view[["symbol","close","change_pct","delivery_pct","Shariah status"]].rename(
            columns={"symbol":"Stock","close":"Close ₹","change_pct":"Change %","delivery_pct":"Delivery %"}
        ),use_container_width=True,hide_index=True,height=420)
        st.markdown("**Official reference:** [Nifty 500 Shariah index](https://www.niftyindices.com/indices/equity/thematic-indices/nifty500-shariah)")
        st.markdown("**Official market source:** [NSE All Reports](https://www.nseindia.com/all-reports)")
        st.markdown("#### Data health")
        st.write(f"- Source: {st.session_state.get('data_source','NSE official report')}")
        st.write(f"- Last fetch attempt: {st.session_state.get('data_time','Unknown')}")
        st.write(f"- Securities in report: {len(data):,}")
        st.write("- Refresh behaviour: latest report is fetched when the app session loads; cached for 30 minutes. Use Refresh to force a new request.")
        st.write("- Delivery and turnover: NSE daily report.")
        st.write("- Historical chart: Yahoo Finance daily candles, secondary source.")

    st.divider()
    st.caption("TAMEER MONEY FLOW PRO • Swing Edition • India equities • Research and education only")

if __name__ == "__main__":
    main()
