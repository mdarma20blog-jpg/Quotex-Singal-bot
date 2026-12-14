from __future__ import annotations
from flask import Flask, jsonify, render_template, request
import pandas as pd
from strategy import Config, evaluate, backtest
from paper import PaperAccount

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024

CFG = Config()
PAPER = PaperAccount(stake=1.0, payout=CFG.payout, expiry_candles=CFG.expiry_candles)
# Keep the supplied symbol as-is until the user verifies it.
PAIRS = [
    "USD/BRL (OTC)", "EUR/NZD (OTC)", "USD/COP (OTC)", "USD/INR (OTC)",
    "USD/ARS (OTC)", "USD/BDT (OTC)", "NZD/JPY (OTC)", "NZD/CAD (OTC)",
    "USD/ZAR (OTC)", "CAD/CHF (OTC)", "USD/MAN (OTC) [verify symbol]",
    "USD/DZD (OTC)", "NZD/CHF (OTC)", "USD/PKR (OTC)", "AUD/NZD (OTC)",
    "USD/IDR (OTC)", "USD/NGN (OTC)", "USD/PHP (OTC)", "NZD/USD (OTC)",
    "GBP/NZD (OTC)", "USD/EGP (OTC)"
]
DATA: dict[str, pd.DataFrame] = {}

def read_candles(file) -> pd.DataFrame:
    df = pd.read_csv(file)
    df.columns = [str(c).strip().lower() for c in df.columns]
    needed = {"open", "high", "low", "close"}
    missing = needed - set(df.columns)
    if missing:
        raise ValueError("Missing CSV columns: " + ", ".join(sorted(missing)))
    for col in needed:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=list(needed)).reset_index(drop=True)
    if len(df) < 80:
        raise ValueError("At least 80 valid one-minute candles are required.")
    if (df["high"] < df[["open", "close", "low"]].max(axis=1)).any():
        raise ValueError("Invalid OHLC row: high must be the largest price.")
    if (df["low"] > df[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError("Invalid OHLC row: low must be the smallest price.")
    return df

@app.get("/")
def home():
    return render_template("index.html", pairs=PAIRS)

@app.get("/api/status")
def api_status():
    rows = []
    for pair in PAIRS:
        df = DATA.get(pair)
        sig = evaluate(df, CFG) if df is not None else None
        rows.append({
            "pair": pair,
            "data_loaded": df is not None,
            "candles": len(df) if df is not None else 0,
            "direction": sig.direction if sig else "WAIT",
            "score": sig.score if sig else 0,
            "confidence": sig.confidence if sig else 0,
            "reasons": sig.reasons if sig else [],
            "last_close": float(df.close.iloc[-1]) if df is not None else None,
            "signal_time": str(df.time.iloc[-1]) if df is not None and "time" in df.columns else None,
            "data_mode": "CSV REPLAY" if df is not None else "NO DATA"
        })
    return jsonify({
        "brand": "QUOTEX SIGNAL BOT",
        "feed_notice": "CSV / PAPER MODE. No official Quotex live feed or order execution is connected.",
        "pairs": rows,
        "paper": PAPER.summary()
    })

@app.post("/api/upload")
def upload_csv():
    pair = request.form.get("pair", "")
    file = request.files.get("file")
    if pair not in PAIRS:
        return jsonify(error="Please select one of the listed pairs."), 400
    if not file or not file.filename.lower().endswith(".csv"):
        return jsonify(error="Please upload a .csv file."), 400
    try:
        df = read_candles(file)
    except Exception as exc:
        return jsonify(error=str(exc)), 400
    DATA[pair] = df
    PAPER.attach(pair, df)
    return jsonify(message=f"Loaded {len(df)} candles for {pair}.", pair=pair)

@app.post("/api/backtest")
def run_backtest():
    pair = request.form.get("pair", "")
    if pair not in DATA:
        return jsonify(error="Upload CSV data for this pair first."), 400
    return jsonify(pair=pair, **backtest(DATA[pair], CFG))

@app.post("/api/paper/step")
def paper_step():
    payload = request.get_json(silent=True) or {}
    pair = payload.get("pair", "")
    if pair not in DATA:
        return jsonify(error="Upload CSV data for this pair first."), 400
    return jsonify(PAPER.step(pair, DATA[pair], CFG))

@app.post("/api/paper/reset")
def paper_reset():
    PAPER.reset()
    for pair, df in DATA.items():
        PAPER.attach(pair, df)
    return jsonify(PAPER.summary())

@app.get("/health")
def health():
    return jsonify(ok=True, pairs=len(PAIRS), loaded=len(DATA))

if __name__ == "__main__":
    # Local development only. For deployment, use gunicorn/waitress and disable debug.
    app.run(host="0.0.0.0", port=5000, debug=False)
