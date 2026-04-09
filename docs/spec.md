# Spec - Shopify AI Trends Blog Bot (MVP)

Date: 2026-04-09

## 0) Product goal
Local-first system that picks an AI trend/topic, writes a Hebrew blog post in a consistent style, adds a dynamic CTA + internal links, generates a featured image (Unsplash/Pexels), and creates a **Draft** article in Shopify blog **ai-news**. Yuval reviews in dashboard and publishes manually.

## 1) Non-goals (MVP)
- No auto-publish.
- No Docker.
- No Vercel hosting.
- No external credits/attribution block at end of post.

## 2) High-level architecture
### Components
1) **Worker** (Python)
   - Runs the daily pipeline: select topic -> research -> write -> pick image -> upload -> create Shopify draft -> log.
2) **Dashboard** (Web UI)
   - Next.js + shadcn/ui.
   - Features in MVP: Drafts list, Draft details (preview), Settings, and **Run now** button.
3) **Local DB** (SQLite)
   - Holds settings, topics, run logs, draft records, cooldown/dup prevention.

### Data flow
- Scheduler (later) or "Run now" triggers Worker.
- Worker writes Run + Draft records to DB.
- Worker calls Shopify Admin API to create draft.
- Dashboard reads DB, shows drafts, allows editing fields and manual publish trigger (later stage).

## 3) Shopify integration
### Target store and blog
- Store: `zebrapps-ai.myshopify.com`
- Blog: `ai-news`
- Blog ID (verified): `97241923761`

### Auth approach
Use OAuth Shopify App sessions (already proven working). We store the access token in Prisma Session table (SQLite). In MVP, worker will reuse the existing access token from the Session table.

Required Admin API scopes:
- `read_content,write_content`
- `read_files,write_files` (for featured image upload)

### Shopify APIs used
- List blogs (REST): `/admin/api/<ver>/blogs.json`
- Create article draft (REST): `/admin/api/<ver>/blogs/{blogId}/articles.json`
- Upload image to Files:
  - MVP approach: use Admin REST endpoint for file creation if available, otherwise use staged upload flow (GraphQL) (implementation detail below).

## 4) Featured image (Unsplash/Pexels)
### Requirements
- Each post must have a unique image.
- No credit/link appended to the post.

### Provider strategy (V1)
- Default `images.provider = "auto"`
  - Try Pexels first.
  - If no good result, fallback to Unsplash.
- Allow override in Settings to force `pexels` or `unsplash`.

### MVP image flow
1) Worker builds a keyword from topic (Hebrew or English, we can translate keywords to English for better results).
2) Query provider based on `images.provider`.
3) Store provider, query, image URL, and source id.
4) Download image locally to a run temp folder.
5) Upload to Shopify Files.
6) Attach to article.

### API keys
- We will support both:
  - `PEXELS_API_KEY`
  - `UNSPLASH_ACCESS_KEY`
- Keys are editable in Settings UI but stored locally only.

## 5) Topic selection + cooldown
### Inputs
- Google Trends (primary)
- RSS sources (optional toggle later)
- User-defined topics list (fallback)

### Cooldown policy
- Each topic has a cooldown window (days).
- Worker must not select a topic that is inside cooldown.

### Duplicate prevention
- Store a fingerprint per draft (topic slug + date + provider ids).
- Do not create a new draft if same fingerprint exists in last N days.

## 6) Content generation
### Language and tone
- Hebrew
- Clear, simple, accessible, well-structured

### Post structure (MVP)
1) Title
2) קצר: מה קרה ולמה זה חשוב
3) 3-5 סעיפים עם נקודות מעשיות
4) "עוד לקריאה" (internal links block)
5) CTA block (dynamic: 0-100 vs 100-1000)

### CTA routing rules (MVP)
- If topic tags include: beginners/productivity/business usage -> CTA = "מאפס למאה"
- If topic tags include: automation/agents/n8n/dev/api -> CTA = "ממאה לאלף"
- Manual override allowed in dashboard later.

