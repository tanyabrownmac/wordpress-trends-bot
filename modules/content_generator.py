import logging
import anthropic
from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, ARTICLE_WORD_COUNT, CTA_TEXT

logger = logging.getLogger(__name__)


def generate_article(keyword: str) -> dict:
    """
    מייצר מאמר SEO/GEO בעברית מותאם לגיל השלישי.
    מחזיר dict עם: title, content, meta_description, tags, slug
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    system_prompt = """אתה כותב תוכן מקצועי לאתר GoAI.co.il המתמחה בבינה מלאכותית לגיל השלישי.

קהל היעד: גמלאים ואנשים בני 60+ בישראל, ללא רקע טכנולוגי מוקדם.

כללי כתיבה חובה:
- טון חם, נגיש ועידודי - כאילו מסביר לחבר טוב
- פסקאות קצרות (3-4 שורות מקסימום)
- ללא מונחים טכניים - אם חייב להשתמש במונח, הסבר אותו מיד
- השתמש במקף קצר (-) בלבד, לא במקף ארוך
- כתוב בעברית תקנית ונקייה
- הימנע ממשפטים מורכבים עם הרבה פסוקיות

מבנה SEO/GEO חובה:
1. פתח עם תשובה ישירה ותמציתית לשאלה הנפוצה ביותר על הנושא (2-3 משפטים)
2. הסבר בפשטות מה זה ולמה זה רלוונטי לגמלאים
3. 3-4 דוגמאות/טיפים מעשיים מחיי היומיום
4. התמודדות עם חשש נפוץ אחד
5. סיום חיובי ומעודד

אל תכלול CTA - הוא יוסף אוטומטית."""

    user_prompt = f"""כתוב מאמר בעברית בנושא: "{keyword}"

הדרישות:
- אורך: {ARTICLE_WORD_COUNT} מילים בערך
- כותרת H1 אחת בתחילה (ללא תגית HTML, רק הטקסט)
- תת-כותרות H2 בתוך המאמר
- מותאם ל-SEO: כלול את מילת המפתח בכותרת, בפסקה הראשונה ועוד 3-4 פעמים בטבעיות

פורמט התשובה (JSON בדיוק כך):
{{
  "title": "כותרת המאמר",
  "meta_description": "תיאור קצר ל-SEO, 150-160 תווים",
  "slug": "slug-in-english-for-url",
  "tags": ["תג1", "תג2", "תג3", "תג4", "תג5"],
  "content_html": "תוכן המאמר בפורמט HTML עם תגיות h2, p, ul/li"
}}"""

    logger.info(f"מייצר מאמר עבור: '{keyword}'")

    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}]
    )

    raw = message.content[0].text.strip()

    # נקה עטיפת markdown אם קיימת
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    if raw.endswith("```"):
        raw = raw[:-3].strip()

    import json
    article = json.loads(raw)

    # הוסף CTA לסוף התוכן
    article["content_html"] = article["content_html"] + "\n" + CTA_TEXT

    logger.info(f"מאמר נוצר: '{article['title']}'")
    return article
