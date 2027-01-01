"""
Extract audio from video files and transcribe using the DeepSeek ASR API.
"""
import subprocess
import tempfile
from pathlib import Path
from typing import Optional
import os
import requests
from dotenv import load_dotenv
from config import get_settings
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import logging

# Load environment variables from .env file
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# DeepSeek ASR accepts at most 120 s / 8 MiB per request, so audio is split into chunks
DEEPSEEK_CHUNK_SECONDS = 100


class RetryableASRError(Exception):
    """DeepSeek ASR returned a transient error (429/503/504)."""


class AudioExtractor:
    """Extract and transcribe audio from video files."""

    def __init__(self, api_key: Optional[str] = None):
        """
        Args:
            api_key: DeepSeek API key. If None, DEEPSEEK_API_KEY is used.
        """
        self.settings = get_settings(api_key)

    def extract_audio(self, video_path: str, output_path: Optional[str] = None) -> str:
        """
        Extract audio from video file using ffmpeg.

        Args:
            video_path: Path to the video file
            output_path: Optional output path for audio file. If None, will use video name with .mp3 extension

        Returns:
            Path to the extracted audio file
        """
        video_path = Path(video_path)

        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        # Generate output path if not provided
        if output_path is None:
            output_path = video_path.with_suffix('.mp3')
        else:
            output_path = Path(output_path)

        logger.info(f"Extracting audio from {video_path.name}...")

        try:
            # Use ffmpeg to extract audio
            result = subprocess.run(
                [
                    'ffmpeg',
                    '-i', str(video_path),
                    '-vn',  # No video
                    '-acodec', 'libmp3lame',  # MP3 codec
                    '-ab', '192k',  # Bitrate
                    '-ar', '44100',  # Sample rate
                    '-y',  # Overwrite output file
                    str(output_path)
                ],
                capture_output=True,
                text=True,
                check=True
            )

            logger.info(f"Audio extracted successfully: {output_path}")
            return str(output_path)

        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"Failed to extract audio: {e.stderr}")
        except FileNotFoundError:
            raise RuntimeError(
                "ffmpeg not found. Please install ffmpeg:\n"
                "  macOS: brew install ffmpeg\n"
                "  Ubuntu: sudo apt-get install ffmpeg\n"
                "  Windows: Download from https://ffmpeg.org/"
            )

    def transcribe_audio(self, audio_path: str, language: Optional[str] = None) -> dict:
        """
        Transcribe audio with DeepSeek ASR. The language is auto-detected
        (the `language` argument is accepted for compatibility and ignored).

        Args:
            audio_path: Path to the audio file

        Returns:
            Dictionary with transcription text and metadata
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        logger.info("Transcribing audio using DeepSeek ASR...")
        return self._transcribe_deepseek(audio_path)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((RetryableASRError, requests.ConnectionError, requests.Timeout)),
        before_sleep=lambda retry_state: logger.warning(f"DeepSeek ASR call failed, retrying... (attempt {retry_state.attempt_number})"),
        reraise=True
    )
    def _asr_request(self, wav_path: Path) -> dict:
        """POST one audio chunk to the DeepSeek ASR endpoint."""
        with open(wav_path, 'rb') as f:
            response = requests.post(
                self.settings.asr_url,
                headers={"Authorization": f"Bearer {self.settings.api_key}"},
                files={"file": (wav_path.name, f, "audio/wav")},
                timeout=(10, 300),
            )
        if response.status_code in (429, 503, 504):
            raise RetryableASRError(f"ASR busy/timeout (HTTP {response.status_code})")
        if not response.ok:
            raise RuntimeError(f"DeepSeek ASR failed (HTTP {response.status_code}): {response.text[:200]}")
        return response.json()

    def _transcribe_deepseek(self, audio_path: Path) -> dict:
        """
        Transcribe with DeepSeek ASR: convert to 16 kHz mono 16-bit WAV, split into
        chunks under the 120 s limit, transcribe each and join the text.
        """
        with tempfile.TemporaryDirectory() as tmp:
            try:
                subprocess.run(
                    [
                        'ffmpeg', '-i', str(audio_path),
                        '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le',
                        '-f', 'segment', '-segment_time', str(DEEPSEEK_CHUNK_SECONDS),
                        '-reset_timestamps', '1', '-y',
                        str(Path(tmp) / 'chunk_%03d.wav'),
                    ],
                    capture_output=True, text=True, check=True
                )
            except subprocess.CalledProcessError as e:
                raise RuntimeError(f"Failed to convert audio for transcription: {e.stderr[-300:]}")

            chunks = sorted(Path(tmp).glob('chunk_*.wav'))
            if not chunks:
                raise RuntimeError("No audio found to transcribe")

            texts, duration_ms = [], 0
            for chunk in chunks:
                data = self._asr_request(chunk)
                if data.get("text"):
                    texts.append(data["text"].strip())
                duration_ms += data.get("duration_ms", 0)

        text = " ".join(texts).strip()
        if not text:
            raise RuntimeError("Transcription API returned empty or invalid transcription")

        logger.info(f"Transcription complete: {len(text)} characters from {len(chunks)} chunk(s)")
        return {
            "text": text,
            "language": "unknown",  # DeepSeek ASR auto-detects and doesn't report it
            "duration": duration_ms / 1000,
            "segments": [],
        }

    def extract_and_transcribe(
        self,
        video_path: str,
        audio_output_path: Optional[str] = None,
        language: Optional[str] = None,
        keep_audio: bool = False
    ) -> dict:
        """
        Extract audio from video and transcribe it.

        Args:
            video_path: Path to the video file
            audio_output_path: Optional output path for audio file
            language: Language code for transcription
            keep_audio: Whether to keep the extracted audio file after transcription

        Returns:
            Dictionary with transcription results
        """
        # Extract audio
        audio_path = self.extract_audio(video_path, audio_output_path)

        try:
            # Transcribe
            result = self.transcribe_audio(audio_path, language)
            result['audio_path'] = audio_path

            return result

        finally:
            # Clean up audio file if requested
            if not keep_audio and audio_output_path is None:
                try:
                    Path(audio_path).unlink()
                    logger.info(f"Cleaned up temporary audio file: {audio_path}")
                except Exception as e:
                    logger.warning(f"Failed to delete audio file: {e}")


def main():
    """Test the audio extractor."""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python audio_extractor.py <video_file> [--keep-audio]")
        print("\nExample:")
        print("  python audio_extractor.py video.mp4")
        print("  python audio_extractor.py video.mp4 --keep-audio")
        sys.exit(1)

    video_file = sys.argv[1]
    keep_audio = "--keep-audio" in sys.argv

    try:
        extractor = AudioExtractor()
        result = extractor.extract_and_transcribe(
            video_file,
            keep_audio=keep_audio
        )

        print("\n" + "="*50)
        print("TRANSCRIPTION RESULT")
        print("="*50)
        print(f"Language: {result['language']}")
        print(f"Duration: {result['duration']:.2f} seconds")
        print(f"\nTranscript:\n{result['text']}")
        print("="*50)

    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
