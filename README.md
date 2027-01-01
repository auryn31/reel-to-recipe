# Instagram Recipe to Hugo

A Python-based toolkit to download Instagram recipe videos, transcribe them, extract recipe information using AI, and create beautifully formatted Hugo recipe pages.

## Features

### Complete Recipe Workflow
- **Download** Instagram reels and video posts with metadata
- **Transcribe** video audio using DeepSeek ASR
- **Parse** recipes using DeepSeek to extract ingredients, instructions, and more
- **Enhance** recipes with substitutions, storage tips, and pairing suggestions
- **Generate** Hugo-ready recipe pages directly to your Hugo site

### Individual Tools
Each component can be used independently:
- `server.py` - FastAPI server with Telegram bot integration
- `telegram_bot.py` - Standalone Telegram bot
- `recipe_service.py` - Background job queue shared by the API and bot
- `config.py` - LLM / transcription provider settings

**Share from iPhone:** see [IOS_SHORTCUT.md](IOS_SHORTCUT.md) (`POST /api/recipes`).
- `instagram_downloader.py` - Download videos and metadata
- `audio_extractor.py` - Extract and transcribe audio
- `recipe_parser.py` - Parse recipe information with AI
- `hugo_generator.py` - Generate Hugo recipe pages directly
- `obsidian_generator.py` - (Legacy) Generate Obsidian markdown notes
- `recipe_workflow.py` - Complete end-to-end automation

## Requirements

- Python 3.7+
- yt-dlp
- DeepSeek API key (used for parsing and transcription)
- ffmpeg (for audio extraction)
- Hugo (for building the website)

## Installation

1. Clone this repository or download the files

