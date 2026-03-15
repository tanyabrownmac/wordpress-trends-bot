"""
GoAI Autopublisher - מערכת פרסום אוטומטי לאתר GoAI.co.il
מריץ פעם ב-2 ימים ע"י GitHub Actions
"""

import logging
import sys
import os
from datetime import datetime

from config import LOG_FILE
from modules.keyword_discovery import pick_keyword
from modules.content_generator import generate_article
from modules.wordpress_publisher import publish_post, get_related_posts
from modules.keyword_tracker import mark_keyword_used
from modules.indexer import notify_search_engines


def setup_logging():
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ]
    )


def main():
    setup_logging()
    logger = logging.getLogger("main")
    logger.info("=" * 60)
    logger.info(f"GoAI Autopublisher מתחיל - {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    try:
        # שלב 1: בחר מילת מפתח
        logger.info("שלב 1: גילוי מילת מפתח...")
        keyword = pick_keyword()
        logger.info(f"נבחרה מילת מפתח: '{keyword}'")

        # שלב 2: שלוף פוסטים קשורים לקישורים פנימיים
        logger.info("שלב 2: איתור פוסטים קשורים לקישורים פנימיים...")
        related = get_related_posts(keyword)

        # שלב 3: צור תוכן
        logger.info("שלב 3: יצירת מאמר עם Claude...")
        article = generate_article(keyword, related_posts=related)
        logger.info(f"מאמר נוצר: '{article['title']}'")

        # שלב 4: העלה ל-WordPress
        logger.info("שלב 4: העלאה ל-WordPress...")
        result = publish_post(article)

        # שלב 5: סמן מילת מפתח כנוצלת
        mark_keyword_used(keyword)

        # שלב 6: הודע למנועי חיפוש
        logger.info("שלב 6: שליחת הודעות אינדוקס למנועי חיפוש...")
        notify_search_engines(result["link"])

        logger.info("=" * 60)
        logger.info("SUCCESS - הפרסום הצליח!")
        logger.info(f"כותרת:    {article['title']}")
        logger.info(f"מילת מפתח: {keyword}")
        logger.info(f"Post ID:   {result['id']}")
        logger.info(f"Status:    {result['status']}")
        logger.info(f"קישור:     {result['link']}")
        logger.info(f"עריכה:     {result['admin_url']}")
        logger.info("=" * 60)

    except Exception as e:
        logger.error("=" * 60)
        logger.error(f"FAILURE - הפרסום נכשל: {e}", exc_info=True)
        logger.error("=" * 60)
        sys.exit(1)


if __name__ == "__main__":
    main()
