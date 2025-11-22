#!/usr/bin/env python3
"""
Telegram bot for processing Instagram recipe URLs.
"""
import os
import re
import logging
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

from recipe_workflow import RecipeWorkflow

# Load environment variables
load_dotenv()

# Configure logging with rotation
from logging.handlers import TimedRotatingFileHandler

# Create logs directory if it doesn't exist
Path("./logs").mkdir(exist_ok=True)

# Configure file handler with time-based rotation (daily, max 1 day retention)
file_handler = TimedRotatingFileHandler(
    './logs/telegram_bot.log',
    when='midnight',  # Rotate at midnight
    interval=1,  # Every 1 day
    backupCount=0,  # No backups, only keep current day
    encoding='utf-8'
)
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
))

# Console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
))

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    handlers=[file_handler, console_handler]
)

logger = logging.getLogger(__name__)

# Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
HUGO_SITE_PATH = os.getenv("HUGO_SITE_PATH", "./frontend")
WEBSITE_URL = os.getenv("WEBSITE_URL", "http://localhost:8000")
TELEGRAM_WHITELIST = os.getenv("TELEGRAM_WHITELIST", "")  # Comma-separated user IDs

# Instagram URL pattern
INSTAGRAM_URL_PATTERN = re.compile(
    r'(?:https?://)?(?:www\.)?instagram\.com/(?:reel|p|share)/([A-Za-z0-9_-]+)',
    re.IGNORECASE
)


class RecipeTelegramBot:
    """Telegram bot for recipe processing."""

    def __init__(self, token: str, openai_api_key: str, hugo_site_path: str, website_url: str, whitelist: str = ""):
        """
        Initialize the Telegram bot.

        Args:
            token: Telegram bot token
            openai_api_key: OpenAI API key
            hugo_site_path: Path to Hugo site
            website_url: Base URL for the website
            whitelist: Comma-separated list of whitelisted user IDs
        """
        self.token = token
        self.website_url = website_url
        self.workflow = RecipeWorkflow(
            openai_api_key=openai_api_key,
            hugo_site_path=hugo_site_path,
            keep_video=True,
            keep_audio=False
        )

        # Parse whitelist
        self.whitelist = set()
        if whitelist:
            try:
                self.whitelist = set(int(uid.strip()) for uid in whitelist.split(',') if uid.strip())
                logger.info(f"Whitelist enabled with {len(self.whitelist)} user(s)")
            except ValueError:
                logger.error("Invalid whitelist format. Should be comma-separated user IDs.")
                self.whitelist = set()
        else:
            logger.info("No whitelist configured - bot is open to all users")

    def is_user_whitelisted(self, user_id: int) -> bool:
        """
        Check if a user is whitelisted.

        Args:
            user_id: Telegram user ID

        Returns:
            True if user is whitelisted or whitelist is disabled
        """
        if not self.whitelist:
            return True
        return user_id in self.whitelist

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        user_id = update.effective_user.id
        username = update.effective_user.username or "Unknown"

        # Log user access
        logger.info(f"User {username} (ID: {user_id}) sent /start")

        # Check whitelist
        if not self.is_user_whitelisted(user_id):
            await update.message.reply_text(
                "🚫 **Access Denied**\n\n"
                "You are not whitelisted to use this bot.\n\n"
                f"Your Telegram ID: `{user_id}`\n\n"
                "Please contact the bot administrator if you believe this is an error."
            )
            logger.warning(f"Unauthorized access attempt by user {username} (ID: {user_id})")
            return

        welcome_message = """
👋 Welcome to the Recipe Bot!

I can help you extract recipes from Instagram reels and posts.

**How to use:**
1. Send me an Instagram URL (reel or post)
2. I'll process it and extract the recipe
3. You'll receive the recipe steps and a link to view it on the website

**Supported formats:**
- https://www.instagram.com/reel/ABC123/
- https://www.instagram.com/p/ABC123/
- https://www.instagram.com/share/ABC123/

**Commands:**
/start - Show this message
/help - Show help
/myid - Show your Telegram user ID

Just send me a link to get started!
"""
        await update.message.reply_text(welcome_message)

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        user_id = update.effective_user.id

        # Check whitelist
        if not self.is_user_whitelisted(user_id):
            await update.message.reply_text(
                "🚫 **Access Denied**\n\n"
                "You are not whitelisted to use this bot.\n\n"
                f"Your Telegram ID: `{user_id}`"
            )
            return

        help_message = """
**Commands:**
/start - Start the bot
/help - Show this help message
/myid - Show your Telegram user ID

**Usage:**
Simply send me an Instagram URL and I'll extract the recipe for you!

Example: https://www.instagram.com/reel/ABC123/
"""
        await update.message.reply_text(help_message)

    async def myid_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /myid command - shows user their Telegram ID."""
        user_id = update.effective_user.id
        username = update.effective_user.username or "No username"
        first_name = update.effective_user.first_name or ""
        last_name = update.effective_user.last_name or ""
        full_name = f"{first_name} {last_name}".strip()

        is_whitelisted = self.is_user_whitelisted(user_id)

        message = f"""
