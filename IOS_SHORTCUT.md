# iOS Shortcut: send a reel to the recipe server

Share a reel from Instagram → "Add Recipe" → the server downloads, parses and publishes it.

## 1. Server setup

In `.env` (or your Docker environment):

```bash
API_TOKEN=<long random string>      # python -c "import secrets; print(secrets.token_urlsafe(32))"
DEEPSEEK_API_KEY=...
WEBSITE_URL=https://recipes.example.com
```

The API is disabled unless `API_TOKEN` (or `WEBSITE_PASSWORD`) is set. Use HTTPS: the token
travels in a header. Behind a reverse proxy, also set `FORWARDED_ALLOW_IPS` to the proxy's IP
so rate limiting sees real client addresses.

## 2. Create the Shortcut

1. Shortcuts app → **+** → name it **Add Recipe**.
2. Shortcut details (ⓘ) → enable **Show in Share Sheet**, accept **URLs** and **Text**.
3. Add the action **Get Contents of URL**:
   - **URL:** `https://recipes.example.com/api/recipes`
   - **Method:** `POST`
   - **Headers:** `Authorization` = `Bearer <API_TOKEN>`
   - **Request Body:** `JSON`, add a **Text** field `url` whose value is the **Shortcut Input**
4. (Optional) Add **Get Dictionary Value** for `recipe_url`/`status`, then **Show Notification**
   with "Recipe queued".

In Instagram: reel → **Share** → **Add Recipe** (scroll the share sheet, or "More").

## 3. API reference

`POST /api/recipes` — body may be JSON `{"url": "..."}`, a form field `url`/`text`, or raw text.
Any shared text containing an Instagram link works. Returns `202`:

```json
{"job_id": "…", "status": "queued", "step": "Queued", "status_url": "/api/recipes/…"}
```

`GET /api/recipes/{job_id}` — poll until `status` is `done` (has `title`, `recipe_url`) or
`failed` (has `error`). Both require `Authorization: Bearer <API_TOKEN>` (or a logged-in session).

```bash
curl -X POST https://recipes.example.com/api/recipes \
  -H "Authorization: Bearer $API_TOKEN" -H "Content-Type: application/json" \
  -d '{"url": "https://www.instagram.com/reel/ABC123/"}'
```

Limits: 10 submissions/minute per IP; recipes are processed one at a time (max 10 queued);
the same link submitted twice while processing returns the existing job.
