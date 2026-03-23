import base64
import io
import logging
import requests
from PIL import Image, ImageDraw
from config import WP_URL, WP_USERNAME, WP_APP_PASSWORD, WP_POST_STATUS, PEXELS_API_KEY, UNSPLASH_ACCESS_KEY

logger = logging.getLogger(__name__)


def _get_auth_header() -> dict:
    credentials = f"{WP_USERNAME}:{WP_APP_PASSWORD}"
    token = base64.b64encode(credentials.encode()).decode()
    return {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json",
    }


def _get_or_create_tags(tag_names: list) -> list:
    headers = _get_auth_header()
    tag_ids = []
    for name in tag_names:
        resp = requests.get(
            f"{WP_URL}/wp-json/wp/v2/tags",
            params={"search": name, "per_page": 5},
            headers=headers, timeout=15
        )
        existing = resp.json() if resp.ok else []
        match = next((t for t in existing if t["name"] == name), None)
        if match:
            tag_ids.append(match["id"])
        else:
            create = requests.post(
                f"{WP_URL}/wp-json/wp/v2/tags",
                json={"name": name}, headers=headers, timeout=15
            )
            if create.ok:
                tag_ids.append(create.json()["id"])
    return tag_ids


def _build_image_queries(slug: str) -> list[str]:
    """בונה שאילתות חיפוש ממוקדות מה-slug - מסיר מונחי AI גנריים ומוסיף הקשר גיל שלישי."""
    import re
    GENERIC = {"ai", "chatgpt", "gpt", "claude", "gemini", "bina", "for", "the", "to", "and", "with"}
    clean = re.sub(r'\b\d+\b', '', slug).replace("-", " ").strip()
    topic_words = [w for w in clean.split() if w and w not in GENERIC]
    topic = " ".join(topic_words)

    queries = []
    if topic:
        queries.append(f"elderly {topic}")
        queries.append(f"senior {topic}")
    queries += ["elderly technology", "senior smartphone"]
    return queries


def _fetch_pexels_photo(slug: str) -> bytes | None:
    """מוריד תמונה ספציפית לנושא מ-Pexels."""
    import random
    queries = _build_image_queries(slug)

    for query in queries:
        try:
            resp = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": PEXELS_API_KEY},
                params={"query": query, "per_page": 15, "orientation": "landscape"},
                timeout=15
            )
            if not resp.ok:
                continue
            photos = resp.json().get("photos", [])
            if not photos:
                continue
            photo = random.choice(photos)
            photo_url = photo["src"]["large2x"]
            img_resp = requests.get(photo_url, timeout=20)
            if img_resp.ok and len(img_resp.content) > 10000:
                logger.info(f"Pexels: query='{query}', ID={photo['id']}")
                return img_resp.content
        except Exception as e:
            logger.warning(f"Pexels query '{query}' נכשל: {e}")

    return None


def _fetch_unsplash_photo(slug: str) -> bytes | None:
    """מוריד תמונה מ-Unsplash כ-fallback."""
    if not UNSPLASH_ACCESS_KEY:
        return None
    import random
    queries = _build_image_queries(slug)

    for query in queries:
        try:
            resp = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": 15, "orientation": "landscape"},
                headers={"Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}"},
                timeout=15
            )
            if not resp.ok:
                continue
            results = resp.json().get("results", [])
            if not results:
                continue
            photo = random.choice(results)
            photo_url = photo["urls"]["regular"]
            img_resp = requests.get(photo_url, timeout=20)
            if img_resp.ok and len(img_resp.content) > 10000:
                logger.info(f"Unsplash: query='{query}', ID={photo['id']}")
                return img_resp.content
        except Exception as e:
            logger.warning(f"Unsplash query '{query}' נכשל: {e}")

    return None


