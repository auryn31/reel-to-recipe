"""
Background recipe processing service shared by the REST API (iOS Shortcut) and the Telegram bot.

Recipes are processed one at a time on a single worker thread: the pipeline is slow,
uses paid APIs, and writes to shared Hugo directories.
"""
import logging
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from instagram_downloader import InstagramDownloader
from recipe_workflow import RecipeWorkflow
from site_builder import build_hugo

logger = logging.getLogger(__name__)

MAX_PENDING_JOBS = 10
MAX_JOB_HISTORY = 100


class QueueFullError(Exception):
    """Too many recipes are already waiting to be processed."""


class RecipeService:
    def __init__(self, hugo_site_path: str, website_url: str, output_dir: str = "./tmp"):
        self.hugo_site_path = Path(hugo_site_path)
        self.website_url = website_url.rstrip("/")
        self.output_dir = output_dir
        self.workflow = RecipeWorkflow(hugo_site_path=str(hugo_site_path))
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recipe")
        self._lock = threading.Lock()
        self._jobs: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

    def recipe_url(self, slug: str) -> str:
        return f"{self.website_url}/recipes/{slug}/"

    def submit(self, url: str, on_done: Optional[Callable[[Dict[str, Any]], None]] = None) -> Dict[str, Any]:
        """
        Queue a recipe for processing.

        `url` must already be a normalised Instagram URL. If the same URL is already
        queued or running, that job is returned instead of starting a duplicate.
        """
        with self._lock:
            active = [j for j in self._jobs.values() if j["status"] in ("queued", "running")]
            for job in active:
                if job["url"] == url:
                    return dict(job)
            if len(active) >= MAX_PENDING_JOBS:
                raise QueueFullError("Too many recipes are being processed, try again later")

            job = {
                "id": uuid.uuid4().hex,
                "url": url,
                "status": "queued",
                "step": "Queued",
                "created_at": time.time(),
                "title": None,
                "recipe_url": None,
                "error": None,
                "warning": None,
            }
            self._jobs[job["id"]] = job
            while len(self._jobs) > MAX_JOB_HISTORY:
                oldest_id, oldest = next(iter(self._jobs.items()))
                if oldest["status"] in ("queued", "running"):
                    break
                self._jobs.pop(oldest_id)
            snapshot = dict(job)

        self._executor.submit(self._run, job["id"], on_done)
        return snapshot

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def _update(self, job_id: str, **fields):
        with self._lock:
            self._jobs[job_id].update(fields)

    def _run(self, job_id: str, on_done: Optional[Callable[[Dict[str, Any]], None]]):
        job = self.get(job_id)
        self._update(job_id, status="running", step="Starting")
        try:
            result = self.workflow.process_recipe(
                job["url"],
                output_dir=self.output_dir,
                progress=lambda step: self._update(job_id, step=step),
            )
            self._update(job_id, step="Rebuilding website")
            warning = None
            if not build_hugo(self.hugo_site_path, self.website_url):
                warning = "Recipe saved but the website rebuild failed"

            self._update(
                job_id,
                status="done",
                step="Done",
                title=result["recipe_data"].get("title"),
                recipe_url=self.recipe_url(result["slug"]),
                warning=warning,
                recipe_data=result["recipe_data"],
            )
            logger.info(f"Processed recipe: {result['recipe_data'].get('title')}")
        except ValueError as e:
            logger.warning(f"Rejected recipe request {job['url']}: {e}")
            self._update(job_id, status="failed", step="Failed", error=str(e))
        except Exception:
            logger.exception(f"Failed to process {job['url']}")
            self._update(
                job_id,
                status="failed",
                step="Failed",
                error="Processing failed. Check the server logs for details.",
            )

        if on_done:
            try:
                on_done(self.get(job_id))
            except Exception:
                logger.exception("Job completion callback failed")


def extract_url(text: str) -> Optional[str]:
    """Convenience wrapper: first valid Instagram URL in text, normalised."""
    return InstagramDownloader.extract_instagram_url(text)