2. Install system dependencies:

   **macOS:**
   ```bash
   brew install ffmpeg hugo
   ```

   **Ubuntu/Debian:**
   ```bash
   sudo apt-get install ffmpeg
   # Install Hugo from https://gohugo.io/installation/
   ```

   **Windows:**
   - Download ffmpeg from [ffmpeg.org](https://ffmpeg.org/)
   - Download Hugo from [gohugo.io](https://gohugo.io/installation/)

3. Create a virtual environment (recommended):
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

4. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

5. Set up your API keys:

   Create a `.env` file in the project root:
   ```bash
   cp .env.example .env
   ```

   Then edit `.env` and add your keys:
   ```
   DEEPSEEK_API_KEY=your-actual-api-key-here
   # for the iOS Shortcut / API (see IOS_SHORTCUT.md):
   API_TOKEN=a-long-random-string
   TELEGRAM_BOT_TOKEN=your-telegram-bot-token-here  # Optional
   TELEGRAM_WHITELIST=your-telegram-user-id  # Optional, for restricting bot access
   ```

   - Get DeepSeek API key from: https://platform.deepseek.com/api_keys
   - Get Telegram bot token from: @BotFather on Telegram (optional)
   - Get your Telegram user ID from: @userinfobot on Telegram (optional)

6. Build the Hugo site initially:
   ```bash
   cd hugo-site/recipe-website
   hugo
   cd ../..
   ```

## Usage

### Server Mode with Telegram Bot (Easiest!)

Run the server to host your Hugo recipe site, process recipes via API, and enable Telegram bot:

```bash
python server.py
```

The server will:
- Host your Hugo recipe site at http://localhost:8080
- Provide an API at http://localhost:8080/docs for processing recipes
- Run a Telegram bot (if `TELEGRAM_BOT_TOKEN` is set)
- Automatically rebuild Hugo when new recipes are added

**Using the Telegram Bot:**

1. Create a bot on Telegram by messaging @BotFather
2. Get your Telegram user ID from @userinfobot
3. Add bot token and your user ID to `.env` file (for whitelist protection)
4. Start the server with `python server.py`
5. Send your bot an Instagram URL on Telegram
6. The bot will process the recipe and send you:
   - Progress updates for each step
   - Recipe ingredients and instructions
   - A link to view the full recipe on your website

**Security Note:** The bot denies everyone when `TELEGRAM_WHITELIST` is empty (set `TELEGRAM_ALLOW_ALL=true` to override). This matters because every request spends API credits.

**Add a recipe via API:**

```bash
curl -X POST "http://localhost:8080/api/recipe" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.instagram.com/reel/ABC123/", "enhance": true}'
```

Or use the interactive API docs at http://localhost:8080/docs

**API Endpoints:**
- `POST /api/recipe` - Process a new Instagram recipe
- `GET /api/recipes` - List all recipes
- `POST /api/rebuild` - Manually rebuild Hugo site
- `GET /api/health` - Health check

### Complete Recipe Workflow (Recommended)

Process an Instagram recipe video end-to-end:

```bash
python recipe_workflow.py https://www.instagram.com/reel/ABC123/
```

This will automatically save the recipe to `./hugo-site/recipe-website/content/recipes/` and any images to `./hugo-site/recipe-website/static/images/`.

**Advanced Options:**

```bash
# Specify Hugo site path
python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --hugo-site ./my-hugo-site

# Skip recipe enhancement (faster)
python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --no-enhance

# Delete video after processing
python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --no-keep-video

# Keep audio file for debugging
python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --keep-audio
```

### Individual Tools

#### 1. Download Video Only

```bash
python instagram_downloader.py https://www.instagram.com/reel/ABC123/
```

#### 2. Extract and Transcribe Audio

```bash
python audio_extractor.py video.mp4
```

#### 3. Parse Recipe from Text

```bash
python recipe_parser.py "First, mix 2 eggs with flour..."
```

### As a Python Module

```python
from recipe_workflow import RecipeWorkflow

# Initialize workflow
workflow = RecipeWorkflow(
    openai_api_key='your-api-key',
    hugo_site_path='./hugo-site/recipe-website'
)

# Process recipe
result = workflow.process_recipe(
    instagram_url='https://www.instagram.com/reel/ABC123/',
    enhance=True
)

print(f"Recipe: {result['recipe_data']['title']}")
print(f"Note saved to: {result['note_path']}")
```

## Supported URL Formats

- Reels: `https://www.instagram.com/reel/ABC123/`
- Posts: `https://www.instagram.com/p/ABC123/`
- Share links: `https://www.instagram.com/share/ABC123/`

## Output

### Hugo Recipe Page

The generated Hugo recipe page includes:

- **YAML frontmatter** with metadata (tags, difficulty, servings, source)
- **Recipe title and description**
- **Info section** (prep time, cook time, servings, difficulty)
- **Ingredients list** with quantities and notes
- **Step-by-step instructions**
- **Tips and tricks**
- **Substitutions** for ingredients
- **Storage recommendations**
- **Pairing suggestions**
- **Nutritional highlights**
- **Source information** (author, URL, likes, comments)
- **Video transcript** (collapsible section)

### Example Hugo Recipe Page Structure

```markdown
---
title: Fluffy Pancakes
date: 2025-10-20
tags: [recipe, instagram, breakfast, quick]
difficulty: Easy
servings: 4
source: Instagram
source_url: https://www.instagram.com/reel/ABC123/
author: Chef Name
---

# Fluffy Pancakes

_Delicious and fluffy pancakes perfect for weekend breakfast_

## 📊 Info

- **Prep Time:** 10 min
- **Cook Time:** 15 min
- **Total Time:** 25 min
- **Servings:** 4
- **Difficulty:** Easy

## 🛒 Ingredients

- 2 cups all-purpose flour
- 2 tablespoons sugar
- 2 teaspoons baking powder
- 1/2 teaspoon salt
- 2 eggs _room temperature_
- 1 3/4 cups milk

## 👨‍🍳 Instructions

1. Mix dry ingredients in a large bowl
2. Whisk eggs and milk together
3. Combine wet and dry ingredients
4. Cook on griddle until bubbles form

...
```

## Example Workflow Output

```
============================================================
RECIPE WORKFLOW STARTING
============================================================

[1/5] Downloading Instagram reel...
✓ Video downloaded: ig-reel_20251020_105904.mp4
✓ Metadata saved: ig-reel_20251020_105904.mp4.json

[2/5] Extracting and transcribing audio...
Extracting audio from ig-reel_20251020_105904.mp4...
Audio extracted successfully: ig-reel_20251020_105904.mp3
Transcribing audio using DeepSeek ASR...
✓ Transcription complete: 487 characters

[3/5] Parsing recipe using the LLM...
Parsing recipe using OpenAI GPT...
✓ Recipe parsed: Chocolate Chip Cookies

[4/5] Enhancing recipe with additional details...
✓ Recipe enhanced

[5/5] Generating Hugo recipe note...
✓ Recipe note created: hugo-site/recipe-website/content/recipes/Chocolate_Chip_Cookies.md

============================================================
WORKFLOW COMPLETE!
============================================================

📖 Recipe: Chocolate Chip Cookies
📁 Note:   hugo-site/recipe-website/content/recipes/Chocolate_Chip_Cookies.md
🎥 Video:  ig-reel_20251020_105904.mp4
============================================================
```

## Troubleshooting

### "LLM API key not set"
Make sure you've created a `.env` file with your API key:
```bash
cp .env.example .env
# Edit .env and add your actual API key
```

Or set it as an environment variable:
```bash
export DEEPSEEK_API_KEY='your-api-key-here'
```

### "yt-dlp is not installed"
Make sure you've installed the requirements:
```bash
pip install -r requirements.txt
```

### "ffmpeg not found"
Install ffmpeg for your operating system:
- **macOS:** `brew install ffmpeg`
- **Ubuntu:** `sudo apt-get install ffmpeg`
- **Windows:** Download from [ffmpeg.org](https://ffmpeg.org/)

### "Failed to fetch metadata from Instagram"
This could happen if:
- The URL is invalid or the post has been deleted
- The post is private (this tool only works with public posts)
- Instagram has updated their API (try updating yt-dlp: `pip install --upgrade yt-dlp`)

### "Failed to transcribe audio"
Check that:
- Your OpenAI API key is valid
- The video has audio content
- Your API key has sufficient credits

### Rate Limiting
If you're downloading many videos:
- Instagram may temporarily rate limit your requests (wait a few minutes)
- OpenAI has rate limits based on your tier (check your usage dashboard)

## Cost Estimates

DeepSeek API usage (approximate, per recipe):
- **ASR** (transcription): ~$0.12 per hour of audio (a 1-minute reel is ~$0.002)
- **Chat** (parsing + enhancement): well under $0.01 per recipe

**Total:** typically around a cent per recipe video

## Project Structure

```
instagram_reel/
├── server.py                  # FastAPI server with Telegram bot
├── telegram_bot.py            # Telegram bot integration
├── instagram_downloader.py   # Download videos and metadata
├── audio_extractor.py         # Extract and transcribe audio
├── recipe_parser.py           # Parse recipes with GPT
├── hugo_generator.py          # Generate Hugo recipe pages
├── obsidian_generator.py      # (Legacy) Generate Obsidian notes
├── recipe_workflow.py         # Complete automation script
├── sync_to_hugo.py            # (Legacy) Sync Obsidian to Hugo
├── test_api.py                # API testing script
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variables template
├── .gitignore                 # Git ignore rules
├── README.md                  # This file
└── hugo-site/                 # Hugo website
    └── recipe-website/        # Hugo site files
        ├── content/           # Markdown content (recipes auto-generated here)
        ├── static/            # Static assets (images auto-saved here)
        ├── public/            # Built site (served by server)
        ├── themes/            # Hugo themes
        └── hugo.toml          # Hugo configuration
```

## Hugo Website

This project includes a complete Hugo-based website to display your recipes online!

### Quick Start (Server Mode)

1. **Start the server:**
   ```bash
   python server.py
   ```

2. **Open your browser:**
   http://localhost:8080

3. **Add recipes:**
   - **Via Telegram:** Send an Instagram URL to your bot
   - **Via API:** Visit http://localhost:8080/docs for interactive API
   - **Via curl:**
     ```bash
     curl -X POST "http://localhost:8080/api/recipe" \
       -H "Content-Type: application/json" \
       -d '{"url": "https://www.instagram.com/reel/ABC123/"}'
     ```

### Telegram Bot Setup

1. **Create a Telegram bot:**
   - Open Telegram and message [@BotFather](https://t.me/botfather)
   - Send `/newbot` and follow the instructions
   - Copy the bot token you receive

2. **Get your Telegram User ID (for whitelist):**
   - Start your bot temporarily to get your ID
   - OR use [@userinfobot](https://t.me/userinfobot) on Telegram
   - Send any message and it will show your user ID

3. **Add configuration to .env:**
   ```
   TELEGRAM_BOT_TOKEN=your-bot-token-here
   TELEGRAM_WHITELIST=your-user-id-here
   ```

   For multiple users (comma-separated):
   ```
   TELEGRAM_WHITELIST=123456789,987654321
   ```

   To allow all users (not recommended):
   ```
   TELEGRAM_WHITELIST=
   ```

4. **Start the server:**
   ```bash
   python server.py
   ```

5. **Use your bot:**
   - Find your bot on Telegram
   - Send `/start` to begin
   - Send any Instagram recipe URL
   - Bot will process it and send you updates and the final recipe link

**Telegram Bot Features:**
- ✅ **Whitelist protection** - Only authorized users can use the bot
- 📊 Real-time progress updates for each processing step
- 📝 Recipe ingredients and instructions summary
- 🔗 Direct link to view full recipe on your website
- 🌐 Works alongside the web server and API

**Telegram Bot Commands:**
- `/start` - Show welcome message and instructions
- `/help` - Show help and usage information
- `/myid` - Show your Telegram user ID and whitelist status

### Manual Workflow

1. **Process recipes from Instagram:**
   ```bash
   python recipe_workflow.py https://www.instagram.com/reel/ABC123/
   ```

2. **Rebuild Hugo:**
   ```bash
   cd hugo-site/recipe-website
   hugo
   ```

3. **Run the Hugo dev server:**
   ```bash
   hugo server
   ```

4. **Open your browser:**
   http://localhost:1313

### Legacy Workflow (Obsidian → Hugo)

If you still want to use Obsidian as an intermediary:
1. Generate Obsidian notes using `obsidian_generator.py`
2. Sync to Hugo using `python sync_to_hugo.py`

### Deploy Your Site

The Hugo site can be deployed to:
- **Netlify** (recommended) - Automatic deploys from Git
- **GitHub Pages** - Free hosting with GitHub Actions
- **Vercel** - Fast edge hosting
- **Any static host** - Build with `hugo --gc --minify`

See `hugo-site/README.md` for detailed deployment instructions.

## Notes

- This tool only works with **public** Instagram content
- Requires an OpenAI API key (costs apply)
- Respects Instagram's terms of service - use responsibly
- Downloaded content may be subject to copyright
- Designed specifically for recipe videos

## Dependencies

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - Video downloader
- [DeepSeek API](https://api-docs.deepseek.com/) - Chat and speech-to-text
- [ffmpeg](https://ffmpeg.org/) - Audio extraction

## Contributing

Contributions are welcome! Some ideas:
- Support for other video platforms (YouTube, TikTok)
- Batch processing multiple URLs
- GUI interface
- Automatic tagging improvements
- Nutrition calculation integration

## License

This project is provided as-is for educational purposes. Please ensure you have the right to download and process any content you use with this tool.
