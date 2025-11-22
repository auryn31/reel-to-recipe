#!/usr/bin/env python3
"""
FastAPI server to host Hugo site and Telegram bot for Instagram recipe processing.
"""
import os
import subprocess
from pathlib import Path
from dotenv import load_dotenv
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import jwt

from fastapi import FastAPI, HTTPException, Request, Response, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Load environment variables
load_dotenv()

# Configure logging with rotation
from logging.handlers import TimedRotatingFileHandler

# Create logs directory if it doesn't exist
Path("./logs").mkdir(exist_ok=True)

# Configure root logger with time-based rotation (daily, max 1 day retention)
file_handler = TimedRotatingFileHandler(
    './logs/server.log',
    when='midnight',  # Rotate at midnight
    interval=1,  # Every 1 day
    backupCount=0,  # No backups, only keep current day
    encoding='utf-8'
)
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
))

# Console handler for terminal output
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
HUGO_SITE_PATH = Path("./frontend")
HUGO_PUBLIC_PATH = HUGO_SITE_PATH / "public"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_WHITELIST = os.getenv("TELEGRAM_WHITELIST", "")
WEBSITE_URL = os.getenv("WEBSITE_URL", "http://localhost:8000")
WEBSITE_PASSWORD = os.getenv("WEBSITE_PASSWORD", "")  # Optional password protection
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")  # development or production

# Generate a secret key for JWT signing
SECRET_KEY = os.getenv("SECRET_KEY", secrets.token_hex(32))
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_DAYS = 30

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

# Global variable for telegram bot
telegram_bot_app = None


def create_jwt_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(days=JWT_EXPIRY_DAYS)

    to_encode.update({"exp": expire, "iat": datetime.utcnow()})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt


def verify_jwt_token(token: str) -> dict | None:
    """Verify and decode a JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Lifespan event handler for startup and shutdown."""
    # Startup
    global telegram_bot_app

    logger.info("Starting Instagram Recipe Processor server...")

    # Check if Hugo is installed
    try:
        result = subprocess.run(
            ["hugo", "version"],
            capture_output=True,
            text=True
        )
        logger.info(f"Hugo version: {result.stdout.strip()}")
    except FileNotFoundError:
        logger.warning("Hugo not found! Please install Hugo to build the site.")

    # Check if OpenAI API key is set
    if not OPENAI_API_KEY:
        logger.warning("OPENAI_API_KEY not set! Recipe processing will fail.")

    # Build Hugo site initially
    if HUGO_SITE_PATH.exists():
        build_hugo()
    else:
        logger.warning(f"Hugo site not found at {HUGO_SITE_PATH}")

    # Start Telegram bot if token is provided
    if TELEGRAM_BOT_TOKEN and OPENAI_API_KEY:
        try:
            from telegram_bot import RecipeTelegramBot
            logger.info("Starting Telegram bot...")

            bot = RecipeTelegramBot(
                token=TELEGRAM_BOT_TOKEN,
                openai_api_key=OPENAI_API_KEY,
                hugo_site_path=str(HUGO_SITE_PATH),
                website_url=WEBSITE_URL,
                whitelist=TELEGRAM_WHITELIST
            )

            telegram_bot_app = await bot.run_async()
            logger.info("✓ Telegram bot started successfully!")
        except Exception as e:
            logger.error(f"Failed to start Telegram bot: {e}")
            logger.warning("Server will continue without Telegram bot")
    else:
        logger.info("TELEGRAM_BOT_TOKEN not set - Telegram bot disabled")

    logger.info("Server started successfully!")

    yield

    # Shutdown
    logger.info("Shutting down server...")

    # Stop Telegram bot
    if telegram_bot_app:
        try:
            await telegram_bot_app.updater.stop()
            await telegram_bot_app.stop()
            await telegram_bot_app.shutdown()
            logger.info("✓ Telegram bot stopped")
        except Exception as e:
            logger.error(f"Error stopping Telegram bot: {e}")

    logger.info("Server shutdown complete")


# Initialize FastAPI app with lifespan
app = FastAPI(
    title="Instagram Recipe Site",
    description="Hugo recipe site with Telegram bot integration",
    version="1.0.0",
    lifespan=lifespan
)

# Add rate limiter to app
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


