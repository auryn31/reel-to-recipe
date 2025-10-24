#!/usr/bin/env python3
"""
Main workflow script to download Instagram reels and convert them to Hugo recipe pages.
"""
import argparse
import sys
from typing import Optional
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
        openai_api_key: Optional[str] = None,
        hugo_site_path: str = "./frontend",
        keep_video: bool = True,
        keep_audio: bool = False
    ):
        """
        Initialize the workflow.

        Args:
            openai_api_key: OpenAI API key
            hugo_site_path: Path to Hugo site root directory
            keep_video: Whether to keep downloaded video files
            keep_audio: Whether to keep extracted audio files
        """
        self.downloader = InstagramDownloader()
        self.audio_extractor = AudioExtractor(openai_api_key)

        # Initialize recipe parser with archetype path relative to hugo_site_path
        archetype_path = f"{hugo_site_path}/archetypes/default.md"
        self.recipe_parser = RecipeParser(openai_api_key, archetype_path=archetype_path)

        self.hugo_generator = HugoGenerator(hugo_site_path)
        self.keep_video = keep_video
        self.keep_audio = keep_audio

    def process_recipe(
        self,
        instagram_url: str,
        enhance: bool = True,
        output_dir: str = "./tmp"
    ) -> dict:
        """
        Process a recipe from Instagram URL to Hugo recipe page.

        Args:
            instagram_url: Instagram reel/post URL
            enhance: Whether to enhance recipe with additional info
            output_dir: Directory to save video files (default: ./tmp)

        Returns:
            Dictionary with all processing results
        """
        print("\n" + "="*60)
        print("RECIPE WORKFLOW STARTING")
        print("="*60)

        # Step 1: Download video
        print("\n[1/5] Downloading Instagram reel...")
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
        print("\n[3/5] Parsing recipe using OpenAI...")
        recipe_data = self.recipe_parser.parse_recipe(
            video_transcript=transcript,
            video_description=video_metadata.get('description', ''),
            video_title=video_metadata.get('title', '')
        )
        print(f"✓ Recipe parsed: {recipe_data.get('title', 'Unknown')}")

        # Step 4: Enhance recipe (optional)
        if enhance:
            print("\n[4/5] Enhancing recipe with additional details...")
            try:
                recipe_data = self.recipe_parser.enhance_recipe(recipe_data)
                print("✓ Recipe enhanced")
            except Exception as e:
                print(f"⚠ Warning: Failed to enhance recipe: {e}")
        else:
            print("\n[4/5] Skipping recipe enhancement")

        # Step 5: Generate Hugo recipe note
        print("\n[5/5] Generating Hugo recipe note...")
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
  OPENAI_API_KEY    Your OpenAI API key (required)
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

    parser.add_argument(
        '--api-key',
        help='OpenAI API key (can also use OPENAI_API_KEY env var)'
    )

    args = parser.parse_args()

    try:
        # Initialize workflow
        workflow = RecipeWorkflow(
            openai_api_key=args.api_key,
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
        print("\nMake sure you have set your OPENAI_API_KEY:")
        print("  export OPENAI_API_KEY='your-api-key-here'")
        sys.exit(1)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
