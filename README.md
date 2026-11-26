# Neural Markets

Neural Markets forecasts the next adjusted closing price of 20 NSE stocks across nine sectors. It combines an LSTM and XGBoost, using Yahoo Finance daily data and a 30-session feature window. New models predict a percentage return, which is converted to an adjusted closing price using the last close.

## Run from Windows Command Prompt

Use 64-bit Python 3.13 with the Windows Python launcher. Open Command Prompt in the project folder.

```cmd
py -3.13 --version
py -3.13 -m venv .venv-windows
.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
.venv-windows\Scripts\python.exe -m streamlit run dashboard/app.py
```

Open the local URL Streamlit prints. The dashboard can load the bundled models and uses internet access for current Yahoo Finance data. Training also saves a daily-price snapshot for offline demos and temporary outages. If the launcher is missing, reopen Command Prompt after installing Python. If the dashboard reports unavailable market data, check connectivity and use the Retry button. The existing Unix-style `.venv` can be used from its original Linux environment.

## Train and regenerate results

Train one stock for a quick demo, or train all 20 stocks to refresh the original 14-stock portfolio weights.

```cmd
.venv-windows\Scripts\python.exe main.py --stocks TCS
.venv-windows\Scripts\python.exe main.py
.venv-windows\Scripts\python.exe -m unittest discover -s tests -v
```

Training publishes a versioned run under `models/<symbol>/`. Each run includes the model files, evaluation predictions, and backtest. A `latest.json` file records feature order, training time, evaluation dates, and error metrics. The dashboard reads the latest completed run and falls back to the bundled model when a stock has no regenerated run. Bundled models have no recorded held-out metrics.

## How the results are produced

- **Market data** uses adjusted daily OHLCV from Yahoo Finance. The dashboard caches successful downloads for 15 minutes and displays the latest session and fetch time.
- **Forecast evaluation** uses the earliest 70% of sequences for fitting, the next 10% for validation, and the final 20% for evaluation. The reported MAE and MAPE compare the LSTM, XGBoost, and ensemble with the previous adjusted close.
- **Price momentum** uses a scaled five-session return for each date in newly trained models. Bundled models use their original feature transformation for compatibility.
- **Walk-forward backtesting** uses a separate XGBoost model, refitted every 20 test sessions using only prior data. A signal above 0.5% relative to the prior close triggers a next-session open-to-close trade with 0.10% simulated cost per side. Results include a buy-and-hold benchmark before costs, drawdown, and annualized Sharpe ratio with a zero cash rate.
- **Portfolio weights** use a six-month daily return window, annualized inputs, and per-stock allocation bounds of 5% to 30%.
- **SHAP** shows contributions from the XGBoost component.

## Demo walkthrough

Select TCS and show the latest session, forecast, and price history. After training TCS, open Evaluation to compare MAE against the prior-close baseline, then open Backtest to compare the simulated strategy with buy and hold. Open Model explanation to show the feature contributions.

The Streamlit entry point is `dashboard/app.py`. The training entry point is `main.py`. Shared configuration, data loading, feature engineering, modeling, and backtesting live under `src/`.

## Delivery evaluation snapshot

The original delivery benchmark covered 14 stocks. Counts below use held-out MAE from that benchmark.

| Model | Stocks with lower MAE than last close |
| --- | ---: |
| LSTM | 4 of 14 |
| XGBoost | 0 of 14 |
| Ensemble | 1 of 14 |

The TCS test result was inspected during model development. Treat its comparison as exploratory.

## Research and finance tools

- **Stocks** adds automotive, consumer goods, telecom and metals. The price view includes trading volume, RSI and up to 1,250 sessions. Turn on headlines in the News tab.
- **Additional model factors** include 20-session return, overnight gap, intraday range and distance from the 50-session average. New training runs use these inputs. Existing checkpoints retain their recorded feature order.
- **Mutual funds** supports scheme search, dated NAVs, trailing NAV changes and historical charts through MFAPI.in. The AMFI flow view shows monthly category-level subscriptions, redemptions and net flows in INR crore.
- **Learn** links to SEBI personal-finance education. **Calculators** includes SIP and lump-sum growth, loan EMI, CAGR and a monthly budget.
- **Backtest and SHAP** show saved walk-forward results with downloadable session data and optional SHAP contributions for the XGBoost component.

## Forecast operations

The **Model performance** page and each stock's **Evaluation** tab show the
forecast ledger. The next-session preview is computed on demand. The ledger
only contains forecasts actually recorded by the post-close job.