class PasswordProtectionMiddleware(BaseHTTPMiddleware):
    """Middleware to protect the site with JWT-based password authentication with sliding expiration."""

    async def dispatch(self, request: Request, call_next):
        # Skip password protection if no password is set
        if not WEBSITE_PASSWORD:
            return await call_next(request)

        # Allow login page and health check without authentication
        if request.url.path in ["/login", "/api/health"]:
            return await call_next(request)

        # Check for valid JWT token in cookies
        session_token = request.cookies.get("session_token")

        if session_token:
            payload = verify_jwt_token(session_token)
            if payload and payload.get("authenticated"):
                # Valid JWT token, process request
                response = await call_next(request)

                # Refresh the token with new expiration (sliding window)
                # This extends the session by 30 days from now
                new_token = create_jwt_token({"authenticated": True})
                response.set_cookie(
                    key="session_token",
                    value=new_token,
                    max_age=JWT_EXPIRY_DAYS * 24 * 60 * 60,  # 30 days
                    httponly=True,
                    samesite="lax",
                    secure=ENVIRONMENT == "production"  # Auto-detect based on environment
                )

                return response

        # No valid session, redirect to login
        if request.url.path.startswith("/api/"):
            # For API requests, return 401
            return Response(content="Unauthorized", status_code=401)
        else:
            # For page requests, redirect to login
            return RedirectResponse(url="/login", status_code=303)


