"""
Hugo site build helper shared by the server and the Telegram bot.
"""
import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Hugo builds must not overlap (they write to the same public/ directory)
_build_lock = threading.Lock()


def build_hugo(site_path: Path, base_url: Optional[str] = None, clean: bool = False) -> bool:
    """
    Build the Hugo site.

    Args:
        site_path: Hugo site root
        base_url: baseURL passed to Hugo (defaults to hugo.toml's value)
        clean: Remove generated output first so deleted recipes disappear

    Returns:
        True if the build succeeded
    """
    site_path = Path(site_path)
    with _build_lock:
        try:
            if clean:
                logger.info("Cleaning old Hugo generated files...")
                public_dir = site_path / "public"
                if public_dir.exists():
                    shutil.rmtree(public_dir)
                    public_dir.mkdir(parents=True, exist_ok=True)
                resources_dir = site_path / "resources" / "_gen"
                if resources_dir.exists():
                    shutil.rmtree(resources_dir)

            cmd = ["hugo", "--gc", "--minify"]
            if base_url:
                cmd += ["--baseURL", base_url]

            result = subprocess.run(
                cmd, cwd=str(site_path), capture_output=True, text=True, timeout=60
            )
            if result.returncode == 0:
                logger.info("Hugo site built successfully")
                return True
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


def default_site_path() -> Path:
    return Path(os.getenv("HUGO_SITE_PATH", "./frontend"))
