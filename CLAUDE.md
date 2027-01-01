# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Instagram Recipe to Hugo is a Python-based pipeline that downloads Instagram recipe videos, transcribes them with DeepSeek ASR, extracts structured recipe data with DeepSeek chat, and generates Hugo static site pages with a brutalist design aesthetic. The system accepts recipes via an authenticated REST endpoint (`POST /api/recipes`, used by an iOS Shortcut, see IOS_SHORTCUT.md) and an optional Telegram bot (deny-all unless whitelisted) and a FastAPI server to host the Hugo site.

## Core Architecture

### Pipeline Flow
The recipe processing pipeline consists of 5 sequential steps:

1. **Download** (instagram_downloader.py) → Downloads Instagram reel/post + metadata
2. **Transcribe** (audio_extractor.py) → Extracts audio with ffmpeg + transcribes with DeepSeek ASR
3. **Parse** (recipe_parser.py) → Extracts structured recipe data with GPT-4o
4. **Enhance** (recipe_parser.py) → Adds substitutions, storage tips, pairings with GPT-4o
5. **Generate** (hugo_generator.py) → Creates Hugo markdown with frontmatter

The `recipe_workflow.py` orchestrates this entire pipeline, while `telegram_bot.py` provides the Telegram bot interface and `server.py` hosts the Hugo static site.

### Key Design Decisions

**Direct Hugo Generation**: The system generates Hugo files directly to `frontend/content/recipes/` and images to `frontend/static/images/` without any intermediary.

**Language & Units**: All recipe parsing prompts enforce:
- English-only ingredient names and instructions (translates non-English content)
- Metric units only (grams, ml, Celsius) with automatic conversion
- This is critical for consistency and is enforced in recipe_parser.py system prompts

**100% Vegan & Auto-Veganization**: All recipes are automatically made vegan:
- **Automatic replacement:** Non-vegan ingredients are replaced with vegan alternatives during parsing
- **Original noted:** The original ingredient is shown in brackets (e.g., "tofu (originally chicken)")
- **Recipe title:** "Vegan" prefix added if the recipe was veganized
- **Tags:** "vegan" tag always included
- **Substitutions:** Only suggests plant-based alternatives (legumes, nuts, seeds, tofu, plant milks)
- **Never suggests:** dairy, eggs, meat, fish, honey, or any animal products
- This is enforced in both `prompts/recipe_parsing.txt` and `prompts/recipe_enhancement.txt`

**Hugo Site Structure**: The Hugo site (in `frontend/` directory) uses custom layouts (not a standard theme):
- `layouts/index.html` - Grid of recipe cards (Instagram-style 3:4 aspect ratio)
- `layouts/recipes/single.html` - Individual recipe page with hero image
- `layouts/partials/recipe-card.html` - Reusable card component
- `layouts/_default/baseof.html` - Base template with brutalist header

**Video Storage**: Downloaded videos are stored in the `tmp/` directory and are kept permanently for reference. Videos are never deleted after processing.

