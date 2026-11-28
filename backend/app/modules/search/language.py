import re

from app.modules.search.ai_schemas import DetectedLanguage

TELUGU_SCRIPT_RE = re.compile(r"[\u0C00-\u0C7F]")
TENGLISH_MARKERS: frozenset[str] = frozenset(
    {
        "lo",
        "manchi",
        "ekkada",
        "mandula",
        "davakhana",
        "daggara",
        "kavali",
        "battalu",
        "bhojanam",
        "shopulu",
        "dukanam",
        "undi",
        "unnayi",
    }
)


def detect_language(query: str) -> DetectedLanguage:
    """Detect English, Telugu Unicode script, or Romanized Telugu (Tenglish)."""
    if TELUGU_SCRIPT_RE.search(query):
        return "te"
    tokens = set(re.findall(r"[a-z]+", query.lower()))
    if tokens & TENGLISH_MARKERS:
        return "te-Latn"
    return "en"
