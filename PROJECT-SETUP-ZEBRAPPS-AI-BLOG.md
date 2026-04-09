# Zebrapps AI Blog Automation - Project Setup + Recovery Notes

Last verified: 2026-04-09

This document is a full, step-by-step “single source of truth” to restore the project to a working state if we get stuck, switch machines, or run out of tokens.

## Goal
We want reliable programmatic access to the **Shopify Admin API** for the store:
- Store: `zebrapps-ai.myshopify.com`

Specifically:
- List blogs
- Use the `ai-news` blog
- Create **Draft** articles (and later publish/update)

## Current working state (verified)
### Active project folder
- `~/Projects/zebrapps-trends-dashboard/zebrapps-ai-content-bot`

### Active public tunnel
- ngrok public URL (App URL):
  - `https://maryetta-corvine-zenobia.ngrok-free.dev`

### Shopify app in Dev Dashboard
- App (name in dashboard): **ZebrappsContentBot**
- Client ID / API key (must match everywhere):
  - `a14b0f699810a1d4d106326384d8e6d7`

### Blog target
- Blog handle: `ai-news`
- Blog ID: `97241923761`

### Session storage
- Prisma SQLite DB:
  - `prisma/dev.sqlite`
- Working session id:
  - `offline_zebrapps-ai.myshopify.com`

## Non-obvious Shopify constraints we hit (so we do not repeat them)
1) **Shopify Admin embedded apps cannot use localhost**
   - If App URL is `http://localhost:...`, Shopify Admin loads the app inside an iframe on `admin.shopify.com`, and browsers block localhost.
   - Symptom: “This content is blocked”.
   - Fix: Use a public URL (ngrok) and set App URL + Redirect URLs to that host.

2) **`shopify app dev` (dev preview) does not work on this paid store**
   - Symptom: `Shop is not configured for app development`.
   - Fix: Do not rely on dev preview. Run the app server ourselves and expose it via ngrok.

3) Shopify now requires **Distribution** selection before install
   - If not set: “This app can’t be installed yet… select a distribution method first”.
   - Fix: Dev Dashboard -> Distribution -> Custom distribution.

4) Dev Dashboard URLs/scopes are versioned
   - Changing App URL/redirect/scopes might require creating a **new Version** and **Release**.

## Files that must be consistent
### 1) `shopify.app.toml`
Location:
- `~/Projects/zebrapps-trends-dashboard/zebrapps-ai-content-bot/shopify.app.toml`

Must contain:
- `client_id = "a14b0f699810a1d4d106326384d8e6d7"`
- `application_url = "https://maryetta-corvine-zenobia.ngrok-free.dev"`
- `redirect_urls` includes:
  - `https://maryetta-corvine-zenobia.ngrok-free.dev/auth/callback`
- scopes include:
  - `read_content,write_content,read_files,write_files`

### 2) Runtime environment variables
Important: this project did NOT reliably auto-load `.env` in all contexts. When in doubt, pass env explicitly in the command.

Required env vars:
- `SHOPIFY_API_KEY` = `a14b0f699810a1d4d106326384d8e6d7`
- `SHOPIFY_API_SECRET` = (secret from Dev Dashboard for ZebrappsContentBot)
- `SCOPES` = `read_content,write_content,read_files,write_files`
- `SHOPIFY_APP_URL` = `https://maryetta-corvine-zenobia.ngrok-free.dev`
- `HOST` = `localhost` (safe default)
- `PORT` = `8787`

Do NOT commit secrets.

## Dependencies added during setup
From project root:
- `npm i sqlite sqlite3`
- `npm i -D tsx`

(Prisma already present as part of the template.)

## Start/Runbook (from scratch)
### Step 0 - Go to the correct folder
```bash
cd ~/Projects/zebrapps-trends-dashboard/zebrapps-ai-content-bot
```

### Step 1 - Install dependencies
```bash
npm install
```

If scripts fail due to missing packages:
```bash
npm i sqlite sqlite3
npm i -D tsx
```

### Step 2 - Ensure DB schema exists (Session table)
If you ever see:
- `The table main.Session does not exist in the current database`

Run:
```bash
npm run setup
```

### Step 3 - Start the server (port 8787)
Use explicit env to avoid “empty appUrl” issues:

```bash
SHOPIFY_APP_URL="https://maryetta-corvine-zenobia.ngrok-free.dev" \
SHOPIFY_API_KEY="a14b0f699810a1d4d106326384d8e6d7" \
SHOPIFY_API_SECRET="<PASTE_SECRET_FROM_DASHBOARD>" \
SCOPES="read_content,write_content,read_files,write_files" \
HOST="localhost" \
PORT=8787 \
npm run start
```

Keep this terminal running.

### Step 4 - Start ngrok
In a second terminal:
```bash
ngrok http 8787
```

Confirm forwarding shows:
- `https://maryetta-corvine-zenobia.ngrok-free.dev -> http://localhost:8787`

If ngrok URL changes, you must update:
- Dev Dashboard App URL
- Dev Dashboard Redirect URL
- `SHOPIFY_APP_URL`
- `shopify.app.toml`

### Step 5 - Dev Dashboard configuration checklist (Shopify)
In **dev.shopify.com** -> app **ZebrappsContentBot**:

1) Version
- App URL: `https://maryetta-corvine-zenobia.ngrok-free.dev`
- Redirect URL: `https://maryetta-corvine-zenobia.ngrok-free.dev/auth/callback`
- Scopes: `read_content,write_content,read_files,write_files`
- Release the version.

