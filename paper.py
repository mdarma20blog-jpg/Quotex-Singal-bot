class PaperAccount:
    """In-memory paper replay. No real broker orders are sent."""
    def __init__(self, stake=1.0, payout=0.85, expiry_candles=1):
        self.stake = float(stake)
        self.payout = float(payout)
        self.expiry_candles = int(expiry_candles)
        self.reset()

    def reset(self):
        self.balance = 0.0
        self.wins = self.losses = self.ties = 0
        self.indices = {}
        self.cooldowns = {}

    def attach(self, pair, df):
        self.indices[pair] = max(80, 52)

    def summary(self):
        decided = self.wins + self.losses
        return {
            "balance": round(self.balance, 2),
            "trades": decided + self.ties,
            "wins": self.wins, "losses": self.losses, "ties": self.ties,
            "win_rate": round(self.wins/decided*100, 2) if decided else 0.0
        }

    def step(self, pair, df, cfg):
        from strategy import evaluate
        index = self.indices.get(pair, max(80, cfg.sma_trend + 2))
        if index >= len(df) - cfg.expiry_candles:
            return {"message": "Replay complete for this CSV.", "paper": self.summary()}
        signal = evaluate(df.iloc[:index+1], cfg)
        message = "NO SIGNAL"
        signal_info = None
        if signal:
            entry = float(df.close.iloc[index])
            exit_price = float(df.close.iloc[index + cfg.expiry_candles])
            signal_info = {"direction": signal.direction, "score": signal.score,
                           "reasons": signal.reasons, "entry": entry, "exit": exit_price}
            if entry == exit_price:
                self.ties += 1
                message = "TIE"
            else:
                won = exit_price > entry if signal.direction == "CALL" else exit_price < entry
                if won:
                    self.wins += 1
                    self.balance += self.stake*self.payout
                    message = "WIN"
                else:
                    self.losses += 1
                    self.balance -= self.stake
                    message = "LOSS"
        self.indices[pair] = index + 1
        return {"message": message, "signal": signal_info, "paper": self.summary(),
                "replay_index": index}
