"""Headline sentiment: FinBERT (ProsusAI/finbert) when available,
Loughran-McDonald-style lexicon fallback otherwise (CI-safe, never fails)."""
import re

# Small built-in finance lexicon for the fallback path.
POS = set("""beat beats exceeded exceeds record profit profits gain gains rally rallies
surge surges jump jumps upgrade upgrades outperform strong growth raise raised
optimistic bullish breakthrough approval approved deal partnership expansion dividend
buyback recovery recover rebound cut-costs efficiency""".split())
NEG = set("""miss misses downgrade downgrades weak loss losses fall falls drop drops
plunge tumble crash warning warns probe fraud lawsuit layoff layoffs cut cuts
bankrupt default delay delays recall hack breach fine penalty bearish risk
slowdown contraction deficit shortfall restate investigation sanction tariff""".split())
_WORD = re.compile(r"[a-z-]+")


def _lexicon_score(text):
    words = _WORD.findall(text.lower())
    if not words:
        return 0.0
    p = sum(1 for w in words if w in POS)
    n = sum(1 for w in words if w in NEG)
    if p == 0 and n == 0:
        return 0.0
    return (p - n) / (p + n)


_pipe = None
_backend = None


def backend():
    """'finbert' or 'lexicon' — resolved lazily, transformers optional."""
    global _pipe, _backend
    if _backend:
        return _backend
    try:
        from transformers import pipeline
        _pipe = pipeline("sentiment-analysis", model="ProsusAI/finbert", truncation=True)
        _backend = "finbert"
    except Exception as e:
        print(f"FinBERT unavailable ({e.__class__.__name__}), using lexicon fallback")
        _backend = "lexicon"
    return _backend


def score_texts(texts):
    """texts: list[str] -> (mean_score in [-1, 1], n). Score = P(pos) - P(neg)."""
    texts = [t for t in texts if t]
    if not texts:
        return 0.0, 0
    if backend() == "finbert":
        try:
            out = _pipe(texts, batch_size=32, truncation=True)
            s = 0.0
            for r in out:
                lbl = r["label"].lower()
                if lbl.startswith("pos"):
                    s += r["score"]
                elif lbl.startswith("neg"):
                    s -= r["score"]
            return s / len(texts), len(texts)
        except Exception as e:
            print(f"FinBERT inference failed ({e}), falling back to lexicon")
    scores = [_lexicon_score(t) for t in texts]
    return sum(scores) / len(scores), len(scores)
