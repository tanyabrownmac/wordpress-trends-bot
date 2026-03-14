import base64
import io
import logging
import textwrap
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from config import WP_URL, WP_USERNAME, WP_APP_PASSWORD, WP_POST_STATUS, PEXELS_API_KEY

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


def _fetch_pexels_photo(slug: str) -> bytes | None:
    """מוריד תמונה רלוונטית מ-Pexels לפי מילות המפתח באנגלית."""
    # הסר מספרים ומילות עזר מה-slug לחיפוש נקי יותר
    import re
    search_terms = re.sub(r'\b\d+\b', '', slug).strip("-")
    queries = [search_terms, "elderly technology", "senior smartphone"]

    for query in queries:
        try:
            resp = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": PEXELS_API_KEY},
                params={"query": query, "per_page": 5, "orientation": "landscape"},
                timeout=15
            )
            if not resp.ok:
                continue
            photos = resp.json().get("photos", [])
            if not photos:
                continue
            # בחר תמונה בגודל large2x
            photo_url = photos[0]["src"]["large2x"]
            img_resp = requests.get(photo_url, timeout=20)
            if img_resp.ok and len(img_resp.content) > 10000:
                logger.info(f"תמונת Pexels הורדה: {photo_url}")
                return img_resp.content
        except Exception as e:
            logger.warning(f"Pexels query '{query}' נכשל: {e}")

    return None


def _build_featured_image(title: str, keyword: str, slug: str) -> bytes:
    """
    מוריד צילום מ-Pexels ומוסיף overlay מקצועי עם כותרת ומיתוג GoAI.
    Fallback לרקע כחול אם Pexels נכשל.
    """
    W, H = 1200, 628

    # --- נסה להוריד תמונה מ-Pexels ---
    photo_bytes = _fetch_pexels_photo(slug)
    if photo_bytes:
        base_img = Image.open(io.BytesIO(photo_bytes)).convert("RGB")
        base_img = base_img.resize((W, H), Image.LANCZOS)
    else:
        # fallback: גרדיאנט כחול
        base_img = Image.new("RGB", (W, H))
        draw_bg = ImageDraw.Draw(base_img)
        for y in range(H):
            t = y / H
            draw_bg.line([(0, y), (W, y)], fill=(int(15 + t*20), int(40 + t*35), int(100 + t*50)))

    # --- overlay כהה בתחתית (גרדיאנט שקיפות) ---
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    overlay_start = H // 3
    for y in range(overlay_start, H):
        alpha = int(210 * (y - overlay_start) / (H - overlay_start))
        draw_ov.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    base_img = Image.alpha_composite(base_img.convert("RGBA"), overlay).convert("RGB")

    # --- פס מיתוג כחול GoAI בתחתית ---
    draw = ImageDraw.Draw(base_img)
    draw.rectangle([(0, H - 52), (W, H)], fill=(0, 91, 187))

    # --- פונטים ---
    try:
        font_title = ImageFont.truetype("arialbd.ttf", 52)
        font_tag   = ImageFont.truetype("arial.ttf", 30)
        font_brand = ImageFont.truetype("arialbd.ttf", 28)
    except Exception:
        try:
            font_title = ImageFont.truetype("arial.ttf", 52)
            font_tag   = ImageFont.truetype("arial.ttf", 30)
            font_brand = ImageFont.truetype("arial.ttf", 28)
        except Exception:
            font_title = font_tag = font_brand = ImageFont.load_default()

    # --- כותרת (עד 3 שורות, מיושרת ימין לעברית) ---
    wrapped = textwrap.wrap(title, width=32)[:3]
    y_text = H - 52 - 30 - len(wrapped) * 62
    for line in wrapped:
        bbox = draw.textbbox((0, 0), line, font=font_title)
        tw = bbox[2] - bbox[0]
        x = (W - tw) / 2
        # צל עדין
        draw.text((x + 2, y_text + 2), line, font=font_title, fill=(0, 0, 0, 160))
        draw.text((x, y_text), line, font=font_title, fill=(255, 255, 255))
        y_text += 62

    # --- תגית keyword ---
    tag_text = f"# {keyword}"
    bbox = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, y_text + 8), tag_text, font=font_tag, fill=(130, 200, 255))

    # --- מיתוג GoAI בפס התחתון ---
    brand = "GoAI.co.il  |  בינה מלאכותית לגיל השלישי"
    bbox = draw.textbbox((0, 0), brand, font=font_brand)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, H - 40), brand, font=font_brand, fill=(255, 255, 255))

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
