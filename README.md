# QUOTEX SIGNAL BOT

A Flask web dashboard starter for 21 user-listed OTC symbols. It includes the supplied scoring strategy, CSV backtesting, and in-memory paper replay.

## Folder structure

```text
quotex_signal_bot/
├── app.py
├── strategy.py
├── paper.py
├── requirements.txt
├── README.md
├── templates/
│   └── index.html
└── static/
    ├── style.css
    └── app.js
```

## Run locally

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`. On a phone connected to the same Wi-Fi, use the computer's LAN IP and port 5000.

## CSV format

Required columns: `open,high,low,close`; optional column: `time`.
Each row must be a completed 1-minute candle in chronological order. Upload a separate CSV for each pair.

## Important limitations

- **No live Quotex feed or order execution:** no official public Quotex API adapter is included. This app only processes uploaded CSV candles and paper-replays them.
- **Fetch polling is not live market data:** the browser refreshes the backend every five seconds. New signals appear only when the backend receives updated candle data. A future authorized feed adapter must update the in-memory data store.
- **Countdown:** the displayed countdown is a local clock estimate for the next minute, not a broker-confirmed entry or expiry timer.
- **Confidence:** score × 12, capped at 99. It is a visual score indicator, not a probability of winning.
- **USD/MAN:** preserved exactly as supplied and marked for verification. It is not silently changed to USD/MXN or another symbol.
- **Paper account:** balance and replay cursor are held in memory and reset when the server restarts.
- **Strategy:** `strategy.py` includes EMA alignment, ATR-clustered swing levels, wick rejection, alternating candles, error candle continuation, double top/bottom and failed breakout logic. Validate its assumptions on out-of-sample data before relying on results.

## Before public deployment

Use a production WSGI server, authentication, CSRF protection, persistent storage, rate limiting, structured logs, secure upload handling and a broker-authorized data source. Do not expose the development server directly to the internet.
