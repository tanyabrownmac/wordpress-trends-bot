import base64
import logging
import requests
from config import WP_URL, WP_USERNAME, WP_APP_PASSWORD, WP_POST_STATUS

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


def _create_branded_image(title: str, keyword: str) -> bytes:
    """יוצר תמונה ממותגת עם כותרת המאמר ועיצוב GoAI."""
    from PIL import Image, ImageDraw, ImageFont
    import io
    import textwrap

    W, H = 1200, 628
    img = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(img)

    # רקע גרדיאנט כחול-כהה
    for y in range(H):
        ratio = y / H
        r = int(10 + ratio * 20)
        g = int(30 + ratio * 40)
        b = int(80 + ratio * 60)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # פס כחול בהיר בתחתית
    draw.rectangle([(0, H - 80), (W, H)], fill=(0, 100, 200))

    # טקסט GoAI
    try:
        font_large = ImageFont.truetype("arial.ttf", 56)
        font_small = ImageFont.truetype("arial.ttf", 32)
        font_brand = ImageFont.truetype("arialbold.ttf", 40)
    except Exception:
        font_large = ImageFont.load_default()
        font_small = font_large
        font_brand = font_large

    # כותרת - עטיפת טקסט
    wrapped = textwrap.wrap(title, width=35)
    y_start = 120
    for line in wrapped[:3]:
        bbox = draw.textbbox((0, 0), line, font=font_large)
        w = bbox[2] - bbox[0]
        draw.text(((W - w) / 2, y_start), line, font=font_large, fill=(255, 255, 255))
        y_start += 70

    # מילת מפתח
    kw_text = f"#{keyword}"
    bbox = draw.textbbox((0, 0), kw_text, font=font_small)
    w = bbox[2] - bbox[0]
    draw.text(((W - w) / 2, y_start + 20), kw_text, font=font_small, fill=(150, 210, 255))

    # לוגו GoAI בפס התחתון
    brand = "GoAI.co.il - בינה מלאכותית לגיל השלישי"
    bbox = draw.textbbox((0, 0), brand, font=font_brand)
    w = bbox[2] - bbox[0]
    draw.text(((W - w) / 2, H - 60), brand, font=font_brand, fill=(255, 255, 255))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _upload_featured_image(title: str, keyword: str, slug: str) -> int | None:
    """יוצר תמונה ממותגת ומעלה ל-WordPress. מחזיר attachment ID."""
    try:
        img_bytes = _create_branded_image(title, keyword)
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
            json={"alt_text": keyword, "caption": keyword},
            headers=_get_auth_header(), timeout=15
        )

        logger.info(f"תמונה ממותגת הועלתה - ID: {media_id}")
        return media_id

    except Exception as e:
        logger.warning(f"שגיאה בהעלאת תמונה: {e}")
        return None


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
