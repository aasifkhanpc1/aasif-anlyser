# TAMEER MONEY FLOW PRO — SWING EDITION

A simplified five-section daily swing-trading dashboard for Indian NSE equities.

## What changed from the earlier version
- Removed the crowded technical scanner/table-first layout.
- Added visual Plotly charts: market breadth, sector turnover, daily candlesticks and volume.
- Added Top 20 bullish and Top 20 bearish daily swing candidates.
- Primary daily data source is NSE's official **Full Bhavcopy and Security Deliverable data** report.
- Uses NSE traded quantity, turnover, deliverable quantity and delivery percentage where present.
- Historical daily candlestick/EMA chart is fetched separately from Yahoo Finance as a secondary source.
- Exactly five main tabs: Market Overview, Top 20 Stocks, Stock Analysis, Big Money Activity, Shariah & Data.

## ONLINE DEPLOYMENT — NO PYTHON INSTALLATION
1. Download and extract this ZIP.
2. Open https://github.com/ and sign in.
3. Open your existing repository `tameer-money-flow-pro-v3`.
4. Choose Add file → Upload files.
5. Upload/replace `app.py` and `requirements.txt` from this ZIP.
6. Commit changes to the main branch.
7. Open https://share.streamlit.io/ and sign in.
8. Open your existing TAMEER app. If it is already deployed from this repository, Streamlit normally detects the GitHub commit and redeploys automatically.
9. If it does not update, open Manage app → Reboot app.
10. Wait for package installation, then refresh the website in Chrome.

If you are creating a new app, choose repository, branch `main`, main file `app.py`, then Deploy.

Official Streamlit guide: https://docs.streamlit.io/deploy/streamlit-community-cloud

## Daily automatic data behaviour
- On app start/session load, the app attempts to find the latest **Full Bhavcopy and Security Deliverable data** file on NSE All Reports and download it.
- The successful NSE response is cached for 30 minutes. Use the Refresh button to clear cache and request the latest report again.
- This is automatic retrieval when the app runs, not a guaranteed unattended midnight upload. Streamlit free apps may sleep when unused.
- If NSE blocks the request, upload the official report CSV using the left sidebar.
- NSE All Reports: https://www.nseindia.com/all-reports

## Top 20 ranking method
The app ranks the day's available securities using:
- Daily percentage change percentile
- Delivery percentage percentile
- Turnover percentile
- Candle close strength (close location in daily range)

Bull score rewards stronger positive movement and close strength; bear score rewards negative movement and weak close. The score is a screening rank, not actual institutional net buying/selling and not a buy/sell recommendation.

## Data interpretation
- Delivery percentage and deliverable quantity are exchange-published daily activity fields.
- High delivery does not by itself prove accumulation. Every executed trade has a buyer and seller; the data does not identify beneficial owners.
- Bulk/block deal links are best-effort links to official NSE reports.
- The historical candlestick chart and EMA20/EMA50 are fetched through Yahoo Finance as a secondary data source and may differ in timing/availability.
- NSE official report page or its file naming/columns may change. The parser uses common current field names but may need an update if NSE changes the file schema.

## Shariah screening
Upload the latest official Nifty 500 Shariah constituent CSV in the sidebar. Matching stocks are labelled as index constituents, with a reminder to verify the list date. All other stocks remain Unverified, not automatically non-compliant. The app does not currently calculate Shariah financial ratios or purification amounts automatically.

## Free hosting and privacy
Streamlit Community Cloud offers a free deployment tier but may sleep/restart and has resource limits. Apps may be publicly accessible depending on deployment settings. Do not upload broker passwords, API keys, or private financial information.

## Local run (optional)
pip install -r requirements.txt
streamlit run app.py

## Testing status
Python syntax was checked before packaging. The live NSE download and Streamlit Cloud deployment must be verified in the user's environment. If NSE blocks requests or the page changes, use the manual CSV fallback and share the error message for a targeted fix.