**Your Telegram Information:**

👤 Name: {full_name}
🆔 User ID: `{user_id}`
📝 Username: @{username}
{"✅ Status: Whitelisted" if is_whitelisted else "🚫 Status: Not whitelisted"}

Use this User ID to configure the whitelist.
"""
        await update.message.reply_text(message)

    def extract_instagram_url(self, text: str) -> Optional[str]:
        """
        Extract Instagram URL from message text.

        Args:
            text: Message text

        Returns:
            Instagram URL if found, None otherwise
        """
        match = INSTAGRAM_URL_PATTERN.search(text)
        if match:
            # Ensure the URL is properly formatted
            url = match.group(0)
            if not url.startswith('http'):
                url = 'https://' + url
            return url
        return None

    async def process_recipe_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Process a message containing an Instagram URL."""
        user_id = update.effective_user.id

        # Check whitelist
        if not self.is_user_whitelisted(user_id):
            await update.message.reply_text(
                "🚫 **Access Denied**\n\n"
                "You are not whitelisted to use this bot.\n\n"
                f"Your Telegram ID: `{user_id}`\n\n"
                "Please contact the bot administrator to request access."
            )
            logger.warning(f"Unauthorized recipe request from user ID: {user_id}")
            return

        message_text = update.message.text
        instagram_url = self.extract_instagram_url(message_text)

        if not instagram_url:
            await update.message.reply_text(
                "❌ No Instagram URL found in your message.\n\n"
                "Please send a valid Instagram reel or post URL.\n"
                "Example: https://www.instagram.com/reel/ABC123/"
            )
            return

        # Start processing
        await update.message.reply_text(
            f"🎬 Found Instagram URL!\n\n"
            f"Starting recipe processing...\n"
            f"This may take a minute or two."
        )

        try:
            # Step 1: Download
            await update.message.reply_text("⬇️ [1/5] Downloading Instagram reel...")
            download_result = self.workflow.downloader.download_reel(instagram_url, "./tmp")

            # Validate download result
            video_path = download_result.get('video_path')
            video_metadata = download_result.get('metadata')
            if not video_path or not video_metadata:
                raise ValueError("Download failed: Missing video path or metadata")

            await update.message.reply_text("✓ Download complete!")

            # Step 2: Transcribe
            await update.message.reply_text("🎙️ [2/5] Extracting and transcribing audio...")
            try:
                transcript_result = self.workflow.audio_extractor.extract_and_transcribe(
                    video_path,
                    keep_audio=False
                )
                transcript = transcript_result.get('text', '')
                if not transcript:
                    raise ValueError("Transcription returned empty text")
                await update.message.reply_text(f"✓ Transcription complete! ({len(transcript)} characters)")
            except Exception as e:
                logger.warning(f"Failed to transcribe: {e}")
                transcript = ""
                await update.message.reply_text("⚠️ Transcription failed, continuing with description only...")

            # Step 3: Parse
            await update.message.reply_text("🤖 [3/5] Parsing recipe using AI...")
            recipe_data = self.workflow.recipe_parser.parse_recipe(
                video_transcript=transcript,
                video_description=video_metadata.get('description', ''),
                video_title=video_metadata.get('title', '')
            )
            recipe_title = recipe_data.get('title', 'Unknown Recipe')
            await update.message.reply_text(f"✓ Recipe parsed: {recipe_title}")

            # Step 4: Enhance
            await update.message.reply_text("✨ [4/5] Enhancing recipe with additional details...")
            try:
                recipe_data = self.workflow.recipe_parser.enhance_recipe(recipe_data)
                await update.message.reply_text("✓ Recipe enhanced!")
            except Exception as e:
                logger.warning(f"Failed to enhance: {e}")
                await update.message.reply_text("⚠️ Enhancement failed, continuing...")

            # Step 5: Generate
            await update.message.reply_text("📝 [5/5] Generating recipe page...")
            note_path = self.workflow.hugo_generator.save_recipe(
                recipe_data,
                video_metadata,
                transcript=transcript if transcript else None,
                include_enhancements=True
            )
            await update.message.reply_text("✓ Recipe page generated!")

            # Build Hugo (in real implementation, trigger server rebuild)
            await update.message.reply_text("🔨 Rebuilding website...")

            # Trigger Hugo rebuild
            import subprocess
            try:
                subprocess.run(
                    ["hugo", "--gc", "--minify"],
                    cwd=str(self.workflow.hugo_generator.hugo_site_path),
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                await update.message.reply_text("✓ Website rebuilt!")
            except Exception as e:
                logger.error(f"Hugo rebuild failed: {e}")
                await update.message.reply_text("⚠️ Website rebuild failed, but recipe is saved")

            # Send success message with recipe details
            success_message = f"""
✅ **Recipe processed successfully!**

**{recipe_title}**

"""

            # Add ingredients summary
            ingredients = recipe_data.get('ingredients', [])
            if ingredients and len(ingredients) <= 5:
                success_message += "**Ingredients:**\n"
                for ing in ingredients:
                    item = ing.get('item', 'Unknown')
                    quantity = ing.get('quantity', '')
                    success_message += f"• {quantity} {item}\n".strip() + "\n"
                success_message += "\n"

            # Add instructions summary
            instructions = recipe_data.get('instructions', [])
            if instructions and len(instructions) <= 5:
                success_message += "**Instructions:**\n"
                for inst in instructions[:5]:
                    step = inst.get('step', '')
                    instruction = inst.get('instruction', '')
                    success_message += f"{step}. {instruction}\n"
                if len(instructions) > 5:
                    success_message += f"...and {len(instructions) - 5} more steps\n"
                success_message += "\n"

            # Add metadata
            time_info = recipe_data.get('time', {})
            if time_info.get('total'):
                success_message += f"⏱️ Total time: {time_info.get('total')}\n"

            servings = recipe_data.get('servings')
            if servings:
                success_message += f"🍽️ Servings: {servings}\n"

            difficulty = recipe_data.get('difficulty')
            if difficulty:
                success_message += f"📊 Difficulty: {difficulty}\n"

            # Create recipe URL from filename
            recipe_path = Path(note_path)
            recipe_slug = recipe_path.stem.lower().replace('_', '-')
            recipe_url = f"{self.website_url}/recipes/{recipe_slug}/"

            success_message += f"\n🔗 **View full recipe:**\n{recipe_url}"

            await update.message.reply_text(success_message)

            logger.info(f"Successfully processed recipe: {recipe_title}")

        except Exception as e:
            logger.error(f"Error processing recipe: {e}", exc_info=True)
            await update.message.reply_text(
                f"❌ **Error processing recipe:**\n\n"
                f"{str(e)}\n\n"
                f"Please try again or contact support if the issue persists."
            )

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle incoming messages."""
        user_id = update.effective_user.id

        # Check whitelist first
        if not self.is_user_whitelisted(user_id):
            await update.message.reply_text(
                "🚫 **Access Denied**\n\n"
                "You are not whitelisted to use this bot.\n\n"
                f"Your Telegram ID: `{user_id}`\n\n"
                "Use /myid to see your user information."
            )
            return

        message_text = update.message.text

        # Check if message contains Instagram URL
        if self.extract_instagram_url(message_text):
            await self.process_recipe_message(update, context)
        else:
            await update.message.reply_text(
                "👋 Hi! Send me an Instagram reel or post URL and I'll extract the recipe for you!\n\n"
                "Use /help for more information."
            )

    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle errors."""
        logger.error(f"Update {update} caused error {context.error}", exc_info=context.error)

        if update and update.message:
            await update.message.reply_text(
                "❌ An unexpected error occurred. Please try again later."
            )

    def run(self):
        """Run the bot."""
        if not self.token:
            raise ValueError("TELEGRAM_BOT_TOKEN not set")

        logger.info("Starting Telegram bot...")

        # Create application
        application = Application.builder().token(self.token).build()

        # Add handlers
        application.add_handler(CommandHandler("start", self.start_command))
        application.add_handler(CommandHandler("help", self.help_command))
        application.add_handler(CommandHandler("myid", self.myid_command))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))

        # Add error handler
        application.add_error_handler(self.error_handler)

        # Start the bot
        logger.info("Bot started successfully!")
        application.run_polling(allowed_updates=Update.ALL_TYPES)

    async def run_async(self):
        """Run the bot asynchronously (for integration with other async services)."""
        if not self.token:
            raise ValueError("TELEGRAM_BOT_TOKEN not set")

        logger.info("Starting Telegram bot (async mode)...")

        # Create application
        application = Application.builder().token(self.token).build()

        # Add handlers
        application.add_handler(CommandHandler("start", self.start_command))
        application.add_handler(CommandHandler("help", self.help_command))
        application.add_handler(CommandHandler("myid", self.myid_command))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))

        # Add error handler
        application.add_error_handler(self.error_handler)

        # Initialize and start
        await application.initialize()
        await application.start()
        await application.updater.start_polling(allowed_updates=Update.ALL_TYPES)

        logger.info("Bot started successfully (async mode)!")

        return application