**Brutalist Design Philosophy**: The website has a minimalist brutalist aesthetic:
- White background, thick black borders (3px solid #000)
- No gaps between grid items (border-collapse effect)
- Bold uppercase typography (900 weight, -0.03em letter-spacing)
- High contrast colors only (black/white)
- No rounded corners, no gradients, no shadows (except on interactive elements)
- Vegan-friendly (broccoli emoji 🥦 instead of egg for placeholders)

### Data Flow

```
Instagram URL (via Telegram bot)
    ↓
instagram_downloader.py (yt-dlp) → tmp/video.mp4 + tmp/metadata.json (kept permanently)
    ↓
audio_extractor.py (ffmpeg + DeepSeek ASR) → transcript.txt
    ↓
recipe_parser.py (GPT-4o) → recipe_data dict
    ↓
recipe_parser.py enhance (GPT-4o) → enhanced_recipe_data dict
    ↓
hugo_generator.py → frontend/content/recipes/Recipe_Name.md + frontend/static/images/recipe_id.jpg
    ↓
Hugo rebuild (subprocess) → frontend/public/ (static site served by FastAPI)
```

## Dependencies

**Key Python Packages (see requirements.txt):**
- `yt-dlp>=2024.0.0` - Instagram video downloader
- `openai>=1.0.0` - OpenAI-compatible SDK used for the DeepSeek chat API (recipe parsing)
- `ffmpeg-python>=0.2.0` - Audio extraction wrapper (requires system ffmpeg)
- `fastapi>=0.104.0` + `uvicorn[standard]>=0.24.0` - Web server
- `python-telegram-bot>=20.0` - Telegram bot integration (async API)
- `slowapi>=0.1.9` - Rate limiting for FastAPI
- `pyjwt>=2.8.0` - JWT-based session authentication
- `tenacity>=8.2.0` - Retry logic for API calls

**System Dependencies:**
- `ffmpeg` - Audio/video processing (required by ffmpeg-python)
- `hugo` (extended) - Static site generator (v0.151.0 in Docker, any recent version locally)

## Initial Setup

**Prerequisites:**
- Python 3.11+ (3.7+ works but 3.11 recommended for Docker)
- ffmpeg (for audio extraction)
- Hugo extended v0.151.0+ (for building the site)

**First-time setup:**
```bash
# Install system dependencies (macOS)
brew install ffmpeg hugo

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Edit .env and add your DEEPSEEK_API_KEY and TELEGRAM_BOT_TOKEN

# Build Hugo site for first time
cd frontend
hugo --gc --minify
cd ..

# Create tmp directory for videos
mkdir -p tmp
```

## Development Commands

### Local Development

**Run server with Telegram bot:**
```bash
python server.py
```
Server runs on port 8000 and serves Hugo site at http://localhost:8000

Logs are written to `./logs/server.log` with automatic rotation (10MB max, 5 backups)

**Process single recipe manually:**
```bash
python recipe_workflow.py https://www.instagram.com/reel/ABC123/
```

**Rebuild Hugo site:**
```bash
cd frontend
hugo --gc --minify
```

**Hugo development server (for theme testing only):**
```bash
cd frontend
hugo server
```
Note: Use `python server.py` instead for normal development since it includes the Telegram bot.

### Docker Commands

**Build and run:**
```bash
docker-compose up -d
```

**View logs:**
```bash
docker-compose logs -f recipe-server
```

**Rebuild after code changes:**
```bash
docker-compose down
docker-compose up -d --build
```

**Access container shell:**
```bash
docker-compose exec recipe-server bash
```

### Testing Individual Components

Each component can be run standalone for testing:

**Test Instagram downloader:**
```bash
python instagram_downloader.py https://www.instagram.com/reel/ABC123/
# Downloads to ./tmp/ by default
```

**Test audio extraction/transcription:**
```bash
python audio_extractor.py video.mp4
# Extracts audio to video.mp3, then transcribes with DeepSeek ASR
# Audio file is deleted by default unless --keep-audio flag is used
```

**Test recipe parsing:**
```bash
python recipe_parser.py "First, mix 2 eggs..."
# Parses raw transcript text into structured recipe data
# Outputs JSON to stdout
```

**Test API endpoints:**
```bash
python test_api.py
# Runs a suite of tests against the running server
# Server must be running on port 8000
```

### Debugging Tips

**Check logs:**
```bash
# Local development
tail -f logs/server.log

# Docker
docker-compose logs -f recipe-server
```

**Test full workflow without Telegram:**
```bash
python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --keep-audio
# Add --keep-audio to inspect audio extraction
# Add --no-keep-video to delete video after processing
# Add --no-enhance to skip enhancement step (faster)
```

**Inspect generated recipe:**
```bash
# Find most recently created recipe
ls -lt frontend/content/recipes/ | head -5

# View the markdown
cat frontend/content/recipes/Recipe_Name.md
```

**Manually rebuild Hugo after making template changes:**
```bash
cd frontend
hugo --gc --minify --verbose
# Use --verbose to see detailed build output
```

## Critical Implementation Details

### Recipe Parser Prompts

The `recipe_parser.py` uses template files for all GPT prompts, making them easy to modify without touching code:

**Prompt Templates:**
1. **`prompts/recipe_parsing.txt`** - Main recipe extraction prompt
2. **`prompts/recipe_enhancement.txt`** - Vegan substitutions and enhancements prompt
3. **`frontend/archetypes/default.md`** - Hugo recipe structure template

On initialization, RecipeParser loads all three templates and:
1. Uses `recipe_parsing.txt` as the system prompt for parsing
2. Appends the archetype template so GPT knows the exact output format
3. Uses `recipe_enhancement.txt` as the system prompt for enhancements

**Critical requirements enforced by the prompts:**

1. **ALL ingredient names MUST be in English** - Translates any non-English ingredients
2. **ALL measurements MUST be in metric units** - Converts cups, oz, lb, etc. to ml, g, kg
3. **ALL temperatures MUST be in Celsius**
4. **ALL recipes MUST be 100% vegan** - Automatically replaces non-vegan ingredients with vegan alternatives
5. **Original ingredients noted** - Shows what was replaced in brackets (e.g., "vegan butter (originally butter)")
6. **ALL substitutions MUST be 100% vegan** - Never suggests dairy, eggs, meat, fish, honey, or any animal products

**To modify prompts:** Simply edit the `.txt` files in the `prompts/` directory. Changes take effect on next recipe processing (no code changes needed).

### Hugo Hero Image Implementation

Recipe detail pages (single.html) use a dual-layer hero image approach:
- Background layer: Heavily blurred (`blur(20px)`) at 80% opacity, scaled 110% to avoid blur edges
- Foreground layer: Main image with `object-fit: contain` to show full image without cropping
- Container: Fixed height of 30rem, flexbox centered
- Z-index: background=0, foreground=1

This creates a visually appealing header where the full recipe image is visible against a blurred version of itself.

### Recipe Card Hover Effects

Cards on the homepage have specific hover behaviors:
- Background image: Applies `blur(8px)` and `scale(1.05)` on hover
- Button: Lifts up (`translateY(-4px)`), adds shadow, letter-spacing expands from 0.05em to 0.1em
- Color inversion: Button changes from white bg/black text to black bg/white text
- NO scale down effect on the card itself

### Telegram Bot Whitelist

The Telegram bot uses user IDs (not phone numbers) for access control:
- User IDs are obtained via `/myid` command or @userinfobot
- Comma-separated list in `TELEGRAM_WHITELIST` env var
- Empty whitelist = allow all users (not recommended for production)
- Whitelist is checked in `telegram_bot.py:is_user_whitelisted()` before processing

### Server Configuration

The FastAPI server (`server.py`) runs on port 8000 and:
- Serves Hugo static files from `frontend/public/`
- Runs Telegram bot in background using `python-telegram-bot` v20.0+ (must use async)
- Rebuilds Hugo automatically after recipe processing via `subprocess.run(["hugo", "--gc", "--minify"])`
- Uses `uvicorn` with standard config (no special ASGI settings)
- Only provides utility endpoints: `/api/health`, `/api/rebuild`, `/login`, `/logout`
- All recipe processing is done through the Telegram bot, not via REST API
- Optional password protection with JWT-based sessions (30-day sliding expiration)
- Rate limiting via slowapi (uses get_remote_address as key function)
- Rotating file logs in `./logs/` directory (10MB max per file, 5 backups)

**Password Protection Details:**
When `WEBSITE_PASSWORD` is set, the server:
1. Redirects all requests to `/login` if not authenticated
2. Uses JWT tokens stored in httpOnly cookies
3. Tokens expire after 30 days but are automatically refreshed on each request (sliding expiration)
4. In production mode (`ENVIRONMENT=production`), requires HTTPS for secure cookies
5. Login page served from `frontend/content/login.md` via custom layout

### Environment Variables

Required in `.env`:
- `DEEPSEEK_API_KEY` - Required. Used for parsing/enhancement (chat, `DEEPSEEK_MODEL` overrides `deepseek-flash`) and transcription (ASR; audio is converted to 16 kHz WAV and split into 100 s chunks: API limit is 120 s/8 MiB)
- `API_TOKEN` - Bearer token for `POST /api/recipes` and `/api/rebuild` (endpoints disabled if neither this nor `WEBSITE_PASSWORD` is set)
- `SECRET_KEY` - required in production when `WEBSITE_PASSWORD` is set
- `TELEGRAM_BOT_TOKEN` - From @BotFather (optional but needed for bot)

Optional:
- `TELEGRAM_WHITELIST` - Comma-separated user IDs
- `WEBSITE_URL` - For generating recipe links (default: http://localhost:8000)
- `HUGO_SITE_PATH` - Path to Hugo site (default: ./frontend)
- `WEBSITE_PASSWORD` - Password to protect the website (leave empty to disable)
- `SECRET_KEY` - Secret key for session cookies (auto-generated if not set)

### Hugo Configuration

Key settings in `frontend/hugo.toml`:
- `baseURL` is set to '/' (dynamic, works with any domain)
- `WEBSITE_URL` env var controls the domain for recipe links in Telegram bot
- Custom layouts in `frontend/layouts/` override the Dream theme
- Recipe pages MUST be in `frontend/content/recipes/` directory
- Images MUST be in `frontend/static/images/` directory
- Unsafe HTML is enabled in markdown (`markup.goldmark.renderer.unsafe = true`)
- Using Dream theme as base, but all critical layouts are overridden in `frontend/layouts/`

## File Structure Notes

**Main Python modules:**
- `server.py` - FastAPI server, serves Hugo site, `/api/recipes` endpoint, runs Telegram bot
- `recipe_service.py` - single-worker job queue used by the API and the bot
- `config.py` - LLM/transcription provider settings
- `site_builder.py` - shared Hugo build helper
- `telegram_bot.py` - Telegram bot integration with RecipeWorkflow
- `recipe_workflow.py` - Orchestrates full pipeline
- `instagram_downloader.py` - Uses yt-dlp to download Instagram content
- `audio_extractor.py` - Uses ffmpeg + DeepSeek ASR
- `recipe_parser.py` - DeepSeek prompts for parsing and enhancement
- `hugo_generator.py` - Generates Hugo markdown with YAML frontmatter

**Hugo site:**
- `frontend/` - Complete Hugo site
- `frontend/content/recipes/` - Auto-generated recipe markdown files
- `frontend/static/images/` - Auto-downloaded recipe images
- `frontend/layouts/` - Custom brutalist templates (NOT using theme layouts)
- `frontend/public/` - Built static site (served by FastAPI)

**Video storage:**
- `tmp/` - Downloaded Instagram videos and metadata (kept permanently)

**Prompts:**
- `prompts/recipe_parsing.txt` - GPT prompt for recipe extraction
- `prompts/recipe_enhancement.txt` - GPT prompt for vegan substitutions

**Docker:**
- `Dockerfile` - Multi-stage build, supports ARM64 and AMD64
- `docker-compose.yml` - Orchestration with persistent volumes
- `DEPLOYMENT.md` - Comprehensive deployment documentation

**Docker Volumes:**
The docker-compose setup persists data across restarts using named volumes:
- `hugo-content:/app/frontend/content` - Recipe markdown files
- `hugo-images:/app/frontend/static/images` - Recipe images
- `hugo-public:/app/frontend/public` - Built Hugo site
- `recipe-videos:/app/tmp` - Downloaded Instagram videos
- `recipe-logs:/app/logs` - Server and application logs

**Other directories:**
- `logs/` - Local development logs (created automatically, not in git)

## Common Patterns

### Adding a New Recipe via Telegram Bot

The primary way to add recipes is through the Telegram bot:
1. Send an Instagram URL to your bot
2. The bot will automatically download, transcribe, parse, and publish the recipe
3. Videos are saved to `tmp/` directory and kept permanently

### Adding a New Recipe via Python (manual)

```python
from recipe_workflow import RecipeWorkflow

workflow = RecipeWorkflow()
result = workflow.process_recipe(
    instagram_url='https://www.instagram.com/reel/ABC123/',
    enhance=True,
    output_dir='./tmp'  # Videos saved here
)
```

### Modifying Hugo Templates

After modifying any file in `frontend/layouts/`, rebuild:
```bash
cd frontend
hugo --gc --minify
```

The server will automatically pick up changes in the `frontend/public/` directory.

### Modifying Prompts and Templates

**To change recipe structure:**
1. Edit `frontend/archetypes/default.md` - defines the Hugo markdown structure
2. The parser automatically includes this in GPT prompts
3. Test with a sample recipe to ensure all fields populate correctly
4. Rebuild Hugo: `cd frontend && hugo --gc --minify`

**To change parsing behavior:**
1. Edit `prompts/recipe_parsing.txt` - controls how recipes are extracted from videos
2. Keep language and metric unit requirements intact
3. Test with diverse recipes (various languages, imperial measurements)

**To change vegan substitutions:**
1. Edit `prompts/recipe_enhancement.txt` - controls substitutions and enhancements
2. Keep the CRITICAL VEGAN REQUIREMENTS intact
3. You can add more preferred ingredients or adjust nutritional focus

All changes take effect immediately (no code changes or restarts needed).

### Styling the Hugo Site

All styles are embedded in layout files (no separate CSS files):
- Card styles: `frontend/layouts/partials/recipe-card.html`
- Single page styles: `frontend/layouts/recipes/single.html`
- Base/header styles: `frontend/layouts/_default/baseof.html`
- Homepage styles: `frontend/layouts/index.html`

Preserve brutalist design principles when modifying:
- 3px solid black borders
- Black (#000) and white (#fff) only
- Font weight 900 for headings
- Uppercase text with tight letter-spacing (-0.03em)

## Error Handling & Recovery

**Pipeline Resilience:**
The recipe workflow (recipe_workflow.py) is designed to continue even if some steps fail:
- If transcription fails, it uses an empty string as transcript
- If enhancement fails, it falls back to the basic parsed recipe
- Recipe parser uses tenacity for automatic retries on API failures

**Manual Recovery:**
If a recipe fails midway through processing:
1. Video and metadata are already saved to `tmp/`
2. Can resume from any step by running components individually
3. Audio can be re-extracted from the saved video
4. Recipe can be re-parsed from saved transcript

**Example manual recovery:**
```bash
# If transcription failed, retry just that step
python audio_extractor.py tmp/saved_video.mp4

# If parsing failed, retry with saved transcript
python recipe_parser.py "$(cat transcript.txt)"

# Generate Hugo page manually with recipe JSON
# (requires modifying hugo_generator.py or using Python API)
```

## Troubleshooting

### Hugo not rebuilding
The Telegram bot rebuilds Hugo via subprocess after recipe creation. If changes don't appear:
```bash
cd frontend
hugo --gc --minify
```

### Telegram bot not receiving messages
Check whitelist configuration. Use `/myid` command to verify user ID is in `TELEGRAM_WHITELIST`.

### Recipe parsing returns wrong language
Verify system prompt in `recipe_parser.py` contains: "ALL ingredient names MUST be in English - translate any non-English ingredient names to English"

The recipe parser loads prompts from `prompts/recipe_parsing.txt`, so check that file.

### Docker build fails on Hugo step
The Dockerfile uses `TARGETARCH` to download correct Hugo binary (ARM64 vs AMD64). Ensure Docker BuildKit is enabled.

### Images not appearing on recipe pages
Check that:
1. Image was downloaded to `frontend/static/images/` (see hugo_generator.py:download_image)
2. Frontmatter contains `image: /images/filename.jpg`
3. Hugo site was rebuilt after image download

### Videos not being saved
Check that:
1. The `tmp/` directory exists in the project root
2. The workflow is using `output_dir="./tmp"` when calling `process_recipe()`
3. Videos should never be deleted - they are kept permanently in `tmp/`

### DeepSeek API limits
If you're processing many recipes:
- ASR allows at most 50 concurrent requests per account (429 on excess) and the app retries 429/503/504
- recipe_parser.py uses tenacity with exponential backoff for chat API retries
- Recipes are processed one at a time, so limits are rarely a concern

### yt-dlp Instagram download failures
Instagram occasionally blocks yt-dlp. If downloads fail:
```bash
# Update yt-dlp to latest version
pip install --upgrade yt-dlp

# Test with a known working public post
python instagram_downloader.py https://www.instagram.com/reel/[test-id]/
```

### Homepage loading many images at once
When the landing page displays many recipe cards, all images load simultaneously which can cause:
- Network connection errors (200 response but connection lost)
- Slow page load times
- Browser performance issues

**Current implementation:**
- Lazy loading is already enabled (`loading="lazy"` on line 5 of `frontend/layouts/partials/recipe-card.html`)
- However, browser lazy loading may not be aggressive enough for many high-res images

**Additional solutions to implement:**
1. **Pagination** - Limit recipes per page using Hugo's pagination (modify `frontend/layouts/index.html`)
   ```html
   {{ $paginator := .Paginate (where .Site.RegularPages "Section" "recipes") 12 }}
   {{ range $paginator.Pages }}
     {{ partial "recipe-card.html" . }}
   {{ end }}
   {{ template "_internal/pagination.html" . }}
   ```

2. **Image optimization** - Compress/resize images in `hugo_generator.py` before saving to `frontend/static/images/`
   - Install Pillow: `pip install Pillow`
   - Resize images to max 1200px width
   - Compress quality to 85%

3. **Thumbnail generation** - Create separate thumbnail folder and modify recipe-card.html to use smaller versions

4. **Limit initial load** - Show only 9-12 recipes initially with "Load More" button

5. **Image placeholders** - Use blur-up technique with low-res placeholders

The images are downloaded from Instagram posts and saved directly to `frontend/static/images/` without compression. They can be quite large (often 1080x1350px or larger), which causes the connection issues when loading many simultaneously.

## Cost Considerations

Per-recipe DeepSeek API costs (approximate):
- ASR: ~$0.12 per hour of audio (~$0.002 per minute-long reel)
- Chat (parsing + enhancement): well under $0.01
- **Total: roughly a cent per recipe**

Monitor usage at https://platform.deepseek.com/usage
