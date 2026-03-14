import json
import os
from datetime import datetime, timedelta
from config import DATA_FILE, KEYWORD_COOLDOWN_DAYS


def load_used_keywords() -> dict:
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_used_keywords(data: dict):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def is_keyword_available(keyword: str) -> bool:
    used = load_used_keywords()
    if keyword not in used:
        return True
    last_used = datetime.fromisoformat(used[keyword])
    return datetime.now() - last_used > timedelta(days=KEYWORD_COOLDOWN_DAYS)


def mark_keyword_used(keyword: str):
    used = load_used_keywords()
    used[keyword] = datetime.now().isoformat()
    save_used_keywords(used)


def get_available_keyword(candidates: list) -> str | None:
    for kw in candidates:
        if is_keyword_available(kw):
            return kw
    return None
