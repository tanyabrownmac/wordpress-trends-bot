import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
WP_URL = os.getenv("WP_URL", "https://goai.co.il").rstrip("/")
WP_USERNAME = os.getenv("WP_USERNAME")
WP_APP_PASSWORD = os.getenv("WP_APP_PASSWORD")
WP_POST_STATUS = os.getenv("WP_POST_STATUS", "draft")

CLAUDE_MODEL = "claude-sonnet-4-6"
ARTICLE_WORD_COUNT = 800
KEYWORD_COOLDOWN_DAYS = 30

# CTA לקורס
CTA_TEXT = """
<div style="background:#f0f8ff; border-right:4px solid #0066cc; padding:20px; margin:30px 0; border-radius:8px;">
<h3>רוצה ללמוד איך בינה מלאכותית יכולה לעזור לך בחיי היומיום?</h3>
<p>הצטרפו לקורס <strong>"בינה בחיים"</strong> - הקורס הפשוט, המעשי והמותאם במיוחד לגיל השלישי.</p>
<p>ללא ניסיון מוקדם, ללא מונחים מסובכים - רק כלים שעובדים.</p>
<p><a href="https://goai.co.il/bina4life.html" target="_blank" style="background:#0066cc; color:white; padding:12px 24px; text-decoration:none; border-radius:6px; display:inline-block; margin-top:10px;">לפרטים על הקורס &gt;&gt;</a></p>
</div>
"""

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
UNSPLASH_ACCESS_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "")
INDEXNOW_KEY = os.getenv("INDEXNOW_KEY", "")

DATA_FILE = "data/used_keywords.json"
LOG_FILE = "logs/autopublisher.log"
