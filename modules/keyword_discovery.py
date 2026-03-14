import logging
from pytrends.request import TrendReq
from modules.keyword_tracker import get_available_keyword
from modules.gsc_analyzer import get_top_performing_topics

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


def _build_gsc_boosted_topics(gsc_topics: list) -> list:
    """
    ממפה נושאים מ-GSC (באנגלית מה-slug) לנושאים עברים דומים מהרשימה שלנו.
    מחזיר רשימה של מילות מפתח עבריות שקיבלו boost מ-GSC.
    """
    boosted = []
    for gsc_topic in gsc_topics:
        gsc_lower = gsc_topic.lower()
        for candidate in ELDERLY_AI_TOPICS:
            # בדוק אם יש חפיפה מילולית בסיסית (AI, chatgpt, בריאות וכו')
            for word in gsc_lower.split():
                if len(word) > 3 and word in candidate.lower():
                    if candidate not in boosted:
                        boosted.append(candidate)
                    break
    return boosted


def pick_keyword() -> str:
    """
    בוחר מילת מפתח שלא נוצלה בחודש האחרון.
    סדר עדיפות:
    1. נושאים שמניבים ביצועים טובים ב-GSC (נושאים דומים)
    2. מגמות Google Trends
    3. רשימת fallback קבועה
    """
    # GSC - נושאים מוכחים
    gsc_topics = get_top_performing_topics()
    gsc_boosted = _build_gsc_boosted_topics(gsc_topics) if gsc_topics else []
    if gsc_boosted:
        logger.info(f"GSC boost: {len(gsc_boosted)} נושאים בעדיפות גבוהה")

    # Google Trends
    trending = get_trending_ai_topics_israel()

    # סדר עדיפות: GSC > Trends > fallback (ללא כפילויות)
    seen = set()
    combined = []
    for kw in gsc_boosted + trending + ELDERLY_AI_TOPICS:
        if kw not in seen:
            seen.add(kw)
            combined.append(kw)

    keyword = get_available_keyword(combined)
    if keyword:
        source = "GSC" if keyword in gsc_boosted else ("Trends" if keyword in trending else "fallback")
        logger.info(f"מילת מפתח נבחרה: '{keyword}' (מקור: {source})")
        return keyword

    logger.warning("כל מילות המפתח נוצלו לאחרונה - מתחיל מחדש")
    return ELDERLY_AI_TOPICS[0]
