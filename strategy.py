from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
import pandas as pd

@dataclass
class Config:
    ema_fast: int = 9
    ema_slow: int = 21
    sma_trend: int = 50
    atr_period: int = 14
    pivot_n: int = 3
    lookback: int = 200
    level_tol_atr: float = 0.6
    min_touches: int = 2
    wick_ratio: float = 0.55
    error_body_frac: float = 0.5
    min_score: int = 4
    payout: float = 0.85
    expiry_candles: int = 1
    cooldown: int = 2

@dataclass
class Level:
    price: float
    touches: int

@dataclass
class Signal:
    direction: str
    score: int
    reasons: list[str] = field(default_factory=list)

    @property
    def confidence(self) -> int:
        # A display score, NOT a calibrated probability of winning.
        return min(99, max(0, self.score * 12))

def ema(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(span=n, adjust=False).mean()

def sma(series: pd.Series, n: int) -> pd.Series:
    return series.rolling(n).mean()

def atr(df: pd.DataFrame, n: int) -> pd.Series:
    previous_close = df["close"].shift()
    true_range = pd.concat([
        df["high"] - df["low"],
        (df["high"] - previous_close).abs(),
        (df["low"] - previous_close).abs()
    ], axis=1).max(axis=1)
    return true_range.rolling(n).mean()

def swing_points(df: pd.DataFrame, n: int):
    highs, lows = [], []
    high_values, low_values = df["high"].to_numpy(), df["low"].to_numpy()
    for i in range(n, len(df) - n):
        if high_values[i] == high_values[i-n:i+n+1].max():
            highs.append((i, float(high_values[i])))
        if low_values[i] == low_values[i-n:i+n+1].min():
            lows.append((i, float(low_values[i])))
    return highs, lows

def cluster(prices: list[float], tolerance: float, min_touches: int):
    result, group = [], []
    for price in sorted(prices):
        if group and price - group[-1] > tolerance:
            if len(group) >= min_touches:
                result.append(Level(float(np.mean(group)), len(group)))
            group = []
        group.append(price)
    if len(group) >= min_touches:
        result.append(Level(float(np.mean(group)), len(group)))
    return result

def find_levels(df: pd.DataFrame, cfg: Config, tolerance: float):
    highs, lows = swing_points(df, cfg.pivot_n)
    levels = cluster([p for _, p in highs] + [p for _, p in lows],
                     tolerance, cfg.min_touches)
    return levels, highs, lows

def body(c): return abs(float(c.close) - float(c.open))
def candle_range(c): return max(float(c.high) - float(c.low), 1e-12)
def upper_wick(c): return float(c.high) - max(float(c.open), float(c.close))
def lower_wick(c): return min(float(c.open), float(c.close)) - float(c.low)
def is_bull(c): return float(c.close) > float(c.open)
def is_bear(c): return float(c.close) < float(c.open)

def evaluate(frame: pd.DataFrame | None, cfg: Config) -> Signal | None:
    """Evaluate the most recent closed candle using the supplied strategy rules."""
    if frame is None or len(frame) < max(cfg.sma_trend, cfg.atr_period) + 2*cfg.pivot_n + 5:
        return None
    df = frame.tail(cfg.lookback).reset_index(drop=True)
    current_atr = atr(df, cfg.atr_period).iloc[-1]
    if not np.isfinite(current_atr) or current_atr <= 0:
        return None
    tolerance = float(current_atr) * cfg.level_tol_atr

    fast = ema(df["close"], cfg.ema_fast)
    slow = ema(df["close"], cfg.ema_slow)
    trend_sma = sma(df["close"], cfg.sma_trend)
    trend = 0
    if fast.iloc[-1] > slow.iloc[-1] > trend_sma.iloc[-1]:
        trend = 1
    elif fast.iloc[-1] < slow.iloc[-1] < trend_sma.iloc[-1]:
        trend = -1

    # Exclude current candle from pivot confirmation.
    levels, highs, lows = find_levels(df.iloc[:-1], cfg, tolerance)
    current, previous1, previous2 = df.iloc[-1], df.iloc[-2], df.iloc[-3]
    average_body = (df["close"] - df["open"]).abs().tail(10).mean()
    call_score = put_score = 0
    call_reasons, put_reasons = [], []

    def add(side, points, reason):
        nonlocal call_score, put_score
        if side == "CALL":
            call_score += points
            call_reasons.append(reason)
        else:
            put_score += points
            put_reasons.append(reason)

    # Wick rejection, failed breakouts, and alternating candles at clustered S/R.
    last_four = [df.iloc[-k] for k in (4, 3, 2, 1)]
    alternating = all(is_bull(a) != is_bull(b)
                      for a, b in zip(last_four, last_four[1:]))
    for level in levels:
        if (current.high >= level.price - tolerance and current.close < level.price
            and upper_wick(current) / candle_range(current) >= cfg.wick_ratio
            and upper_wick(current) > 2 * body(current)):
            add("PUT", 2, f"Upper-wick rejection at resistance {level.price:.5f} ({level.touches} touches)")
        if (current.low <= level.price + tolerance and current.close > level.price
            and lower_wick(current) / candle_range(current) >= cfg.wick_ratio
            and lower_wick(current) > 2 * body(current)):
            add("CALL", 2, f"Lower-wick rejection at support {level.price:.5f} ({level.touches} touches)")
        if previous1.close > level.price and current.close < level.price and level.price > current.close:
            add("PUT", 2, f"Failed breakout below {level.price:.5f}")
        if previous1.close < level.price and current.close > level.price and level.price < current.close:
            add("CALL", 2, f"Failed breakdown above {level.price:.5f}")
        if alternating and abs(float(current.high) - level.price) <= tolerance:
            add("PUT", 1, f"Alternating candles stalling near {level.price:.5f}")
        if alternating and abs(float(current.low) - level.price) <= tolerance:
            add("CALL", 1, f"Alternating candles holding near {level.price:.5f}")

    # Double top / bottom from confirmed swing points.
    if len(highs) >= 2:
        (_, high1), (_, high2) = highs[-2], highs[-1]
        if abs(high1-high2) <= tolerance and len(df)-1-highs[-1][0] <= 15 and current.close < min(high1, high2)-tolerance*0.5:
            add("PUT", 2, f"Double top near {(high1+high2)/2:.5f}")
    if len(lows) >= 2:
        (_, low1), (_, low2) = lows[-2], lows[-1]
        if abs(low1-low2) <= tolerance and len(df)-1-lows[-1][0] <= 15 and current.close > max(low1, low2)+tolerance*0.5:
            add("CALL", 2, f"Double bottom near {(low1+low2)/2:.5f}")

    # Small counter-trend "error candle" followed by trend continuation.
    if (trend == 1 and is_bear(current) and body(current) <= cfg.error_body_frac*average_body
        and is_bull(previous1) and is_bull(previous2) and current.close > slow.iloc[-1]):
        add("CALL", 3, "Small bearish error candle inside uptrend")
    if (trend == -1 and is_bull(current) and body(current) <= cfg.error_body_frac*average_body
        and is_bear(previous1) and is_bear(previous2) and current.close < slow.iloc[-1]):
        add("PUT", 3, "Small bullish error candle inside downtrend")

    if trend == 1:
        add("CALL", 1, "EMA9 > EMA21 > SMA50")
    elif trend == -1:
        add("PUT", 1, "EMA9 < EMA21 < SMA50")

    if call_score >= cfg.min_score and call_score > put_score:
        return Signal("CALL", call_score, call_reasons)
    if put_score >= cfg.min_score and put_score > call_score:
        return Signal("PUT", put_score, put_reasons)
    return None

def backtest(df: pd.DataFrame, cfg: Config, warmup: int = 80):
    wins = losses = ties = 0
    pnl, index = 0.0, max(warmup, cfg.sma_trend + 2)
    last_index = len(df) - cfg.expiry_candles - 1
    while index <= last_index:
        signal = evaluate(df.iloc[:index+1], cfg)
        if signal:
            entry = float(df.close.iloc[index])
            exit_price = float(df.close.iloc[index + cfg.expiry_candles])
            if exit_price == entry:
                ties += 1
            else:
                won = exit_price > entry if signal.direction == "CALL" else exit_price < entry
                if won:
                    wins += 1
                    pnl += cfg.payout
                else:
                    losses += 1
                    pnl -= 1.0
            index += cfg.cooldown + cfg.expiry_candles
        else:
            index += 1
    decided = wins + losses
    total = decided + ties
    return {
        "trades": total, "wins": wins, "losses": losses, "ties": ties,
        "win_rate": round(wins/decided*100, 2) if decided else 0.0,
        "breakeven_win_rate": round(100/(1+cfg.payout), 2),
        "net_units": round(pnl, 2)
    }
