"""
מנתח ביצועי פוסטים ב-Google Search Console.
מחזיר רשימת נושאים ממוינת לפי ביצועים - לשימוש במודול גילוי מילות מפתח.
"""

import json
import logging
import os
import re

logger = logging.getLogger(__name__)

SITE_URL = "sc-domain:goai.co.il"
DAYS_BACK = 90
CREDENTIALS_FILE = "credentials/gsc_service_account.json"
CREDENTIALS_ENV  = "GSC_SERVICE_ACCOUNT_JSON"


def _get_gsc_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    # GitHub Actions: credentials מגיעות כ-env variable
    if os.getenv(CREDENTIALS_ENV):
        info = json.loads(os.getenv(CREDENTIALS_ENV))
    elif os.path.exists(CREDENTIALS_FILE):
        with open(CREDENTIALS_FILE, encoding="utf-8") as f:
            info = json.load(f)
    else:
        raise FileNotFoundError("לא נמצאו credentials ל-GSC")

    creds = service_account.Credentials.from_service_account_info(
        info,
        scopes=["https://www.googleapis.com/auth/webmasters.readonly"]
    )
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def get_top_performing_topics(top_n: int = 15) -> list[str]:
    """
    שולף את הדפים עם הכי הרבה קליקים ב-90 הימים האחרונים.
    מחלץ מהם נושאים (מה-slug) ומחזיר רשימה ממוינת.
    """
    try:
        from datetime import datetime, timedelta

        service = _get_gsc_service()
        end_date   = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=DAYS_BACK)).strftime("%Y-%m-%d")

        response = service.searchanalytics().query(
            siteUrl=SITE_URL,
            body={
                "startDate": start_date,
                "endDate":   end_date,
                "dimensions": ["page"],
                "rowLimit": 50,
                "orderBy": [{"fieldName": "clicks", "sortOrder": "DESCENDING"}],
            }
        ).execute()

        rows = response.get("rows", [])
        if not rows:
            logger.info("GSC: אין נתונים עדיין (אתר חדש?)")
            return []

        topics = []
        for row in rows:
            url   = row["keys"][0]
            clicks = row.get("clicks", 0)
            if clicks < 1:
                continue
            topic = _url_to_topic(url)
            if topic:
                topics.append(topic)

        logger.info(f"GSC: נמצאו {len(topics)} נושאים מובילים")
        return topics[:top_n]

    except Exception as e:
        logger.warning(f"GSC נכשל ({e}) - ממשיך בלי נתוני ביצועים")
        return []


def _url_to_topic(url: str) -> str | None:
    """ממיר URL ל-slug קריא, כולל פענוח URL encoding."""
    from urllib.parse import unquote
    path = re.sub(r"https?://[^/]+", "", url).strip("/")
    if not path or path in ("", "blog", "category", "about", "contact"):
        return None
    path = unquote(path)
    return path.replace("-", " ").replace("_", " ")
