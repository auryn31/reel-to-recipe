# Telegram Bot Whitelist Setup Guide

This guide will help you set up the Telegram bot with whitelist protection so only you (or specific users) can use it.

## Why Use a Whitelist?

The Telegram bot uses your OpenAI API credits to process recipes. Without a whitelist, anyone who finds your bot could use it and consume your API credits. The whitelist ensures only authorized users can access the bot.

## Step-by-Step Setup

### Step 1: Create Your Telegram Bot

1. Open Telegram and search for [@BotFather](https://t.me/botfather)
2. Send the command: `/newbot`
3. Follow the prompts:
   - Choose a name for your bot (e.g., "My Recipe Bot")
   - Choose a username (must end in 'bot', e.g., "my_recipe_bot")
4. **Save the bot token** - it looks like: `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`

### Step 2: Get Your Telegram User ID

You have two options:

#### Option A: Use @userinfobot (Easiest)

1. Open Telegram and search for [@userinfobot](https://t.me/userinfobot)
2. Start a chat with the bot
3. Send any message (e.g., "hi")
4. The bot will reply with your user information
5. **Copy your User ID** - it's a number like `123456789`

#### Option B: Use /myid Command (After Setup)

1. Temporarily start your bot without whitelist
2. Send `/myid` to your bot
3. It will show your user ID
4. Add the ID to whitelist and restart

### Step 3: Configure Your .env File

Edit your `.env` file and add:

```bash
# Your bot token from BotFather
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz

# Your user ID (replace with your actual ID)
TELEGRAM_WHITELIST=123456789
```

**For multiple users:**
```bash
TELEGRAM_WHITELIST=123456789,987654321,555555555
```

### Step 4: Start the Server

```bash
python server.py
```

You should see output like:
```
Whitelist enabled with 1 user(s)
✓ Telegram bot started successfully!
```

### Step 5: Test Your Bot

1. Open Telegram and search for your bot (the username you created)
2. Start a chat and send: `/start`
3. You should see the welcome message
4. Send an Instagram recipe URL to test

## Adding More Users

To allow additional people to use your bot:

1. Ask them to get their Telegram user ID using @userinfobot
2. Add their ID to your `.env` file (comma-separated):
   ```bash
   TELEGRAM_WHITELIST=your-id,their-id,another-id
   ```
3. Restart the server

## Removing the Whitelist (Not Recommended)

To allow anyone to use your bot (uses your API credits):

```bash
TELEGRAM_WHITELIST=
```

Leave it empty or comment it out.

## Troubleshooting

### "Access Denied" Message

If you see "🚫 Access Denied", it means:
- Your user ID is not in the whitelist
- Check that your ID matches exactly
- No spaces in the whitelist
- Restart the server after changing .env

### Bot Not Responding

- Check that `TELEGRAM_BOT_TOKEN` is set correctly
- Make sure the server is running
- Check server logs for errors

### How to Find User IDs of Others

If someone else wants to use your bot:
1. They use @userinfobot to get their ID
2. They send you their ID
3. You add it to `TELEGRAM_WHITELIST`
4. Restart server

## Security Best Practices

1. ✅ **Always use a whitelist** - Protects your API credits
2. ✅ **Keep your bot token secret** - Don't share it publicly
3. ✅ **Only add trusted users** - Each user can consume your API credits
4. ✅ **Monitor usage** - Check OpenAI usage dashboard regularly
5. ✅ **Use .env file** - Never commit tokens to git (already in .gitignore)

## Example Configuration

Your `.env` file should look like this:

```bash
# OpenAI API
OPENAI_API_KEY=sk-proj-abc123xyz...

# Telegram Bot
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_WHITELIST=123456789

# Server Settings
WEBSITE_URL=http://localhost:8080
HUGO_SITE_PATH=./hugo-site/recipe-website
```

## Bot Commands Reference

Once whitelisted, users can use:

- `/start` - Show welcome message and instructions
- `/help` - Show help
- `/myid` - Show user ID and whitelist status
- Send Instagram URL - Process recipe

## Need Help?

If you encounter issues:
1. Check the server logs for error messages
2. Verify your user ID is correct
3. Ensure .env file is formatted correctly (no extra spaces)
4. Try restarting the server

Happy cooking! 👨‍🍳