class CacheControlMiddleware(BaseHTTPMiddleware):
    """Middleware to add cache-control headers to static files."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        # Add cache headers for static assets (images, CSS, JS)
        path = request.url.path
        if path.startswith('/images/') or path.endswith(('.css', '.js', '.woff', '.woff2', '.webp', '.jpg', '.jpeg', '.png', '.gif', '.svg')):
            # Images and static assets - cache for 1 year (immutable)
            # Since we use unique filenames (recipe_id.webp), safe to cache forever
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        elif path.endswith('.html') or path == '/':
            # HTML pages - cache but revalidate
            response.headers['Cache-Control'] = 'public, max-age=3600, must-revalidate'

        return response


def build_hugo(clean: bool = False):
    """
    Build the Hugo site.

    Args:
        clean: If True, delete old generated files before rebuilding
    """
    try:
        # Clean old generated files if requested
        if clean:
            logger.info("Cleaning old Hugo generated files...")
            public_dir = HUGO_SITE_PATH / "public"
            resources_dir = HUGO_SITE_PATH / "resources" / "_gen"

            # Remove public directory contents
            if public_dir.exists():
                import shutil
                shutil.rmtree(public_dir)
                public_dir.mkdir(parents=True, exist_ok=True)

            # Remove Hugo resource cache
            if resources_dir.exists():
                import shutil
                shutil.rmtree(resources_dir)

        logger.info(f"Building Hugo site with baseURL: {WEBSITE_URL}")

        # Build Hugo command with baseURL from environment
        hugo_cmd = ["hugo", "--gc", "--minify", "--baseURL", WEBSITE_URL]

        result = subprocess.run(
            hugo_cmd,
            cwd=str(HUGO_SITE_PATH),
            capture_output=True,
            text=True,
            timeout=30
        )

        if result.returncode == 0:
            logger.info("✓ Hugo site built successfully")
            return True
        else:
            logger.error(f"Hugo build failed: {result.stderr}")
            return False

    except subprocess.TimeoutExpired:
        logger.error("Hugo build timed out")
        return False
    except FileNotFoundError:
        logger.error("Hugo command not found. Is Hugo installed?")
        return False
    except Exception as e:
        logger.error(f"Error building Hugo site: {e}")
        return False


@app.get("/login")
async def login_page(request: Request):
    """Serve the login page."""
    # If already logged in, redirect to home
    session_token = request.cookies.get("session_token")
    if session_token:
        payload = verify_jwt_token(session_token)
        if payload and payload.get("authenticated"):
            return RedirectResponse(url="/", status_code=303)

    # Serve Hugo-generated login page
    login_path = HUGO_PUBLIC_PATH / "login" / "index.html"
    if login_path.exists():
        return FileResponse(login_path)
    else:
        raise HTTPException(
            status_code=503,
            detail="Login page not built yet. Please build the Hugo site first."
        )


@app.post("/login")
@limiter.limit("5/minute")  # Maximum 5 login attempts per minute per IP
async def login(request: Request, password: str = Form(...)):
    """Handle login form submission with JWT authentication."""
    if password == WEBSITE_PASSWORD:
        # Create JWT token with authentication claim
        token_data = {"authenticated": True}
        jwt_token = create_jwt_token(token_data)

        # Set cookie with JWT token (expires in 30 days)
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(
            key="session_token",
            value=jwt_token,
            max_age=JWT_EXPIRY_DAYS * 24 * 60 * 60,  # 30 days
            httponly=True,
            samesite="lax",
            secure=ENVIRONMENT == "production"  # Auto-detect based on environment
        )
        return response
    else:
        # Invalid password, redirect back to login with error
        return RedirectResponse(url="/login?error=1", status_code=303)


@app.get("/logout")
async def logout():
    """Handle logout by clearing the JWT cookie."""
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("session_token")
    return response


@app.get("/")
async def read_root():
    """Serve the Hugo site homepage."""
    index_path = HUGO_PUBLIC_PATH / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    else:
        raise HTTPException(
            status_code=503,
            detail="Hugo site not built yet. Please build the site first."
        )


@app.post("/api/rebuild")
async def rebuild_site(clean: bool = False):
    """
    Manually trigger a Hugo rebuild.

    Args:
        clean: If True, remove old generated files before rebuilding.
               This ensures deleted recipes don't remain on the site.
               Default is False to avoid "[Errno 16] Device or resource busy" error
               when server is serving files from the public directory.
    """
    success = build_hugo(clean=clean)

    if success:
        return {
            "success": True,
            "message": "Hugo site rebuilt successfully",
            "clean_rebuild": clean
        }
    else:
        raise HTTPException(
            status_code=500,
            detail="Failed to rebuild Hugo site"
        )


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    hugo_available = HUGO_PUBLIC_PATH.exists()

    return {
        "status": "healthy",
        "hugo_site_built": hugo_available,
        "openai_configured": bool(OPENAI_API_KEY),
        "telegram_bot_enabled": bool(TELEGRAM_BOT_TOKEN),
        "telegram_bot_running": telegram_bot_app is not None
    }


# Add password protection middleware if password is set
if WEBSITE_PASSWORD:
    app.add_middleware(PasswordProtectionMiddleware)
    logger.info("Password protection enabled")

# Add cache control middleware for static files
app.add_middleware(CacheControlMiddleware)
logger.info("Cache control middleware enabled (1 year cache for images)")

# Mount static files (Hugo public directory)
# This must be last to avoid overriding API routes
if HUGO_PUBLIC_PATH.exists():
    app.mount("/", StaticFiles(directory=str(HUGO_PUBLIC_PATH), html=True), name="static")
else:
    logger.warning(f"Hugo public directory not found: {HUGO_PUBLIC_PATH}")


def main():
    """Run the server."""
    import uvicorn

    print("\n" + "="*60)
    print("INSTAGRAM RECIPE SITE SERVER")
    print("="*60)
    print(f"Hugo site:     {HUGO_SITE_PATH}")
    print(f"Public dir:    {HUGO_PUBLIC_PATH}")
    print(f"Server:        http://localhost:8000")
    print(f"Telegram bot:  {'Enabled' if TELEGRAM_BOT_TOKEN else 'Disabled'}")
    print("="*60 + "\n")

    if TELEGRAM_BOT_TOKEN:
        print("📱 Telegram bot will start automatically")
        print("   Send Instagram URLs to your bot to process recipes!")
        print("   Videos will be saved to: ./tmp/\n")
    else:
        print("⚠️  No Telegram bot token configured")
        print("   Set TELEGRAM_BOT_TOKEN in .env to enable recipe processing\n")

    # Enable reload only in development
    is_development = ENVIRONMENT == "development"

    if is_development:
        print("🔧 Running in DEVELOPMENT mode (auto-reload enabled)")
    else:
        print("🚀 Running in PRODUCTION mode (single worker for Telegram bot compatibility)")

    # Configure uvicorn
    # Note: Using single worker because Telegram bot can only have one active connection
    uvicorn_config = {
        "app": "server:app",
        "host": "0.0.0.0",
        "port": 8000,
        "log_level": "info"
    }

    if is_development:
        uvicorn_config["reload"] = True

    uvicorn.run(**uvicorn_config)


if __name__ == "__main__":
    main()
