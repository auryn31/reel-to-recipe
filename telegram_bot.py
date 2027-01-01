#!/usr/bin/env python3
"""
Telegram bot for processing Instagram recipe URLs.
"""
import os
import asyncio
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

from instagram_downloader import InstagramDownloader
from recipe_service import RecipeService, QueueFullError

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
HUGO_SITE_PATH = os.getenv("HUGO_SITE_PATH", "./frontend")
WEBSITE_URL = os.getenv("WEBSITE_URL", "http://localhost:8000")
TELEGRAM_WHITELIST = os.getenv("TELEGRAM_WHITELIST", "")  # Comma-separated user IDs

POLL_INTERVAL_SECONDS = 3
MAX_WAIT_SECONDS = 15 * 60


class RecipeTelegramBot:
    """Telegram bot for recipe processing."""

    def __init__(self, token: str, service: RecipeService, whitelist: str = ""):
        """
        Initialize the Telegram bot.

        Args:
            token: Telegram bot token
            service: Shared recipe processing service
            whitelist: Comma-separated list of whitelisted user IDs. An empty whitelist
                denies everyone unless TELEGRAM_ALLOW_ALL=true is set.
        """
        self.token = token
        self.service = service
        self.allow_all = os.getenv("TELEGRAM_ALLOW_ALL", "").lower() in ("1", "true", "yes")

        try:
            self.whitelist = {int(uid.strip()) for uid in whitelist.split(',') if uid.strip()}
        except ValueError:
            raise ValueError("Invalid TELEGRAM_WHITELIST. Use comma-separated numeric user IDs.")

        if self.whitelist:
            logger.info(f"Whitelist enabled with {len(self.whitelist)} user(s)")
        elif self.allow_all:
            logger.warning("No whitelist configured and TELEGRAM_ALLOW_ALL is set - bot is open to all users")
        else:
            logger.warning("No TELEGRAM_WHITELIST configured - the bot will deny all users")

    def is_user_whitelisted(self, user_id: int) -> bool:
        """
        Check if a user may use the bot (fails closed when no whitelist is configured).

        Args:
            user_id: Telegram user ID
        """
        if self.whitelist:
            return user_id in self.whitelist
        return self.allow_all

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
        return InstagramDownloader.extract_instagram_url(text)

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

        try:
            job = self.service.submit(instagram_url)
        except QueueFullError as e:
            await update.message.reply_text(f"⏳ {e}")
            return

        status_message = await update.message.reply_text("🎬 Found Instagram URL! Processing...")

        # Wait for the background job, showing progress without blocking the event loop
        last_step = None
        waited = 0
        while job["status"] in ("queued", "running"):
            if waited >= MAX_WAIT_SECONDS:
                await update.message.reply_text("⌛ Still processing - check the website later.")
                return
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            waited += POLL_INTERVAL_SECONDS
            job = self.service.get(job["id"]) or job
            if job["step"] != last_step:
                last_step = job["step"]
                try:
                    await status_message.edit_text(f"⚙️ {last_step}...")
                except Exception:
                    pass

        if job["status"] != "done":
            await update.message.reply_text(f"❌ Error processing recipe: {job['error']}")
            return

        recipe_data = job.get("recipe_data") or {}
        message = f"✅ Recipe processed successfully!\n\n{job['title'] or 'Recipe'}\n"
        time_info = recipe_data.get('time')
        if isinstance(time_info, dict) and time_info.get('total'):
            message += f"⏱️ Total time: {time_info['total']}\n"
        if recipe_data.get('servings'):
            message += f"🍽️ Servings: {recipe_data['servings']}\n"
        if job.get("warning"):
            message += f"⚠️ {job['warning']}\n"
        message += f"\n🔗 {job['recipe_url']}"
        await update.message.reply_text(message)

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

    try:
        service = RecipeService(HUGO_SITE_PATH, WEBSITE_URL)
        bot = RecipeTelegramBot(
            token=TELEGRAM_BOT_TOKEN,
            service=service,
            whitelist=TELEGRAM_WHITELIST
        )
    except ValueError as e:
        print(f"❌ Configuration error: {e}")
        return

    print("\n" + "="*60)
    print("TELEGRAM RECIPE BOT")
    print("="*60)
    print(f"Hugo site:     {HUGO_SITE_PATH}")
    print(f"Website URL:   {WEBSITE_URL}")
    print(f"Whitelist:     {len(bot.whitelist)} user(s)" if bot.whitelist else "Whitelist:     none (denying all unless TELEGRAM_ALLOW_ALL=true)")
    print("Status:        Running...")
    print("="*60 + "\n")
    print("Bot is ready! Send Instagram URLs to start processing recipes.")
    if bot.whitelist:
        print(f"Note: Only whitelisted users can use this bot.")
    print("Press Ctrl+C to stop.\n")

    bot.run()


if __name__ == "__main__":
    main()
