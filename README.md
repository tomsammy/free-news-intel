# Free News Intel — Tech + Finance

Free, no-API-key news dashboard built on three high-star open-source-backed APIs:

| Source | Repo | Stars | Use |
|---|---|---|---|
| HackerNews/API | [HackerNews/API](https://github.com/HackerNews/API) | 13.5k | Tech news (Top/New/Best/Show/Ask) |
| Yahoo Finance public endpoints | [ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) | 26.2k | Market quotes (same endpoints yfinance wraps) |
| TickerTick-API | [hczhu/TickerTick-API](https://github.com/hczhu/TickerTick-API) | 145 | Stock news feed, free for commercial use |

Static single-file app (`index.html`, React via CDN). No build step, no secrets.

## Deploy to Vercel (free hobby plan)

**Option A — from GitHub (recommended, auto-deploys on push):**

1. Create a repo on GitHub, then:
   ```bash
   cd /home/sam/free-news-intel
   git init
   git add -A
   git commit -m "Free news intel UI"
   git branch -M main
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```
2. Go to https://vercel.com/new → Import the repo → Deploy (no settings needed).
3. Every `git push` redeploys automatically.

**Option B — Vercel CLI:**
```bash
cd /home/sam/free-news-intel
npx vercel        # first run links/creates the project
npx vercel --prod # ship to production
```

## Step 2 — Daily signals pipeline (FinBERT sentiment + backtest)

`.github/workflows/signals.yml` runs weekdays 22:00 UTC (plus manual
**Actions → Daily signals → Run workflow**):

1. `signals/fetch.py` — TickerTick (`z:all` + per-ticker, 8s throttle) + HN
2. `signals/sentiment.py` — `ProsusAI/finbert` (`★2.3k`) via Hugging Face;
   lexicon fallback keeps the workflow green if the model can't load
3. `signals/run.py` — yfinance prices, rolling `signals/history.json`
   (120d cap), no-look-ahead pairing (day-T return vs day-T-1 sentiment),
   Pearson corr + directional hit-rate, SPY gated backtest (`backtesting.py`)
4. Commits `signals.json` + `signals/history.json` — the UI's **Signals**
   tab reads `./signals.json` (same origin, works on Vercel static)

Status is `collecting` until 30 paired days accumulate; backtest honesty
over impressiveness. Research only, not investment advice.

## Custom domain (later)

Vercel → Project → Settings → Domains → Add your domain, then add the
shown `A` / `CNAME` records at your registrar. Free SSL is automatic.
Works on the free hobby plan (one-click, no code changes needed).
