"""Turn one of the user's own posts into a few numbers, then let the text go.

Only derived features are returned and stored. Other people's words are removed first:
quoted lines, markup, links and mentions never reach the feature extractor.
"""

import html
import re
from functools import lru_cache

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"(?i)<br\s*/?>|</p>")
_URL = re.compile(r"https?://\S+")
_MENTION = re.compile(r"(?<![\w@])@[\w.-]+(?:@[\w.-]+)?")
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
_FIRST_PERSON = {"i", "me", "my", "mine", "myself", "i'm", "i've", "i'll", "i'd"}


@lru_cache
def _analyzer() -> SentimentIntensityAnalyzer:
    return SentimentIntensityAnalyzer()


def sanitize(text: str) -> str:
    text = _BREAK.sub("\n", text)
    text = html.unescape(_TAG.sub(" ", text))
    own_lines = [line for line in text.splitlines() if not line.lstrip().startswith(">")]
    text = _MENTION.sub(" ", _URL.sub(" ", "\n".join(own_lines)))
    return re.sub(r"\s+", " ", text).strip()


def extract(text: str) -> dict:
    clean = sanitize(text)
    words = [w.lower() for w in _WORD.findall(clean)]
    count = len(words)
    letters = [c for c in clean if c.isalpha()]
    caps = sum(1 for c in letters if c.isupper()) / len(letters) if len(letters) >= 10 else 0.0
    exclaim = min(clean.count("!") / count, 1.0) if count else 0.0
    scores = _analyzer().polarity_scores(clean) if clean else {"compound": 0.0, "neu": 1.0}
    # No lexicon word matched (very short or non-English text): unknown, not neutral.
    sentiment = None if scores["neu"] >= 1.0 and scores["compound"] == 0.0 else scores["compound"]
    return {
        "words": count,
        "chars": len(clean),
        "sentiment": sentiment,
        "intensity": round(caps + exclaim, 4),
        "first_person": round(sum(w in _FIRST_PERSON for w in words) / count, 4) if count else None,
        "diversity": round(len(set(words)) / count, 4) if count >= 5 else None,
    }
