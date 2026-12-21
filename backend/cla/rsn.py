import re

RSN_VALID = re.compile(r"[a-z0-9 _-]{1,12}")
RSN_RULE = "RSN must be 1-12 characters: letters, digits, spaces, '_' or '-'"

_SEPARATORS = re.compile(r"[\s_-]+")


def normalize_rsn(raw: str) -> str:
    """Canonical profile key: lowercase, `_`/`-` treated as spaces, whitespace collapsed."""
    return _SEPARATORS.sub(" ", raw).strip().lower()