def _build_featured_image(title: str, keyword: str, slug: str) -> bytes:
    """
    מוריד צילום מ-Pexels, fallback ל-Unsplash, fallback לרקע כחול.
    """
    W, H = 1200, 628

    photo_bytes = _fetch_pexels_photo(slug) or _fetch_unsplash_photo(slug)
    if photo_bytes:
        base_img = Image.open(io.BytesIO(photo_bytes)).convert("RGB")
        base_img = base_img.resize((W, H), Image.LANCZOS)
    else:
        base_img = Image.new("RGB", (W, H))
        draw_bg = ImageDraw.Draw(base_img)
        for y in range(H):
            t = y / H
            draw_bg.line([(0, y), (W, y)], fill=(int(15 + t*20), int(40 + t*35), int(100 + t*50)))

    buf = io.BytesIO()
    base_img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _upload_featured_image(title: str, keyword: str, slug: str) -> int | None:
    """בונה תמונה ומעלה ל-WordPress. מחזיר attachment ID."""
    try:
        img_bytes = _build_featured_image(title, keyword, slug)
        filename = f"{slug}.jpg"

        auth = base64.b64encode(f"{WP_USERNAME}:{WP_APP_PASSWORD}".encode()).decode()
        upload_headers = {
            "Authorization": f"Basic {auth}",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": "image/jpeg",
        }

        upload_resp = requests.post(
            f"{WP_URL}/wp-json/wp/v2/media",
            headers=upload_headers,
            data=img_bytes,
            timeout=30
        )

        if not upload_resp.ok:
            logger.warning(f"העלאת תמונה נכשלה: {upload_resp.status_code} - {upload_resp.text[:100]}")
            return None

        media_id = upload_resp.json()["id"]

        # עדכן alt text
        requests.post(
            f"{WP_URL}/wp-json/wp/v2/media/{media_id}",
            json={"alt_text": keyword, "caption": ""},
            headers=_get_auth_header(), timeout=15
        )

        logger.info(f"תמונה ממותגת הועלתה - ID: {media_id}")
        return media_id

    except Exception as e:
        logger.warning(f"שגיאה בהעלאת תמונה: {e}")
        return None


# --- שיפור 2: מיפוי קטגוריות לפי נושא ---
CATEGORY_MAP = {
    "בריאות ורפואה": ["בריאות", "תרופה", "רופא", "כאב", "מחלה", "כושר", "תזונה", "שינה", "נפש", "רפואה"],
    "משפחה וקשרים":  ["משפחה", "נכד", "ילד", "קשר", "תקשורת", "זום", "וידאו", "שיחה", "בדידות"],
    "פנאי ותחביבים": ["פנאי", "תחביב", "בישול", "מתכון", "נסיע", "טיול", "ספר", "מוזיקה", "גינה", "יצירה", "סרט", "צילום"],
    "כלים ויעילות":  ["כתיבה", "ארגון", "מכתב", "רכישה", "קניה", "תרגום", "זיכרון", "תמונ", "מסמך"],
}
DEFAULT_CATEGORY = "בינה מלאכותית לגיל השלישי"


def _classify_category(keyword: str) -> str:
    """מסווג keyword לקטגוריה לפי מילות מפתח."""
    kw_lower = keyword.lower()
    for category, patterns in CATEGORY_MAP.items():
        if any(p in kw_lower for p in patterns):
            return category
    return DEFAULT_CATEGORY


def _get_or_create_category(name: str) -> int | None:
    """מחזיר ID של קטגוריה, יוצר אם לא קיימת."""
    headers = _get_auth_header()
    resp = requests.get(
        f"{WP_URL}/wp-json/wp/v2/categories",
        params={"search": name, "per_page": 5},
        headers=headers, timeout=15
    )
    existing = resp.json() if resp.ok else []
    match = next((c for c in existing if c["name"] == name), None)
    if match:
        return match["id"]

    create = requests.post(
        f"{WP_URL}/wp-json/wp/v2/categories",
        json={"name": name}, headers=headers, timeout=15
    )
    if create.ok:
        cat_id = create.json()["id"]
        logger.info(f"קטגוריה חדשה נוצרה: '{name}' (ID: {cat_id})")
        return cat_id

    logger.warning(f"לא הצלחתי ליצור קטגוריה: {name}")
    return None


