import unicodedata


def normalise(s: str) -> str:
    """Lowercase and strip diacritics (ą→a, ć→c, ę→e, ł→l, etc.)."""
    s = s.lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s