def main():
    """Run the bot standalone."""
    if not TELEGRAM_BOT_TOKEN:
        print("❌ Error: TELEGRAM_BOT_TOKEN not set in .env file")
        print("\nPlease add your Telegram bot token to .env:")
        print("  TELEGRAM_BOT_TOKEN=your-bot-token-here")
        print("\nGet a token from @BotFather on Telegram")
        return

    if not OPENAI_API_KEY:
        print("❌ Error: OPENAI_API_KEY not set in .env file")
        print("\nPlease add your OpenAI API key to .env:")
        print("  OPENAI_API_KEY=your-api-key-here")
        return

    bot = RecipeTelegramBot(
        token=TELEGRAM_BOT_TOKEN,
        openai_api_key=OPENAI_API_KEY,
        hugo_site_path=HUGO_SITE_PATH,
        website_url=WEBSITE_URL,
        whitelist=TELEGRAM_WHITELIST
    )

    print("\n" + "="*60)
    print("TELEGRAM RECIPE BOT")
    print("="*60)
    print(f"Hugo site:     {HUGO_SITE_PATH}")
    print(f"Website URL:   {WEBSITE_URL}")
    print(f"Whitelist:     {'Enabled (' + str(len(bot.whitelist)) + ' users)' if bot.whitelist else 'Disabled (open to all)'}")
    print("Status:        Running...")
    print("="*60 + "\n")
    print("Bot is ready! Send Instagram URLs to start processing recipes.")
    if bot.whitelist:
        print(f"Note: Only whitelisted users can use this bot.")
    print("Press Ctrl+C to stop.\n")

    bot.run()


if __name__ == "__main__":
    main()
