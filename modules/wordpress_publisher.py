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
    """מחזיר רשימת ID של תגיות, יוצר חדשות לפי צורך."""
    headers = _get_auth_header()
    tag_ids = []

    for name in tag_names:
        # חפש קיים
        resp = requests.get(
            f"{WP_URL}/wp-json/wp/v2/tags",
            params={"search": name, "per_page": 5},
            headers=headers,
            timeout=15
        )
        existing = resp.json() if resp.ok else []
        match = next((t for t in existing if t["name"] == name), None)

        if match:
            tag_ids.append(match["id"])
        else:
            # צור חדש
            create = requests.post(
                f"{WP_URL}/wp-json/wp/v2/tags",
                json={"name": name},
                headers=headers,
                timeout=15
            )
            if create.ok:
                tag_ids.append(create.json()["id"])
            else:
                logger.warning(f"לא הצלחתי ליצור תגית: {name}")

    return tag_ids


def publish_post(article: dict) -> dict:
    """
    מעלה מאמר ל-WordPress.
    article: dict עם title, content_html, meta_description, slug, tags
    מחזיר dict עם id, link, status
    """
    headers = _get_auth_header()

    tag_ids = _get_or_create_tags(article.get("tags", []))

    payload = {
        "title": article["title"],
        "content": article["content_html"],
        "status": WP_POST_STATUS,
        "slug": article.get("slug", ""),
        "excerpt": article.get("meta_description", ""),
        "tags": tag_ids,
        "meta": {
            # Yoast SEO
            "_yoast_wpseo_metadesc": article.get("meta_description", ""),
            "_yoast_wpseo_title": article["title"],
        }
    }

    logger.info(f"מעלה פוסט: '{article['title']}' (status: {WP_POST_STATUS})")

    resp = requests.post(
        f"{WP_URL}/wp-json/wp/v2/posts",
        json=payload,
        headers=headers,
        timeout=30
    )

    if not resp.ok:
        raise RuntimeError(
            f"WordPress API נכשל: {resp.status_code} - {resp.text[:300]}"
        )

    result = resp.json()
    logger.info(f"פוסט הועלה בהצלחה - ID: {result['id']}, קישור: {result['link']}")

    return {
        "id": result["id"],
        "link": result["link"],
        "status": result["status"],
        "admin_url": f"{WP_URL}/wp-admin/post.php?post={result['id']}&action=edit"
    }