2) Distribution
- Distribution: **Custom distribution**
- Generate install link for: `zebrapps-ai.myshopify.com`

3) Install
- Open the generated link
- Install/Approve

### Step 6 - Verify a session exists
List sessions:
```bash
sqlite3 prisma/dev.sqlite "select id, shop, isOnline from Session;"
```

Expected at least:
- `offline_zebrapps-ai.myshopify.com|zebrapps-ai.myshopify.com|0`

If no session exists, open the app in Shopify admin once and/or hit the app auth flow.

## Operational scripts
All scripts assume you run from project root.

### A) List blogs (REST via stored session token)
File: `scripts/list-blogs-rest.ts`

Create it (if missing):
```bash
mkdir -p scripts
cat > scripts/list-blogs-rest.ts <<'EOF'
import sqlite3 from "sqlite3";
import { open } from "sqlite";

async function main() {
  const sessionId = process.env.SESSION_ID;
  if (!sessionId) throw new Error("Missing SESSION_ID");
  const shop = process.env.SHOP || "zebrapps-ai.myshopify.com";
  const apiVersion = process.env.API_VERSION || "2025-01";

  const db = await open({
    filename: "prisma/dev.sqlite",
    driver: sqlite3.Database,
  });

  const row = await db.get<{ accessToken: string }>(
    "SELECT accessToken FROM Session WHERE id = ?",
    sessionId
  );
  if (!row?.accessToken) throw new Error("No accessToken found for session " + sessionId);

  const url = `https://${shop}/admin/api/${apiVersion}/blogs.json?limit=250`;
  const res = await fetch(url, {
    headers: {
      "X-Shopify-Access-Token": row.accessToken,
      "Accept": "application/json",
    },
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status} ${res.statusText}: ${text}`);
  }

  const data = await res.json();
  const blogs = (data.blogs || []).map((b: any) => ({
    id: b.id,
    handle: b.handle,
    title: b.title,
  }));

  console.log(JSON.stringify(blogs, null, 2));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
EOF
```

Run:
```bash
SESSION_ID="offline_zebrapps-ai.myshopify.com" npx tsx scripts/list-blogs-rest.ts
```

Expected:
- `ai-news` exists and has id `97241923761`

### B) Create a Draft article (REST)
File: `scripts/create-article-draft.ts`

Create it (if missing):
```bash
cat > scripts/create-article-draft.ts <<'EOF'
import sqlite3 from "sqlite3";
import { open } from "sqlite";

async function main() {
  const sessionId = process.env.SESSION_ID;
  if (!sessionId) throw new Error("Missing SESSION_ID");
  const shop = process.env.SHOP || "zebrapps-ai.myshopify.com";
  const apiVersion = process.env.API_VERSION || "2025-01";
  const blogId = process.env.BLOG_ID || "97241923761";

  const title = process.env.TITLE || "Test article from API";
  const bodyHtml = process.env.BODY_HTML || "<p>Hello from API</p>";
  const handle = process.env.HANDLE || "test-article-from-api";

  const db = await open({ filename: "prisma/dev.sqlite", driver: sqlite3.Database });
  const row = await db.get<{ accessToken: string }>(
    "SELECT accessToken FROM Session WHERE id = ?",
    sessionId
  );
  if (!row?.accessToken) throw new Error("No accessToken found for session " + sessionId);

  const url = `https://${shop}/admin/api/${apiVersion}/blogs/${blogId}/articles.json`;

  const payload = {
    article: {
      title,
      handle,
      body_html: bodyHtml,
      published: false,
    },
  };

  const res = await fetch(url, {
    method: "POST",
    headers: {
      "X-Shopify-Access-Token": row.accessToken,
      "Content-Type": "application/json",
      "Accept": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const text = await res.text();
  if (!res.ok) throw new Error(`HTTP ${res.status} ${res.statusText}: ${text}`);

  const data = JSON.parse(text);
  console.log("Created article:", {
    id: data.article?.id,
    title: data.article?.title,
    handle: data.article?.handle,
    adminUrl: `https://admin.shopify.com/store/zebrapps-ai/content/articles/${data.article?.id}`,
  });
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
EOF
```

Run example:
```bash
SESSION_ID="offline_zebrapps-ai.myshopify.com" \
BLOG_ID="97241923761" \
TITLE="Draft test" \
HANDLE="draft-test" \
BODY_HTML="<p>Draft created via Admin API.</p>" \
npx tsx scripts/create-article-draft.ts
```

## Troubleshooting quick table
### Symptom: “This content is blocked” in Shopify Admin
Cause: App URL is localhost.
Fix: Use ngrok App URL + redirect.

### Symptom: `Shop is not configured for app development`
Cause: paid store cannot use CLI dev preview.
Fix: Do not rely on `shopify app dev` preview.

### Symptom: “Detected an empty appUrl configuration”
Cause: `SHOPIFY_APP_URL` missing.
Fix: pass env explicitly when starting server or scripts.

### Symptom: ngrok error ERR_NGROK_3200 (offline)
Cause: ngrok not running.
Fix: `ngrok http 8787` and keep terminal open.

### Symptom: ngrok 502
Cause: local server returns 500.
Fix: check server terminal stack trace.

### Symptom: install link invalid
Cause: version/urls changed after generating link.
Fix: generate a new custom distribution link.

## Cleanup plan (do later)
We currently have a “project inside a project”. Do not restructure while actively debugging. Once stable:
- Move `zebrapps-ai-content-bot/` to its own repo/folder.
- Keep `prisma/dev.sqlite` with sessions.
- Re-run smoke test: start server, start ngrok, list blogs, create draft.
