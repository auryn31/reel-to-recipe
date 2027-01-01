#!/usr/bin/env python3
"""
FastAPI server to host Hugo site and Telegram bot for Instagram recipe processing.
"""
import os
import hmac
import subprocess
from pathlib import Path
from dotenv import load_dotenv
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import jwt

from fastapi import FastAPI, HTTPException, Request, Response, Form
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from instagram_downloader import InstagramDownloader
from recipe_service import RecipeService, QueueFullError
from site_builder import build_hugo as run_hugo_build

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
HUGO_SITE_PATH = Path(os.getenv("HUGO_SITE_PATH", "./frontend"))
HUGO_PUBLIC_PATH = HUGO_SITE_PATH / "public"
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_WHITELIST = os.getenv("TELEGRAM_WHITELIST", "")
WEBSITE_URL = os.getenv("WEBSITE_URL", "http://localhost:8000")
WEBSITE_PASSWORD = os.getenv("WEBSITE_PASSWORD", "")  # Optional password protection
API_TOKEN = os.getenv("API_TOKEN", "")  # Bearer token for /api/recipes (iOS Shortcut)
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")  # development or production

# Secret used to sign session JWTs. It must be stable across restarts in production,
# otherwise every deploy logs everyone out.
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if ENVIRONMENT == "production" and WEBSITE_PASSWORD:
        raise RuntimeError("SECRET_KEY must be set in production when WEBSITE_PASSWORD is enabled")
    SECRET_KEY = secrets.token_hex(32)
    logger.warning("SECRET_KEY not set - using a random key; sessions reset on restart")
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_DAYS = 30

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

# Global variable for telegram bot
telegram_bot_app = None

# Recipe processing service (None if the LLM is not configured)
recipe_service: RecipeService | None = None


