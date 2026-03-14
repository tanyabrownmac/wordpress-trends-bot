import logging
from pytrends.request import TrendReq
from modules.keyword_tracker import get_available_keyword

logger = logging.getLogger(__name__)

# רשימת נושאים רלוונטיים לגיל השלישי - משמשת כ-fallback וכבסיס לסינון
ELDERLY_AI_TOPICS = [
    "ChatGPT לגמלאים",
    "בינה מלאכותית לבריאות",
    "AI לתקשורת עם משפחה",
    "בינה מלאכותית לתחביבים",
    "ChatGPT לבישול ומתכונים",
    "AI לניהול תרופות",
    "בינה מלאכותית לנסיעות",
    "ChatGPT לכתיבת מכתבים",
    "AI לפנאי גיל שלישי",
    "בינה מלאכותית לזיכרון",
    "ChatGPT לשאלות בריאות",
    "AI לרכישות אונליין",
    "בינה מלאכותית לתרגום",
    "ChatGPT לעזרה בנכדים",
    "AI לארגון תמונות",
    "בינה מלאכותית לצפייה בסרטים",
    "ChatGPT לכסף ופנסיה",
    "AI לגינה ולטיפוח צמחים",
    "בינה מלאכותית לספרים ושמע",
    "ChatGPT לבדידות ושיחה",
    "AI לניהול בית חכם",
    "בינה מלאכותית לרופאים ובדיקות",
    "ChatGPT לתחביבי יצירה",
    "AI ליצירת תמונות",
    "בינה מלאכותית לזום וסקייפ",
]

# מילות מפתח AI לסינון ממגמות גוגל
AI_FILTER_TERMS = [
    "ai", "בינה", "chatgpt", "gpt", "claude", "gemini",
    "רובוט", "אוטומציה", "מחשב", "טכנולוגי"
]


def get_trending_ai_topics_israel() -> list:
    """שולף נושאים טרנדים מגוגל טרנדס ומסנן לנושאי AI."""
    try:
        pytrends = TrendReq(hl="he-IL", tz=120, timeout=(10, 25))
        pytrends.build_payload(
            kw_list=["בינה מלאכותית", "ChatGPT"],
            geo="IL",
            timeframe="now 7-d"
        )
        related = pytrends.related_queries()

        trending = []
        for kw in ["בינה מלאכותית", "ChatGPT"]:
            rising = related.get(kw, {}).get("rising")
            if rising is not None and not rising.empty:
                trending.extend(rising["query"].tolist()[:10])

        # סנן לנושאים שרלוונטיים לגיל שלישי
        filtered = [
            t for t in trending
            if _is_elderly_relevant(t)
        ]

        logger.info(f"Google Trends מצא {len(filtered)} נושאים רלוונטיים")
        return filtered

    except Exception as e:
        logger.warning(f"Google Trends נכשל ({e}) - עובר לרשימת fallback")
        return []


def _is_elderly_relevant(topic: str) -> bool:
    """בודק אם נושא רלוונטי לגיל שלישי."""
    topic_lower = topic.lower()
    elderly_keywords = [
        "בריאות", "רפואה", "גמלאי", "פנסיה", "משפחה", "נכד",
        "בית", "בישול", "תרופה", "רופא", "תחביב", "פנאי",
        "זיכרון", "שיחה", "עזרה", "פשוט", "קל"
    ]
    return any(kw in topic_lower for kw in elderly_keywords)


def pick_keyword() -> str:
    """בוחר מילת מפתח שלא נוצלה בחודש האחרון."""
    # נסה קודם ממגמות גוגל
    trending = get_trending_ai_topics_israel()
    combined = trending + ELDERLY_AI_TOPICS

    keyword = get_available_keyword(combined)
    if keyword:
        logger.info(f"מילת מפתח נבחרה: '{keyword}'")
        return keyword

    # אם כולן נוצלו, התחל מחדש מהראשונה
    logger.warning("כל מילות המפתח נוצלו לאחרונה - מתחיל מחדש")
    return ELDERLY_AI_TOPICS[0]
