"""
DeepSeek configuration for recipe parsing (chat API) and transcription (ASR API).
"""
import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-flash"  # served by DeepSeek-V4.1-Flash-1214
DEEPSEEK_ASR_URL = "https://api.deepseek.com/v1/tools/asr"


@dataclass(frozen=True)
class DeepSeekSettings:
    api_key: str
    base_url: str
    model: str
    asr_url: str


def get_settings(api_key: Optional[str] = None) -> DeepSeekSettings:
    """Resolve DeepSeek settings from the environment (DEEPSEEK_API_KEY is required)."""
    key = api_key or os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise ValueError("DEEPSEEK_API_KEY not set. Get a key at https://platform.deepseek.com/api_keys")
    return DeepSeekSettings(
        api_key=key,
        base_url=os.getenv("DEEPSEEK_BASE_URL") or DEEPSEEK_BASE_URL,
        model=os.getenv("DEEPSEEK_MODEL") or DEEPSEEK_MODEL,
        asr_url=os.getenv("DEEPSEEK_ASR_URL") or DEEPSEEK_ASR_URL,
    )