From Windows Command Prompt:

```cmd
.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
.venv-windows\Scripts\python.exe forecast_job.py --stocks TCS
.venv-windows\Scripts\python.exe -m uvicorn forecast_api:app --host 127.0.0.1 --port 8000
```

Run the job after the NSE close. Add `--watch` to keep a local worker active; it checks every ten minutes during the weekday post-close window. To include additional stocks, pass more symbols
after `--stocks`. For unattended use, schedule the job in Windows Task
Scheduler with this folder as its working directory and a post-close time
that allows for the provider's publication lag. A rerun on the same day
preserves the first forecast. The job skips issuance if today's daily bar is
unavailable. On later runs it scores the first subsequent completed session
reported by the provider. Observed adjusted returns are rebased to the price
scale recorded at issuance.

The API exposes `/docs`, `/health` and `/v1/forecasts/TCS`. To have the
dashboard use the API, run `set FORECAST_API_URL=http://127.0.0.1:8000` in
the Command Prompt that launches Streamlit. Without this setting the dashboard
reads the same local SQLite ledger directly.

## Release 2 terminal and deployment

The React terminal uses FastAPI for market snapshots, research, forecasts,
strategies, fund data, and calculators. The job that issues forecasts now
defaults to all 20 stocks across nine sectors. Streamlit remains available
with the original launch command.

### Windows research mode

Install the Python dependencies and the frontend lockfile. Launch the API
and frontend in separate Command Prompt windows.

```cmd
.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
.venv-windows\Scripts\python.exe -m uvicorn forecast_api:app --host 127.0.0.1 --port 8000
npm.cmd --prefix frontend run dev
```

Open http://127.0.0.1:5173. The worker is a separate process. With no
`--stocks` argument it covers the full universe.

```cmd
.venv-windows\Scripts\python.exe forecast_job.py --watch
```

### Docker Compose

```cmd
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

The release opens at http://127.0.0.1:8080. Nginx serves the production
React build and proxies API requests. PostgreSQL stores forecast records
in a named volume. Set the password before starting a new database.
Startup settings are shown in `.env.example`.

The default Compose mode is **synthetic demo**. Published data and model
artifacts are outside the source release and Docker build context. Demo
mode generates stock price and NAV history, SHAP examples, and strategy
results from deterministic synthetic data. It does not call the live
feeds, issue scheduled forecasts or expose a private forecast ledger.

For a private research deployment, use `MARKET_DATA_MODE=research` with
your authorized `data/` snapshots and trusted `models/` artifacts.
The worker updates the saved daily snapshots and records prospective
forecasts during its post-close window. Check the **Model performance**
page for the latest worker status and use the saved session dates to
check freshness.

To migrate a local SQLite ledger into the Compose database in research mode:

```cmd
docker compose exec api python migrate_ledger.py
```

Migration inserts missing forecasts and preserves existing PostgreSQL
records on repeat runs. The Windows Python process also supports a
PostgreSQL `DATABASE_URL` for connecting to an existing server.

### Model evaluation and strategy runs

Training uses a chronological fit split, a separate early-stopping split,
three consecutive model-selection windows, and a final untouched test
split. The ensemble is selected for serving when its aggregate MAE is
lower than the previous-close baseline and it wins in at least two
selection windows. Otherwise, the worker records a last-close forecast.
Each new experiment keeps its validation windows, final metrics, random
seed, data fingerprint and version in the run directory. The Model
performance page shows active and archived versions. Use
`python activate_model.py SYMBOL RUN_ID` to reactivate a complete saved run.

Strategy Lab simulates the rolling XGBoost rule using prior-session
information and the selected date range, threshold and costs. The browser retains the last ten runs. Exported JSON includes the equity curve, session signals, entry and exit prices,
and the settings and data fingerprint needed to reproduce the result
from the matching snapshot. The buy-and-hold benchmark excludes costs.

### Public publishing

Publish the source or deploy the synthetic demo. Review provider usage
rights before enabling live market data on a public site. The Yahoo
Finance connector is configured for local research.
[Yahoo Terms of Service](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html)
and [yfinance upstream documentation](https://github.com/ranaroussi/yfinance/blob/main/README.md)
describe the provider terms that apply to that feed. Put any public
installation behind HTTPS through the hosting platform or a reverse proxy.

CI compiles the frontend and runs the Python suite, including an
isolated PostgreSQL migration test. Model weights, price snapshots,
ledgers, logs, local virtual environments, and credentials stay outside
the source archive.
