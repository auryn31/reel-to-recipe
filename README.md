# Reel to Recipe

Turn Instagram recipe reels into a browsable, 100% vegan recipe website.

Send a reel link (iOS Shortcut, Telegram bot or REST API). The pipeline downloads the video, transcribes it, extracts a structured recipe with an LLM, veganizes it, and publishes a page on a brutalist [Hugo](https://gohugo.io/) site served by FastAPI.

| Landing page | Recipe page |
|---|---|
| ![Landing page with the recipe grid](img/landingpage.jpg) | ![Generated recipe page](img/recipe.jpg) |

## How it works

```
Instagram URL
  → instagram_downloader.py   yt-dlp: video + metadata (kept in tmp/)
  → audio_extractor.py        ffmpeg + DeepSeek ASR: transcript
  → recipe_parser.py          DeepSeek chat: structured recipe
  → recipe_parser.py          enhancement: substitutions, storage, pairings
  → hugo_generator.py         frontend/content/recipes/*.md + frontend/static/images/*
  → site_builder.py           hugo --gc --minify → frontend/public/
```

Every recipe is output in English, with metric units and Celsius, and made vegan (replaced ingredients are noted, e.g. "tofu (originally chicken)"). The prompts live in `prompts/` and can be edited without code changes.

## Requirements

- Python 3.11+ (3.7+ works, 3.11 recommended)
- [ffmpeg](https://ffmpeg.org/)
- [Hugo extended](https://gohugo.io/installation/) (v0.151.0 in Docker, any recent version locally)
- A [DeepSeek API key](https://platform.deepseek.com/api_keys) (chat and ASR)

## Setup

```bash
brew install ffmpeg hugo            # or your platform's equivalent

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env                # then edit .env

cd frontend && hugo --gc --minify && cd ..
mkdir -p tmp
```

## Configuration

Set these in `.env` (see `.env.example` for the full list):

| Variable | Required | Purpose |
|---|---|---|
| `DEEPSEEK_API_KEY` | yes | Parsing/enhancement (chat) and transcription (ASR) |
| `DEEPSEEK_MODEL` | no | Chat model override (default `deepseek-flash`) |
| `API_TOKEN` | for the API | Bearer token for `POST /api/recipes` and `/api/rebuild`. These endpoints are disabled if neither this nor `WEBSITE_PASSWORD` is set |
| `TELEGRAM_BOT_TOKEN` | for the bot | From [@BotFather](https://t.me/botfather) |
| `TELEGRAM_WHITELIST` | for the bot | Comma-separated Telegram user IDs. Empty means deny everyone (unless `TELEGRAM_ALLOW_ALL=true`) |
| `WEBSITE_URL` | no | Base URL for recipe links (default `http://localhost:8000`) |
| `WEBSITE_PASSWORD` | no | Password-protects the site with a JWT login (30-day sliding session) |
| `SECRET_KEY` | in production with `WEBSITE_PASSWORD` | Signs session cookies. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `ENVIRONMENT` | no | `production` enforces HTTPS-only cookies |
| `HUGO_SITE_PATH` | no | Hugo site location (default `./frontend`) |

Every request spends API credits, so keep the bot whitelist and API token set.

## Usage

### Run the server

```bash
python server.py
```

The server listens on http://localhost:8000. It serves the Hugo site, exposes the API, runs the Telegram bot (if configured) and rebuilds Hugo after each new recipe. Logs go to `logs/server.log` (10 MB rotation, 5 backups).

### Add recipes

**iOS Shortcut:** share a reel from Instagram. See [IOS_SHORTCUT.md](IOS_SHORTCUT.md).

**REST API:** requests are queued and processed one at a time.

```bash
curl -X POST http://localhost:8000/api/recipes \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.instagram.com/reel/ABC123/"}'
# → 202 {"id": "...", "status_url": "/api/recipes/<id>", ...}

curl -H "Authorization: Bearer $API_TOKEN" http://localhost:8000/api/recipes/<id>
```

The body can also be a form field (`url`/`text`) or raw text containing the link.

| Endpoint | Auth | Description |
|---|---|---|
| `POST /api/recipes` | yes | Queue a reel (rate limited to 10/min) |
| `GET /api/recipes/{job_id}` | yes | Poll job status |
| `POST /api/rebuild` | yes | Rebuild the Hugo site |
| `GET /api/health` | no | Health check |
| `GET /login`, `POST /login`, `GET /logout` | n/a | Site login (when `WEBSITE_PASSWORD` is set) |

**Telegram bot:** send an Instagram URL to your bot. It reports progress and replies with the recipe link. Commands: `/start`, `/help`, `/myid` (shows your user ID and whitelist status). Setup details are in [TELEGRAM_SETUP.md](TELEGRAM_SETUP.md).

**Command line:**

```bash
python recipe_workflow.py https://www.instagram.com/reel/ABC123/
# --no-enhance      skip the enhancement step
# --keep-audio      keep the extracted audio for debugging
# --no-keep-video   delete the video afterwards (videos are kept by default)
```

### Run individual steps

```bash
python instagram_downloader.py https://www.instagram.com/reel/ABC123/   # → ./tmp
python audio_extractor.py video.mp4                                      # transcribe
python recipe_parser.py "First, mix 2 eggs with flour..."                # JSON to stdout
```

### Python API

```python
from recipe_workflow import RecipeWorkflow

workflow = RecipeWorkflow()
result = workflow.process_recipe(
    instagram_url="https://www.instagram.com/reel/ABC123/",
    enhance=True,
    output_dir="./tmp",
)
```

Supported links: reels (`/reel/`), posts (`/p/`) and share links (`/share/`). Only public content works.

## Docker

```bash
docker-compose up -d                       # build and run
docker-compose logs -f recipe-server       # logs
docker-compose down && docker-compose up -d --build   # after code changes
```

Recipes, images, the built site, videos and logs persist in named volumes. See [DEPLOYMENT.md](DEPLOYMENT.md) for production details.

## Project structure

```
server.py               FastAPI server, API, Hugo hosting, Telegram bot startup
recipe_service.py       Single-worker job queue shared by the API and the bot
recipe_workflow.py      End-to-end pipeline orchestration
instagram_downloader.py yt-dlp download
audio_extractor.py      ffmpeg + DeepSeek ASR (16 kHz WAV, 100 s chunks)
recipe_parser.py        DeepSeek parsing and enhancement
hugo_generator.py       Markdown + frontmatter + image download
site_builder.py         Shared Hugo build helper
telegram_bot.py         Telegram bot
config.py               LLM / transcription provider settings
prompts/                Editable LLM prompts
frontend/               Hugo site (custom layouts, content, static images)
tmp/                    Downloaded videos and metadata
test_api.py             API test script (server must be running)
```

## Customizing

- **Prompts:** edit `prompts/recipe_parsing.txt` and `prompts/recipe_enhancement.txt`. Keep the English, metric and vegan requirements. Changes apply to the next recipe.
- **Recipe structure:** edit `frontend/archetypes/default.md`.
- **Design:** styles are embedded in `frontend/layouts/`. Keep the brutalist look: black and white, 3px borders, heavy uppercase type.

After changing layouts, rebuild with `cd frontend && hugo --gc --minify`.

## Troubleshooting

- **Instagram download fails:** Instagram sometimes blocks yt-dlp. Run `pip install --upgrade yt-dlp`. Private or deleted posts can't be downloaded.
- **`ffmpeg not found`:** install ffmpeg (`brew install ffmpeg`, `apt-get install ffmpeg`).
- **Transcription fails:** check `DEEPSEEK_API_KEY`, its credit balance, and that the video has audio. ASR allows 50 concurrent requests, and 429/503/504 are retried.
- **Bot doesn't respond:** send `/myid` and make sure your ID is in `TELEGRAM_WHITELIST`.
- **Site not updating:** run `cd frontend && hugo --gc --minify`.
- **Missing images:** check that the file exists in `frontend/static/images/` and the frontmatter has `image: /images/<file>`.

## Cost

Roughly one cent per recipe: ASR about $0.12 per hour of audio (about $0.002 per reel) plus well under $0.01 for chat. Usage: https://platform.deepseek.com/usage

## Notes

- Downloaded content may be subject to copyright. Use this tool responsibly and respect Instagram's terms of service.
- Never commit `.env` or `cookies.txt` (both are git-ignored).

## License

Provided as-is for educational purposes. Make sure you have the right to download and process any content you use with it.
