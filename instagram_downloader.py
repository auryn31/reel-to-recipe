import re
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any


class InstagramDownloader:
    """Download Instagram reels and their metadata using yt-dlp."""

    def __init__(self):
        # Check if yt-dlp is available
        try:
            result = subprocess.run(['yt-dlp', '--version'],
                                  capture_output=True,
                                  text=True,
                                  check=True)
            self.yt_dlp_version = result.stdout.strip()
        except (subprocess.CalledProcessError, FileNotFoundError):
            raise RuntimeError(
                "yt-dlp is not installed or not found in PATH. "
                "Please install it: pip install yt-dlp"
            )

    @staticmethod
    def get_timed_filename(prefix: str, extension: str) -> str:
        """Generate a timestamped filename."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}.{extension}"

    @staticmethod
    def is_valid_instagram_url(post_url: str) -> tuple[bool, str]:
        """Validate Instagram URL format."""
        if not post_url:
            return False, "Instagram URL was not provided"

        if "instagram.com/" not in post_url:
            return False, "Invalid URL does not contain Instagram domain"

        if not post_url.startswith("https://"):
            return False, 'Invalid URL it should start with "https://www.instagram.com..."'

        post_regex = r"^https://(?:www\.)?instagram\.com/p/([a-zA-Z0-9_-]+)/?"
        reel_regex = r"^https://(?:www\.)?instagram\.com/reels?/([a-zA-Z0-9_-]+)/?"
        share_regex = r"^https://(?:www\.)?instagram\.com/share/([a-zA-Z0-9_-]+)/?"

        if not (re.match(post_regex, post_url) or
                re.match(reel_regex, post_url) or
                re.match(share_regex, post_url)):
            return False, "URL does not match Instagram post, reel, or share format"

        return True, ""

    def get_post_id_from_url(self, post_url: str) -> str:
        """Extract post/reel ID from Instagram URL."""
        share_regex = r"^https://(?:www\.)?instagram\.com/share/([a-zA-Z0-9_-]+)/?"
        post_regex = r"^https://(?:www\.)?instagram\.com/p/([a-zA-Z0-9_-]+)/?"
        reel_regex = r"^https://(?:www\.)?instagram\.com/reels?/([a-zA-Z0-9_-]+)/?"

        # Handle share URLs by following redirect
        if re.match(share_regex, post_url):
            print("Detected Share URL")
            return self.fetch_reel_id_from_share_url(post_url)

        # Match post ID
        post_match = re.match(post_regex, post_url)
        if post_match:
            print("Matched Post ID")
            return post_match.group(1)

        # Match reel ID
        reel_match = re.match(reel_regex, post_url)
        if reel_match:
            print("Matched Reel ID")
            return reel_match.group(1)

        raise ValueError("Unable to extract ID from URL")

    def fetch_reel_id_from_share_url(self, share_url: str) -> str:
        """Fetch and extract reel ID from a share URL by using yt-dlp."""
        # yt-dlp can handle share URLs directly, so just return the URL
        return share_url

    def fetch_video_metadata(self, post_url: str) -> Dict[str, Any]:
        """Fetch video metadata from Instagram using yt-dlp."""
        try:
            print(f"Fetching metadata using yt-dlp...")

            # Use yt-dlp to extract metadata
            result = subprocess.run(
                ['yt-dlp', '--dump-json', '--no-download', post_url],
                capture_output=True,
                text=True,
                check=True
            )

            metadata_json = json.loads(result.stdout)

            # Extract relevant information
            metadata = {
                "id": metadata_json.get("id", "unknown"),
                "title": metadata_json.get("title", ""),
                "description": metadata_json.get("description", ""),
                "uploader": metadata_json.get("uploader", ""),
                "uploader_id": metadata_json.get("uploader_id", ""),
                "duration": metadata_json.get("duration", 0),
                "width": metadata_json.get("width", 0),
                "height": metadata_json.get("height", 0),
                "url": post_url,
                "video_url": metadata_json.get("url", ""),
                "thumbnail": metadata_json.get("thumbnail", ""),
                "view_count": metadata_json.get("view_count", 0),
                "like_count": metadata_json.get("like_count", 0),
                "comment_count": metadata_json.get("comment_count", 0),
                "filename": self.get_timed_filename("ig-reel", "mp4")
            }

            return metadata
        except subprocess.CalledProcessError as e:
            print(f"Error fetching metadata: {e.stderr}")
            raise RuntimeError(f"Failed to fetch metadata from Instagram: {e.stderr}")
        except json.JSONDecodeError as e:
            print(f"Error parsing metadata JSON: {e}")
            raise RuntimeError(f"Failed to parse metadata: {e}")
        except Exception as e:
            print(f"Error fetching metadata: {e}")
            raise

    def download_video(self, post_url: str, filename: str) -> str:
        """Download video using yt-dlp."""
        try:
            print(f"Downloading video using yt-dlp...")
            output_path = Path(filename)

            # Use yt-dlp to download the video
            result = subprocess.run(
                [
                    'yt-dlp',
                    '--output', str(output_path),
                    '--format', 'best',
                    '--no-playlist',
                    post_url
                ],
                capture_output=True,
                text=True,
                check=True
            )

            print(f"Video downloaded successfully to: {output_path}")
            return str(output_path)
        except subprocess.CalledProcessError as e:
            print(f"Error downloading video: {e.stderr}")
            raise RuntimeError(f"Failed to download video: {e.stderr}")
        except Exception as e:
            print(f"Error downloading video: {e}")
            raise

    def download_reel(self, post_url: str, output_dir: str = ".") -> Dict[str, Any]:
        """
        Download Instagram reel and its metadata.

        Args:
            post_url: Instagram reel URL
            output_dir: Directory to save files (default: current directory)

        Returns:
            Dictionary containing metadata and file paths
        """
        # Validate URL
        is_valid, error_msg = self.is_valid_instagram_url(post_url)
        if not is_valid:
            raise ValueError(error_msg)

        # Create output directory if it doesn't exist
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # Fetch metadata
        metadata = self.fetch_video_metadata(post_url)

        # Download video
        video_filename = output_path / metadata["filename"]
        video_path = self.download_video(post_url, str(video_filename))

        # Save metadata to JSON
        metadata_filename = output_path / f"{metadata['filename']}.json"
        with open(metadata_filename, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        print(f"Metadata saved to: {metadata_filename}")

        return {
            "video_path": video_path,
            "metadata_path": str(metadata_filename),
            "metadata": metadata
        }


def main():
    """Main function to run the Instagram downloader from command line."""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python instagram_downloader.py <instagram_reel_url> [output_directory]")
        print("\nExample:")
        print("  python instagram_downloader.py https://www.instagram.com/reel/ABC123/")
        print("  python instagram_downloader.py https://www.instagram.com/reel/ABC123/ ./downloads")
        sys.exit(1)

    reel_url = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "."

    try:
        downloader = InstagramDownloader()
        result = downloader.download_reel(reel_url, output_dir)

        print("\n" + "="*50)
        print("Download complete!")
        print("="*50)
        print(f"Video: {result['video_path']}")
        print(f"Metadata: {result['metadata_path']}")
        print("="*50)

    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
