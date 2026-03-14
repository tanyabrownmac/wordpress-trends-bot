import json
import logging
import anthropic
from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, CTA_TEXT

logger = logging.getLogger(__name__)

# קישורים קבועים שתמיד נכללים
FIXED_LINKS = [
    ("הקורס המלא לגיל השלישי", "https://goai.co.il/course"),
    ("מדריכים נוספים לבינה מלאכותית", "https://goai.co.il/blog"),
]


def _safe_parse_json(raw: str) -> dict:
    """פרסור JSON עמיד - מחלץ שדות גם אם ה-HTML שובר את הפורמט."""
    import re

    # נסה פרסור רגיל קודם
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # חלץ content_html בנפרד (הכי בעייתי), ואז פרסר את השאר
    # מחפש את הערך של content_html מהסוגריים הראשון עד לסוף הבלוק
    html_match = re.search(r'"content_html"\s*:\s*"(.*?)"\s*\}?\s*$', raw, re.DOTALL)
    if html_match:
        html_content = html_match.group(1)
        # הסר את content_html מה-JSON ופרסר את השאר
        json_without_html = raw[:html_match.start()].rstrip().rstrip(",") + "\n}"
        try:
            data = json.loads(json_without_html)
            # שחזר escape sequences ב-HTML
            html_content = html_content.replace('\\"', '"').replace('\\n', '\n').replace('\\t', '\t')
            data["content_html"] = html_content
            return data
        except json.JSONDecodeError:
            pass

    # fallback: חלץ שדות ידנית עם regex
    def extract_field(field: str) -> str:
        m = re.search(rf'"{field}"\s*:\s*"(.*?)"(?=\s*[,\}}])', raw, re.DOTALL)
        return m.group(1).replace('\\"', '"').replace('\\n', '\n') if m else ""

    def extract_array(field: str) -> list:
        m = re.search(rf'"{field}"\s*:\s*\[(.*?)\]', raw, re.DOTALL)
        if not m:
            return []
        return re.findall(r'"([^"]+)"', m.group(1))

    return {
        "title": extract_field("title"),
        "meta_description": extract_field("meta_description"),
        "slug": extract_field("slug"),
        "focus_keyword": extract_field("focus_keyword"),
        "tags": extract_array("tags"),
        "content_html": extract_field("content_html"),
    }


def generate_article(keyword: str, related_posts: list[dict] = None) -> dict:
    """
    מייצר מאמר SEO מלא בעברית מותאם לגיל השלישי.
    related_posts: רשימת dict עם title+link של פוסטים קיימים לקישור פנימי.
    מחזיר dict עם: title, content_html, meta_description, tags, slug, focus_keyword
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # בנה רשימת קישורים: קישורים דינמיים קודם, אחר כך קבועים
    dynamic_links = [
        (p["title"], p["link"]) for p in (related_posts or [])[:3]
    ]
    all_links = dynamic_links + FIXED_LINKS
    internal_link_text = "\n".join(
        f'- <a href="{url}">{title}</a>' for title, url in all_links[:4]
    )

    system_prompt = """אתה כותב תוכן מקצועי לאתר GoAI.co.il המתמחה בבינה מלאכותית לגיל השלישי.

קהל היעד: גמלאים ואנשים בני 60+ בישראל, ללא רקע טכנולוגי מוקדם.

כללי כתיבה:
- טון חם, נגיש ועידודי
- פסקאות קצרות (3-4 שורות)
- ללא מונחים טכניים - אם הכרחי, הסבר מיד
- מקף קצר (-) בלבד
- עברית תקנית נקייה"""

    user_prompt = f"""כתוב מאמר SEO בעברית בנושא: "{keyword}"

דרישות SEO חובה - עמוד בכולן בדיוק:

1. כותרת (title):
   - חייבת להכיל את מילת המפתח "{keyword}" בתחילתה
   - חייבת להכיל מספר (לדוגמה: "5 דרכים ש...", "3 סיבות...", "7 טיפים...")
   - דוגמה טובה: "5 דרכים ש-ChatGPT לגמלאים יכול לשפר את חייך"

2. META DESCRIPTION:
   - 150-160 תווים בדיוק
   - חייב להכיל את "{keyword}" במפורש
   - שאלה או הבטחה שמושכת קליק

3. SLUG (אנגלית בלבד):
   - תרגום/תעתיק של "{keyword}" לאנגלית
   - מילים מחוברות במקפים, ללא תווים מיוחדים
   - לדוגמה: "chatgpt-for-seniors" / "ai-health-elderly"

4. תוכן המאמר - חובות SEO:
   - אורך: לפחות 750 מילים (ספור בדיוק!)
   - המשפט הראשון חייב להכיל את "{keyword}"
   - "{keyword}" חייב להופיע לפחות 7 פעמים בגוף הטקסט (צפיפות ~1%)
   - לפחות 2 כותרות H2 חייבות להכיל את "{keyword}" או חלק ממנה
   - הוסף קישור חיצוני אחד אמין (Wikipedia, מאמר מחקר, אתר חדשות)
   - הוסף את הקישורים הפנימיים האלה בטבעיות בתוך הטקסט:
{internal_link_text}

5. מבנה המאמר:
   א. פסקת פתיחה: תשובה ישירה לשאלה הנפוצה + "{keyword}" במשפט הראשון
   ב. H2 עם "{keyword}": הסבר הנושא לגמלאים
   ג. H2: [מספר] דרכים מעשיות / טיפים (רשימה עם li)
   ד. H2 עם "{keyword}": שאלות נפוצות / חששות
   ה. סיום חיובי ומעודד

החזר JSON בדיוק בפורמט הזה:
{{
  "title": "כותרת עם מספר ו-{keyword}",
  "meta_description": "תיאור 150-160 תווים עם {keyword}",
  "slug": "english-slug-with-keyword",
  "tags": ["תג1", "תג2", "תג3", "תג4", "תג5"],
  "focus_keyword": "{keyword}",
  "content_html": "תוכן HTML מלא עם h2, p, ul/li, a href"
}}"""

    logger.info(f"מייצר מאמר עבור: '{keyword}'")

    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=6000,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}]
    )

    raw = message.content[0].text.strip()

    # נקה עטיפת markdown
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    if raw.endswith("```"):
        raw = raw[:-3].strip()

    article = _safe_parse_json(raw)

    # כתוב מעל כל מה שClaude החזיר - keyword תמיד מהקלט המקורי
    article["focus_keyword"] = keyword
    if not article.get("slug"):
        article["slug"] = keyword.lower().replace(" ", "-").replace("'", "")

    # הוסף CTA לסוף
    article["content_html"] = article["content_html"] + "\n" + CTA_TEXT

    logger.info(f"מאמר נוצר: '{article['title']}'")
    return article