## 7) Internal linking (MVP-lite)
### Approach
- Fetch last N (e.g., 50-200) articles from `ai-news`.
- Compute simple similarity score based on token overlap (Hebrew normalization).
- Pick 3-8 best matches.
- Insert as:
  - A separate "עוד לקריאה" section with bullet links.

Later improvements: contextual insertion inside body.

## 8) Dashboard (MVP)
### Auth
- Milestone 2: Google login (allowlist `yuval@zebrapps.com`).
- Milestone 1: local-only access (no auth) acceptable if on local machine.

### Pages
1) Overview
   - Last run status, button **Run now**
2) Drafts
   - List (status, topic, createdAt)
   - Detail/preview (HTML preview)
3) Settings
   - Shopify blog handle, blog id
   - Model settings (later)
   - Image provider keys
   - CTA templates

## 9) Worker CLI (MVP)
Commands:
- `python -m worker run-now`
  - Runs one pipeline and creates one draft.

Later:
- `--topic "..."` force topic
- `--dry-run`

## 10) Database schema (SQLite)
We can implement via Prisma or raw SQL. MVP can use raw SQL with a single `data/app.sqlite`.

### Tables
#### `settings`
- `key` TEXT PK
- `value_json` TEXT
- `updated_at` DATETIME

Keys (suggested):
- `shopify.shopDomain` (string)
- `shopify.blogHandle` (string)
- `shopify.blogId` (string)
- `shopify.apiVersion` (string)
- `content.language` ("he")
- `content.wordCount` (int)
- `cta.templates` (json)
- `cta.routingRules` (json)
- `internalLinks.count` (int, default 5)
- `internalLinks.mode` ("off"|"block")
- `images.provider` ("auto"|"pexels"|"unsplash")
- `images.pexelsApiKey` (string - local)
- `images.unsplashAccessKey` (string - local)

#### `topics`
- `id` INTEGER PK
- `title` TEXT
- `slug` TEXT UNIQUE
- `tags_json` TEXT
- `cooldown_days` INTEGER
- `last_used_at` DATETIME NULL
- `is_enabled` BOOLEAN

#### `runs`
- `id` INTEGER PK
- `started_at` DATETIME
- `finished_at` DATETIME
- `status` TEXT ("success"|"error")
- `mode` TEXT ("manual"|"scheduled")
- `topic_slug` TEXT
- `notes` TEXT

#### `drafts`
- `id` INTEGER PK
- `created_at` DATETIME
- `topic_slug` TEXT
- `title` TEXT
- `handle` TEXT
- `body_html` TEXT
- `cta_variant` TEXT
- `image_provider` TEXT
- `image_source_url` TEXT
- `shopify_article_id` TEXT
- `shopify_admin_url` TEXT
- `status` TEXT ("draft"|"published"|"archived")

#### `logs`
- `id` INTEGER PK
- `run_id` INTEGER
- `ts` DATETIME
- `level` TEXT
- `message` TEXT
- `data_json` TEXT

## 11) Shopify Files upload (implementation note)
MVP preferred:
- Use Shopify supported upload flow (GraphQL stagedUploadsCreate + fileCreate), because it is most reliable for creating a Shopify-hosted file.

Fallback:
- Try REST article image direct upload if Shopify accepts it.

## 12) Milestones
### Milestone 1 - MVP working locally
- Settings minimal
- Run now pipeline creates Draft in `ai-news`
- Dashboard: Drafts + Settings + Run now

### Milestone 2 - Professional
- Internal linking smarter
- Runs/logs UI
- Topics UI + cooldown
- Google login allowlist

### Milestone 3 - Polish
- Rich preview/editing
- Advanced CTA templates + A/B
- Scheduling + notifications

## 13) Open questions (confirm before coding Milestone 1)
1) Image provider preference: start with Pexels or Unsplash?
2) Where to store image API key: `.env` only vs editable in Settings UI (but still stored locally).
3) For internal links: how many links per post target? (default 5)