def secure_equals(a: str, b: str) -> bool:
    """Constant-time string comparison."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def has_valid_bearer_token(request: Request) -> bool:
    """True if the request carries the configured API token."""
    if not API_TOKEN:
        return False
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return scheme.lower() == "bearer" and bool(token) and secure_equals(token.strip(), API_TOKEN)


def has_valid_session(request: Request) -> bool:
    """True if the request carries a valid session cookie."""
    token = request.cookies.get("session_token")
    payload = verify_jwt_token(token) if token else None
    return bool(payload and payload.get("authenticated"))


def require_api_auth(request: Request):
    """Gate for state-changing / paid API endpoints; they are never open to the public."""
    if not API_TOKEN and not WEBSITE_PASSWORD:
        raise HTTPException(
            status_code=503,
            detail="API disabled: set API_TOKEN (and/or WEBSITE_PASSWORD) to enable it.",
        )
    if has_valid_bearer_token(request):
        return
    if WEBSITE_PASSWORD and has_valid_session(request):
        return
    raise HTTPException(status_code=401, detail="Unauthorized")


def create_jwt_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(days=JWT_EXPIRY_DAYS)

    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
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

    # Recipe processing service (used by the API and the Telegram bot)
    global recipe_service
    try:
        recipe_service = RecipeService(str(HUGO_SITE_PATH), WEBSITE_URL)
    except Exception as e:
        recipe_service = None
        logger.warning(f"Recipe processing disabled: {e}")
    if not API_TOKEN and not WEBSITE_PASSWORD:
        logger.warning("Neither API_TOKEN nor WEBSITE_PASSWORD set - POST /api/recipes and /api/rebuild are disabled")

    # Build Hugo site initially
    if HUGO_SITE_PATH.exists():
        build_hugo()
    else:
        logger.warning(f"Hugo site not found at {HUGO_SITE_PATH}")

    # Start Telegram bot if token is provided
    if TELEGRAM_BOT_TOKEN and recipe_service:
        try:
            from telegram_bot import RecipeTelegramBot
            logger.info("Starting Telegram bot...")

            bot = RecipeTelegramBot(
                token=TELEGRAM_BOT_TOKEN,
                service=recipe_service,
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

        # API clients (e.g. the iOS Shortcut) authenticate with a bearer token
        if request.url.path.startswith("/api/") and has_valid_bearer_token(request):
            return await call_next(request)

        if has_valid_session(request):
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
                secure=ENVIRONMENT == "production"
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
        # Password-protected content must not be stored by shared caches/proxies
        visibility = 'private' if WEBSITE_PASSWORD else 'public'
        if path.startswith('/images/') or path.endswith(('.css', '.js', '.woff', '.woff2', '.webp', '.jpg', '.jpeg', '.png', '.gif', '.svg')):
            # Images and static assets - cache for 1 year (immutable)
            # Since we use unique filenames (recipe_id.webp), safe to cache forever
            response.headers['Cache-Control'] = f'{visibility}, max-age=31536000, immutable'
        elif path.endswith('.html') or path == '/':
            # HTML pages - cache but revalidate
            response.headers['Cache-Control'] = f'{visibility}, max-age=3600, must-revalidate'

        return response


def build_hugo(clean: bool = False) -> bool:
    """Build the Hugo site (see site_builder.build_hugo)."""
    logger.info(f"Building Hugo site with baseURL: {WEBSITE_URL}")
    return run_hugo_build(HUGO_SITE_PATH, WEBSITE_URL, clean=clean)


@app.get("/login")
async def login_page(request: Request):
    """Serve the login page."""
    # If already logged in, redirect to home
    if has_valid_session(request):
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
    if WEBSITE_PASSWORD and secure_equals(password, WEBSITE_PASSWORD):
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
@limiter.limit("5/minute")
async def rebuild_site(request: Request, clean: bool = False):
    """
    Manually trigger a Hugo rebuild (requires authentication).

    Args:
        clean: If True, remove old generated files before rebuilding.
               This ensures deleted recipes don't remain on the site.
               Default is False to avoid "[Errno 16] Device or resource busy" error
               when server is serving files from the public directory.
    """
    require_api_auth(request)
    success = await run_in_threadpool(build_hugo, clean)

    if success:
        return {
            "success": True,
            "message": "Hugo site rebuilt successfully",
            "clean_rebuild": clean
        }
    raise HTTPException(status_code=500, detail="Failed to rebuild Hugo site")


async def read_submitted_url(request: Request) -> str:
    """Pull the shared text/URL out of a JSON or form body (iOS Shortcut friendly)."""
    content_type = request.headers.get("content-type", "")
    try:
        if "application/json" in content_type:
            body = await request.json()
            if isinstance(body, str):
                return body
            if isinstance(body, dict):
                value = body.get("url") or body.get("text") or ""
                return value if isinstance(value, str) else ""
            return ""
        if "form" in content_type:
            form = await request.form()
            value = form.get("url") or form.get("text") or ""
            return value if isinstance(value, str) else ""
        return (await request.body()).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def public_job(job: dict) -> dict:
    return {
        "job_id": job["id"],
        "status": job["status"],
        "step": job["step"],
        "title": job["title"],
        "recipe_url": job["recipe_url"],
        "error": job["error"],
        "warning": job["warning"],
        "status_url": f"/api/recipes/{job['id']}",
    }


@app.post("/api/recipes", status_code=202)
@limiter.limit("10/minute")
async def submit_recipe(request: Request):
    """
    Queue an Instagram reel for processing.

    Accepts JSON ({"url": "..."}), a form field `url`/`text`, or a raw text body, so the
    iOS share sheet can send the shared link as-is. Returns 202 with a job to poll.
    """
    require_api_auth(request)

    if recipe_service is None:
        raise HTTPException(status_code=503, detail="Recipe processing is not configured on the server")

    url = InstagramDownloader.extract_instagram_url(await read_submitted_url(request))
    if not url:
        raise HTTPException(status_code=400, detail="No valid Instagram post/reel link found")

    try:
        job = recipe_service.submit(url)
    except QueueFullError as e:
        raise HTTPException(status_code=429, detail=str(e))

    return JSONResponse(public_job(job), status_code=202)


@app.get("/api/recipes/{job_id}")
async def get_recipe_job(request: Request, job_id: str):
    """Poll the status of a queued recipe."""
    require_api_auth(request)
    job = recipe_service.get(job_id) if recipe_service else None
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return public_job(job)


@app.get("/api/health")
async def health_check():
    """Public health check endpoint (deliberately minimal)."""
    return {
        "status": "healthy",
        "hugo_site_built": HUGO_PUBLIC_PATH.exists(),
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
    print(f"Share API:     {'Enabled' if (API_TOKEN or WEBSITE_PASSWORD) else 'Disabled (set API_TOKEN)'}")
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
    # Auto-reload is opt-in: inside containers the file watcher can loop on its own writes
    use_reload = is_development and os.getenv("RELOAD", "").lower() in ("1", "true", "yes")

    if is_development:
        print(f"🔧 Running in DEVELOPMENT mode (auto-reload {'enabled' if use_reload else 'disabled; set RELOAD=true'})")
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

    if use_reload:
        uvicorn_config["reload"] = True

    uvicorn.run(**uvicorn_config)


if __name__ == "__main__":
    main()