# --- שיפור 5: קישורים פנימיים דינמיים ---
def get_related_posts(keyword: str, limit: int = 4) -> list[dict]:
    """
    שולף פוסטים קיימים באתר שדומים ל-keyword.
    מחזיר רשימת dict עם title + link.
    """
    headers = _get_auth_header()
    related = []

    # חפש לפי מילות המפתח העיקריות
    search_terms = [w for w in keyword.split() if len(w) > 2][:3]

    for term in search_terms:
        resp = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"search": term, "per_page": 5, "status": "publish", "_fields": "id,title,link"},
            headers=headers, timeout=15
        )
        if not resp.ok:
            continue
        for post in resp.json():
            entry = {"title": post["title"]["rendered"], "link": post["link"]}
            if entry not in related:
                related.append(entry)
        if len(related) >= limit:
            break

    logger.info(f"נמצאו {len(related)} פוסטים קשורים לקישורים פנימיים")
    return related[:limit]


def _set_rankmath_focus_keyword(post_id: int, keyword: str, meta_desc: str):
    """מגדיר Focus Keyword ב-RankMath דרך post meta."""
    headers = _get_auth_header()
    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
        json={
            "meta": {
                "rank_math_focus_keyword": keyword,
                "rank_math_description": meta_desc,
            }
        },
        headers=headers, timeout=15
    )
    if resp.ok:
        logger.info(f"RankMath Focus Keyword הוגדר: '{keyword}'")
    else:
        logger.warning(f"RankMath meta נכשל: {resp.status_code} - {resp.text[:100]}")


def publish_post(article: dict) -> dict:
    """
    מעלה מאמר ל-WordPress עם תמונה, focus keyword, ו-SEO meta.
    """
    headers = _get_auth_header()
    keyword = article.get("focus_keyword", "")
    slug = article.get("slug", "")
    meta_desc = article.get("meta_description", "")

    # קטגוריה אוטומטית לפי נושא
    category_name = _classify_category(keyword)
    category_id = _get_or_create_category(category_name)
    logger.info(f"קטגוריה: '{category_name}'")

    # העלה תמונה ממותגת
    media_id = _upload_featured_image(article["title"], keyword, slug)

    tag_ids = _get_or_create_tags(article.get("tags", []))

    payload = {
        "title": article["title"],
        "content": article["content_html"],
        "status": WP_POST_STATUS,
        "slug": slug,
        "excerpt": meta_desc,
        "tags": tag_ids,
        "categories": [category_id] if category_id else [],
        "meta": {
            # RankMath SEO
            "rank_math_focus_keyword": keyword,
            "rank_math_description": meta_desc,
            "rank_math_title": article["title"],
            # Yoast SEO (fallback אם מותקן)
            "_yoast_wpseo_metadesc": meta_desc,
            "_yoast_wpseo_title": article["title"],
            "_yoast_wpseo_focuskw": keyword,
        }
    }

    if media_id:
        payload["featured_media"] = media_id

    logger.info(f"מעלה פוסט: '{article['title']}' (status: {WP_POST_STATUS})")

    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/posts",
        json=payload, headers=headers, timeout=30
    )

    if not resp.ok:
        raise RuntimeError(
            f"WordPress API נכשל: {resp.status_code} - {resp.text[:300]}"
        )

    result = resp.json()
    post_id = result["id"]

    # עדכן RankMath בנפרד (חלק מהגדרות לא מתקבלות בקריאה הראשונה)
    _set_rankmath_focus_keyword(post_id, keyword, meta_desc)

    logger.info(f"פוסט הועלה - ID: {post_id}, קישור: {result['link']}")

    return {
        "id": post_id,
        "link": result["link"],
        "status": result["status"],
        "admin_url": f"{WP_URL}/wp-admin/post.php?post={post_id}&action=edit"
    }
