"""
Extract audio from video files and transcribe using OpenAI Whisper API.
"""
import subprocess
from pathlib import Path
from typing import Optional
import os
import openai
from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import logging

# Load environment variables from .env file
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)


class AudioExtractor:
    """Extract and transcribe audio from video files."""

    def __init__(self, openai_api_key: Optional[str] = None):
        """
        Initialize the AudioExtractor.

        Args:
            openai_api_key: OpenAI API key. If None, will try to get from environment.
        """
        self.api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError(
                "OpenAI API key not provided. "
                "Set OPENAI_API_KEY environment variable or pass it to the constructor."
            )

        openai.api_key = self.api_key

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

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((openai.APIError, openai.APIConnectionError, openai.RateLimitError)),
        before_sleep=lambda retry_state: logger.warning(f"Whisper API call failed, retrying... (attempt {retry_state.attempt_number})")
    )
    def transcribe_audio(self, audio_path: str, language: str = "en") -> dict:
        """
        Transcribe audio using OpenAI Whisper API.

        Args:
            audio_path: Path to the audio file
            language: Language code (default: "en" for English)

        Returns:
            Dictionary with transcription text and metadata
        """
        audio_path = Path(audio_path)

        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        logger.info(f"Transcribing audio using OpenAI Whisper API...")

        try:
            with open(audio_path, 'rb') as audio_file:
                transcript = openai.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language=language,
                    response_format="verbose_json"
                )

            # Validate transcript response
            if not hasattr(transcript, 'text') or not transcript.text:
                raise RuntimeError("Whisper API returned empty or invalid transcription")

            result = {
                "text": transcript.text,
                "language": getattr(transcript, 'language', 'unknown'),
                "duration": getattr(transcript, 'duration', 0),
                "segments": getattr(transcript, 'segments', [])
            }

            logger.info(f"Transcription complete: {len(result['text'])} characters")
            return result

        except Exception as e:
            raise RuntimeError(f"Failed to transcribe audio: {str(e)}")

    def extract_and_transcribe(
        self,
        video_path: str,
        audio_output_path: Optional[str] = None,
        language: str = "en",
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
