"""
מודול אינדוקס: מודיע למנועי חיפוש על פוסט חדש מיד לאחר פרסום.
- IndexNow: Bing, Yandex, Seznam ועוד
- Google: ping ל-sitemap
"""

import logging
import requests
from config import WP_URL
import os

logger = logging.getLogger(__name__)

INDEXNOW_KEY = os.getenv("INDEXNOW_KEY", "")
SITE_DOMAIN = WP_URL.replace("https://", "").replace("http://", "").rstrip("/")

# מנועים שתומכים ב-IndexNow
INDEXNOW_ENDPOINTS = [
    "https://api.indexnow.org/indexnow",
    "https://www.bing.com/indexnow",
    "https://yandex.com/indexnow",
]


def _ping_indexnow(post_url: str) -> bool:
    """שולח פינג IndexNow לכל המנועים הנתמכים."""
    if not INDEXNOW_KEY:
        logger.warning("INDEXNOW_KEY לא מוגדר — מדלג על IndexNow")
        return False

    payload = {
        "host": SITE_DOMAIN,
        "key": INDEXNOW_KEY,
        "keyLocation": f"https://{SITE_DOMAIN}/{INDEXNOW_KEY}.txt",
        "urlList": [post_url],
    }

    success = False
    for endpoint in INDEXNOW_ENDPOINTS:
        try:
            resp = requests.post(endpoint, json=payload, timeout=10)
            if resp.status_code in (200, 202):
                logger.info(f"IndexNow OK ({endpoint.split('/')[2]}): {post_url}")
                success = True
            else:
                logger.warning(f"IndexNow {endpoint.split('/')[2]}: {resp.status_code}")
        except Exception as e:
            logger.warning(f"IndexNow {endpoint} נכשל: {e}")

    return success


def _ping_google_sitemap() -> bool:
    """שולח ping ל-Google עם כתובת ה-sitemap."""
    sitemap_url = f"{WP_URL}/sitemap.xml"
    try:
        resp = requests.get(
            "https://www.google.com/ping",
            params={"sitemap": sitemap_url},
            timeout=10
        )
        if resp.status_code == 200:
            logger.info(f"Google sitemap ping OK: {sitemap_url}")
            return True
        else:
            logger.warning(f"Google sitemap ping: {resp.status_code}")
            return False
    except Exception as e:
        logger.warning(f"Google sitemap ping נכשל: {e}")
        return False


def notify_search_engines(post_url: str):
    """
    מודיע לכל מנועי החיפוש על פוסט חדש.
    קורא לאחר publish_post() ב-main.py.
    """
    logger.info(f"שולח הודעות אינדוקס עבור: {post_url}")
    _ping_indexnow(post_url)
    _ping_google_sitemap()
