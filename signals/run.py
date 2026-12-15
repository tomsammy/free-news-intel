"""Daily signals: TickerTick news -> FinBERT/lexicon sentiment -> yfinance
prices -> rolling history -> correlation + SPY gated backtest -> signals.json.

No look-ahead: day-T return is explained by day-(T-1) sentiment only.
Needs 30+ days of history before stats are meaningful (status: collecting).
"""
import datetime
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import tt_feed  # noqa: E402
from sentiment import score_texts, backend  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.path.join(ROOT, "signals", "history.json")
OUT = os.path.join(ROOT, "signals.json")
WATCH = ["AAPL", "MSFT", "NVDA", "TSLA", "SPY"]
SENT_THRESHOLD = 0.05
MIN_DAYS = 30
MAX_DAYS = 120
DISCLAIMER = ("Research only, not investment advice. Sentiment correlates with "
              "coverage, not with future returns.")


def _pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0 or vy <= 0:
        return None
    return cov / math.sqrt(vx * vy)


def collect_news():
    """Returns {ticker: [texts]} for today."""
    per_ticker = {t: [] for t in WATCH}
    all_stories = tt_feed("z:all", n=100)
    print(f"z:all -> {len(all_stories)} stories")
    for s in all_stories:
        text = f"{s.get('title', '')}. {s.get('description', '') or ''}"
        for tag in (s.get("tags") or []):
            t = tag.upper()
            if t in per_ticker:
                per_ticker[t].append(text)
    for t in WATCH:
        try:
            mine = tt_feed(f"z:{t.lower()}", n=30)
        except Exception as e:
            print(f"z:{t.lower()} failed, continuing with z:all attribution: {e}")
            continue
        print(f"z:{t.lower()} -> {len(mine)} stories")
        for s in mine:
            per_ticker[t].append(f"{s.get('title', '')}. {s.get('description', '') or ''}")
    return per_ticker


def fetch_prices():
    """{ticker: {date: close}} last ~130d via yfinance (server-side, no CORS issue)."""
    import yfinance as yf
    out = {}
    for t in WATCH:
        try:
            df = yf.download(t, period="6mo", interval="1d", progress=False, auto_adjust=True)
            closes = df["Close"].dropna()
            # flatten possible MultiIndex columns
            closes = closes.iloc[:, 0] if hasattr(closes, "iloc") and closes.ndim > 1 else closes
            out[t] = {str(d.date()): float(c) for d, c in closes.items()}
        except Exception as e:
            print(f"price fetch failed for {t}: {e}")
            out[t] = {}
    return out


def load_history():
    if os.path.exists(HIST):
        with open(HIST) as f:
            return json.load(f)
    return {"days": []}


def run_backtest(prices_spy, sent_by_date):
    """backtesting.py: buy&hold vs long-only-when-prev-sentiment-positive on SPY."""
    try:
        import pandas as pd
        from backtesting import Backtest, Strategy
    except Exception as e:
        print(f"backtesting.py unavailable: {e}")
        return None
    dates = sorted(set(prices_spy) & set(sent_by_date))
    if len(dates) < MIN_DAYS + 1:
        return {"status": "collecting", "days": len(dates)}
    closes = [prices_spy[d] for d in dates]
    df = pd.DataFrame(
        {"Open": closes, "High": closes, "Low": closes, "Close": closes, "Volume": [1] * len(closes)},
        index=pd.to_datetime(dates),
    )
    sig = [1 if sent_by_date.get(d, 0) > SENT_THRESHOLD else 0 for d in dates]

    class SentGated(Strategy):
        def init(self):
            pass

        def next(self):
            i = len(self.data) - 1
            if sig[i] and not self.position:
                self.buy()
            elif not sig[i] and self.position:
                self.position.close()

    gated = Backtest(df, SentGated, cash=10000, commission=0.002).run()
    bh_ret = (closes[-1] / closes[0] - 1) * 100
    return {
        "status": "ok",
        "days": len(dates),
        "buy_hold_pct": round(bh_ret, 1),
        "gated_pct": round(float(str(gated["Return [%]"]).rstrip(" %")) if "%" in str(gated["Return [%]"]) else float(gated["Return [%]"]), 1),
        "trades": int(gated["# Trades"]),
    }


def main():
    today = datetime.date.today().isoformat()
    news = collect_news()
    backend_name = backend()
    today_sent = {}
    for t, texts in news.items():
        mean, n = score_texts(texts)
        today_sent[t] = {"sentiment": round(mean, 4), "n": n}
        print(f"{t}: sent={mean:+.3f} n={n}")

    hist = load_history()
    hist["days"] = [d for d in hist["days"] if d.get("date") != today]
    hist["days"].append({"date": today, "tickers": today_sent})
    hist["days"] = hist["days"][-MAX_DAYS:]
    os.makedirs(os.path.dirname(HIST), exist_ok=True)
    with open(HIST, "w") as f:
        json.dump(hist, f)

    prices = fetch_prices()
    day_idx = {d["date"]: d["tickers"] for d in hist["days"]}
    dates = sorted(day_idx)

    tickers_out = {}
    for t in WATCH:
        sents, rets = [], []
        closes = prices.get(t, {})
        for i in range(1, len(dates)):
            prev, cur = dates[i - 1], dates[i]
            s = (day_idx[prev].get(t) or {}).get("sentiment")
            c0, c1 = closes.get(prev), closes.get(cur)
            if s is None or c0 is None or c1 is None or c0 <= 0:
                continue
            sents.append(s)
            rets.append((c1 - c0) / c0)
        n = len(rets)
        hit = None
        corr = _pearson(sents, rets) if n >= MIN_DAYS else None
        if closes:
            last_close = closes.get(today) or closes[sorted(closes)[-1]]
        else:
            last_close = None
        if n >= MIN_DAYS:
            strong = [(s, r) for s, r in zip(sents, rets) if abs(s) > SENT_THRESHOLD]
            if strong:
                hit = sum(1 for s, r in strong if (s > 0) == (r > 0)) / len(strong)
        tickers_out[t] = {
            "sentiment": today_sent[t]["sentiment"],
            "n": today_sent[t]["n"],
            "price": round(last_close, 2) if last_close else None,
            "paired_days": n,
            "hit_rate": round(hit, 3) if hit is not None else None,
            "corr": round(corr, 3) if corr is not None else None,
            "status": "ok" if n >= MIN_DAYS else "collecting",
        }

    spy_sent = {d: (day_idx[d].get("SPY") or {}).get("sentiment", 0.0) for d in dates}
    signals = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sentiment_backend": backend_name,
        "tickers": tickers_out,
        "backtest": run_backtest(prices.get("SPY", {}), spy_sent),
        "disclaimer": DISCLAIMER,
    }
    with open(OUT, "w") as f:
        json.dump(signals, f, indent=2)
    print(f"wrote {OUT} backend={backend_name} days={len(dates)}")


if __name__ == "__main__":
    main()
