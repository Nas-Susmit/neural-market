# Neural Markets

Neural Markets is a full-stack NSE research terminal for **45 companies across 12 sectors**. It brings together Indian market breadth, price history, forecasts, walk-forward backtests, SHAP explanations, mutual-fund research, and personal-finance tools.

## What you can do

- **Market overview and stock research** cover gainers, losers, largest moves, sector breadth, history, RSI, watchlists, company news, and forecast previews for trained stocks.
- **Home and market news** provide a featured research chart, expandable top navigation, an IST clock, benchmark quotes, and day and week headline views.
- **Model performance** shows time-stamped forecasts, the previous-close baseline, actual closes when available, historical test metrics, and versioned training runs.
- **Strategy Lab** lets you choose a date range, signal threshold, and trading costs, then inspect or export the equity curve, drawdown, trade log, and run settings.
- **Mutual funds, Learn, and Calculators** cover NAV history, AMFI category flows, learning tracks and checkpoints, and 17 financial calculators. Lesson progress and downloadable notes stay in the browser.

## Architecture

| Component | Responsibility |
| --- | --- |
| React and TypeScript | Research terminal, browser watchlists, saved strategy runs, and paper-style charts |
| FastAPI | Market snapshots, forecast ledger, model records, SHAP, strategy runs, and fund endpoints |
| Python forecast worker | Refreshes daily snapshots, scores mature forecasts, and records the next forecast after market close |
| PostgreSQL or SQLite | PostgreSQL in Docker Compose and SQLite for a standalone local API |
| Streamlit | Original research dashboard and finance tools |

Market Overview ranks stocks with valid marks from the same reported session. Sector moves are equal-weight averages for the tracked universe. Market breadth compares advancers and decliners. Benchmark and intraday marks come from Yahoo Finance and show their source session. The model pipeline uses completed bars separately from the market board.

## Run locally on Windows

Install 64-bit Python 3.13 and Node.js 24. From Command Prompt in the repository root:

```cmd
py -3.13 -m venv .venv-windows
.venv-windows\Scripts\python.exe -m pip install --upgrade "pip>=26.2.2"
.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
```

A fresh checkout includes the source and dependency files. Generate model artifacts and price snapshots before opening research mode. Run the full training job for all 45 companies, or use `--stocks TCS` for a first run with one company.

```cmd
.venv-windows\Scripts\python.exe main.py
```

Start the API and frontend in separate Command Prompt windows.

```cmd
.venv-windows\Scripts\python.exe -m uvicorn forecast_api:app --host 127.0.0.1 --port 8000
```

```cmd
npm.cmd --prefix frontend run dev
```

Open [the research terminal](http://127.0.0.1:5173) or [the API documentation](http://127.0.0.1:8000/docs). On Linux and macOS, use `python3.13 -m venv .venv`, run Python with `.venv/bin/python`, and use `npm` for the frontend commands.

### Forecast worker and original dashboard

The local worker refreshes prices for all 45 companies by default and issues forecasts for trained symbols. Use `--stocks TCS INFY` to limit a run. With `--watch`, it checks for published daily bars during its weekday post-close window.

```cmd
.venv-windows\Scripts\python.exe forecast_job.py --watch
```

For the original Streamlit interface:

```cmd
.venv-windows\Scripts\python.exe -m streamlit run dashboard/app.py
```

## Docker Compose

Prepare the `data/` snapshots and `models/` artifacts with the training command above. Copy `.env.example` to `.env` if you want to change the port, database password, or data mode before startup.

```cmd
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Open [the Docker terminal](http://127.0.0.1:8080). Compose defaults to real-data research mode and keeps the ledger in a PostgreSQL volume. Synthetic mode is available for offline demonstrations by setting `MARKET_DATA_MODE=demo` before building. It generates labeled sample data and leaves the live forecast ledger idle.

To copy an existing local SQLite ledger into the Compose PostgreSQL database:

```cmd
docker compose exec api python migrate_ledger.py
```

The migration preserves existing destination records on repeat runs. The standalone API and worker also accept `DATABASE_URL` for an existing PostgreSQL server.

## Model and backtest methodology

The model combines an LSTM and XGBoost over a 30-session feature window. Training separates chronological fitting, early stopping, model selection, and held-out evaluation. The worker serves the ensemble when it beats the previous-close baseline overall and in at least two of three selection windows. Otherwise it records the previous close. The run metadata keeps the selection results, held-out metrics, model version, and input fingerprints.

Forecasts are recorded after the close and scored against the next completed session reported by the provider. The worker preserves the first forecast issued for a session. To activate a previously saved, validation-tested version, run `python activate_model.py SYMBOL RUN_ID`.

Strategy Lab uses rolling XGBoost signals based on prior sessions. Simulated trades enter at the open and exit at the close with a configurable cost per side. The buy-and-hold benchmark excludes costs. Exported runs include the settings, session signals, and snapshot fingerprint.

## Data and verification

Stock histories and benchmark marks come from Yahoo Finance via yfinance. Indian market headlines link to original coverage via Google News. Tax calculators apply assumptions entered by the user and the Learn section links to official guidance. Scheme NAV history comes from [MFAPI.in](https://www.mfapi.in/docs/), and subscriptions and redemptions come from [AMFI monthly reports](https://www.amfiindia.com/research-information/amfi-monthly). Fund flows are category totals, and each NAV and market snapshot carries its source date.

Generated snapshots, model weights, databases, logs, and environment values stay local. The release workflow compiles the React build and runs Python tests, including the PostgreSQL migration test against an isolated service.

```cmd
.venv-windows\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd --prefix frontend run build
docker compose config --quiet
```

## Deployment safeguards

The proxy limits request body sizes, rates, connection counts, and time spent waiting for requests. The API validates inputs and bounds concurrent model work and upstream data requests. Production responses set a Content Security Policy, clickjacking protection, and other security headers. Calculator responses through the proxy use `Cache-Control: no-store`.

Compose binds the web service to loopback by default. Before exposing it publicly, terminate TLS at the hosting edge, set a unique PostgreSQL password, and configure trusted client IP forwarding and upstream traffic protection for that host. Keep the API and database ports private.

## License

[MIT](LICENSE)
