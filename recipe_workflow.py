#!/usr/bin/env python3
"""
Main workflow script to download Instagram reels and convert them to Hugo recipe pages.
"""
import argparse
import sys
from pathlib import Path
from typing import Callable, Optional
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from instagram_downloader import InstagramDownloader
from audio_extractor import AudioExtractor
from recipe_parser import RecipeParser
from hugo_generator import HugoGenerator


class RecipeWorkflow:
    """Orchestrate the complete recipe extraction workflow."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        hugo_site_path: str = "./frontend",
        keep_video: bool = True,
        keep_audio: bool = False
    ):
        """
        Initialize the workflow.

        Args:
            api_key: DeepSeek API key (defaults to DEEPSEEK_API_KEY)
            hugo_site_path: Path to Hugo site root directory
            keep_video: Whether to keep downloaded video files
            keep_audio: Whether to keep extracted audio files
        """
        self.downloader = InstagramDownloader()
        self.audio_extractor = AudioExtractor(api_key)

        # Initialize recipe parser with archetype path relative to hugo_site_path
        archetype_path = f"{hugo_site_path}/archetypes/default.md"
        self.recipe_parser = RecipeParser(api_key, archetype_path=archetype_path)

        self.hugo_generator = HugoGenerator(hugo_site_path)
        self.keep_video = keep_video
        self.keep_audio = keep_audio

    def process_recipe(
        self,
        instagram_url: str,
        enhance: bool = True,
        output_dir: str = "./tmp",
        progress: Optional[Callable[[str], None]] = None
    ) -> dict:
        """
        Process a recipe from Instagram URL to Hugo recipe page.

        Args:
            instagram_url: Instagram reel/post URL
            enhance: Whether to enhance recipe with additional info
            output_dir: Directory to save video files (default: ./tmp)
            progress: Optional callback receiving a short status message per step

        Returns:
            Dictionary with all processing results
        """
        def report(message: str):
            if progress:
                try:
                    progress(message)
                except Exception:
                    pass

        print("\n" + "="*60)
        print("RECIPE WORKFLOW STARTING")
        print("="*60)

        # Step 1: Download video
        print("\n[1/5] Downloading Instagram reel...")
        report("Downloading reel")
        download_result = self.downloader.download_reel(instagram_url, output_dir)

        # Validate download result
        video_path = download_result.get('video_path')
        metadata_path = download_result.get('metadata_path')
        video_metadata = download_result.get('metadata')

        if not video_path:
            raise ValueError("Download failed: Missing video path")
        if not video_metadata:
            raise ValueError("Download failed: Missing metadata")

        print(f"✓ Video downloaded: {video_path}")
        if metadata_path:
            print(f"✓ Metadata saved: {metadata_path}")

        # Step 2: Extract and transcribe audio
        print("\n[2/5] Extracting and transcribing audio...")
        report("Transcribing audio")
        try:
            transcript_result = self.audio_extractor.extract_and_transcribe(
                video_path,
                keep_audio=self.keep_audio
            )
            transcript = transcript_result.get('text', '')
            if not transcript:
                raise ValueError("Transcription returned empty text")
            print(f"✓ Transcription complete: {len(transcript)} characters")
        except Exception as e:
            print(f"⚠ Warning: Failed to transcribe audio: {e}")
            print("  Continuing with description only...")
            transcript = ""

        # Step 3: Parse recipe
        print("\n[3/5] Parsing recipe using the LLM...")
        report("Parsing recipe")
        recipe_data = self.recipe_parser.parse_recipe(
            video_transcript=transcript,
            video_description=video_metadata.get('description', ''),
            video_title=video_metadata.get('title', '')
        )
        print(f"✓ Recipe parsed: {recipe_data.get('title', 'Unknown')}")

        # Step 4: Enhance recipe (optional)
        if enhance:
            print("\n[4/5] Enhancing recipe with additional details...")
            report("Enhancing recipe")
            try:
                recipe_data = self.recipe_parser.enhance_recipe(recipe_data)
                print("✓ Recipe enhanced")
            except Exception as e:
                print(f"⚠ Warning: Failed to enhance recipe: {e}")
        else:
            print("\n[4/5] Skipping recipe enhancement")

        # Step 5: Generate Hugo recipe note
        print("\n[5/5] Generating Hugo recipe note...")
        report("Generating recipe page")
        note_path = self.hugo_generator.save_recipe(
            recipe_data,
            video_metadata,
            transcript=transcript if transcript else None,
            include_enhancements=enhance
        )
        print(f"✓ Recipe note created: {note_path}")

        # Videos are kept in tmp folder (no cleanup)
        print(f"\n💾 Video saved to: {video_path}")

        print("\n" + "="*60)
        print("WORKFLOW COMPLETE!")
        print("="*60)
        print(f"\n📖 Recipe: {recipe_data.get('title', 'Unknown')}")
        print(f"📁 Note:   {note_path}")
        print(f"🎥 Video:  {video_path}")
        print("="*60 + "\n")

        return {
            'recipe_data': recipe_data,
            'video_metadata': video_metadata,
            'video_path': video_path,
            'note_path': note_path,
            'slug': HugoGenerator.slug_for_path(Path(note_path)),
            'transcript': transcript
        }


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Download Instagram recipe videos and create Hugo recipe pages',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage
  python recipe_workflow.py https://www.instagram.com/reel/ABC123/

  # Specify Hugo site path
  python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --hugo-site ./my-hugo-site

  # Skip enhancement (faster processing)
  python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --no-enhance

  # Keep audio file for debugging
  python recipe_workflow.py https://www.instagram.com/reel/ABC123/ --keep-audio

Environment variables:
  DEEPSEEK_API_KEY  Your DeepSeek API key (required)
        """
    )

    parser.add_argument(
        'url',
        help='Instagram reel or post URL'
    )

    parser.add_argument(
        '--hugo-site', '-H',
        default='./frontend',
        help='Path to Hugo site root directory (default: ./frontend)'
    )

    parser.add_argument(
        '--output', '-o',
        default='./tmp',
        help='Directory for video files (default: ./tmp)'
    )

    parser.add_argument(
        '--no-enhance',
        action='store_true',
        help='Skip recipe enhancement (faster, less detailed)'
    )

    parser.add_argument(
        '--no-keep-video',
        action='store_true',
        help='Delete video files after processing (not recommended - videos are normally kept)'
    )

    parser.add_argument(
        '--keep-audio',
        action='store_true',
        help='Keep extracted audio files (for debugging)'
    )

    args = parser.parse_args()

    try:
        # Initialize workflow
        workflow = RecipeWorkflow(
            hugo_site_path=args.hugo_site,
            keep_video=not args.no_keep_video,
            keep_audio=args.keep_audio
        )

        # Process recipe
        workflow.process_recipe(
            instagram_url=args.url,
            enhance=not args.no_enhance,
            output_dir=args.output
        )

        sys.exit(0)

    except ValueError as e:
        print(f"\n❌ Configuration Error: {e}")
        print("\nSet DEEPSEEK_API_KEY in .env")
        sys.exit(1)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
