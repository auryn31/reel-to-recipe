"""
Generate Hugo-formatted markdown files for recipes.
"""
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
import re
import requests
from urllib.parse import urlparse
import logging
from PIL import Image
from io import BytesIO

# Configure logging
logger = logging.getLogger(__name__)


class HugoGenerator:
    """Generate Hugo-compatible markdown files for recipes."""

    def __init__(self, hugo_site_path: str = "./frontend"):
        """
        Initialize the HugoGenerator.

        Args:
            hugo_site_path: Path to the Hugo site root directory
        """
        self.hugo_site_path = Path(hugo_site_path)

        # Hugo content directory for recipes
        self.content_path = self.hugo_site_path / "content" / "recipes"
        self.content_path.mkdir(parents=True, exist_ok=True)

        # Hugo static directory for images
        self.images_path = self.hugo_site_path / "static" / "images"
        self.images_path.mkdir(parents=True, exist_ok=True)

    def sanitize_filename(self, title: str) -> str:
        """
        Sanitize recipe title for use as filename.

        Args:
            title: Recipe title

        Returns:
            Sanitized filename
        """
        # Remove invalid filename characters
        sanitized = re.sub(r'[<>:"/\\|?*]', '', title)
        # Replace spaces with underscores
        sanitized = sanitized.replace(' ', '_')
        # Limit length
        sanitized = sanitized[:100]
        return sanitized

    def download_image(self, url: str, recipe_id: str, max_width: int = 800, quality: int = 85) -> Optional[str]:
        """
        Download image from URL, optimize it, and save to Hugo static/images directory.

        Optimization includes:
        - Resize to max_width while maintaining aspect ratio
        - Convert to WebP format for better compression
        - Compress at specified quality level

        Args:
            url: Image URL
            recipe_id: Unique identifier for the recipe (used in filename)
            max_width: Maximum width in pixels (default: 800)
            quality: WebP quality 1-100 (default: 85)

        Returns:
            Relative path to the downloaded image, or None if download failed
        """
        if not url:
            return None

        try:
            logger.info(f"Downloading image from {url[:50]}...")
            response = requests.get(url, timeout=10)
            response.raise_for_status()

            # Open image with Pillow
            img = Image.open(BytesIO(response.content))
            original_size = img.size

            # Convert RGBA to RGB if necessary (WebP supports RGBA but some images need conversion)
            if img.mode in ('RGBA', 'LA', 'P'):
                # Create white background
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            # Resize if image width exceeds max_width
            if img.width > max_width:
                # Calculate new height to maintain aspect ratio
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
                logger.info(f"  Resized from {original_size[0]}x{original_size[1]} to {max_width}x{new_height}")

            # Create WebP filename
            image_filename = f"{recipe_id}.webp"
            image_path = self.images_path / image_filename

            # Save as WebP with compression
            img.save(image_path, 'WebP', quality=quality, method=6)

            # Get file size for logging
            file_size_kb = image_path.stat().st_size / 1024
            logger.info(f"✓ Image optimized and saved: {image_filename} ({file_size_kb:.1f} KB)")

            # Return relative path for Hugo (from static folder)
            return f"/images/{image_filename}"

        except Exception as e:
            logger.warning(f"Failed to download/optimize image: {e}")
            return None

    def format_ingredients(self, ingredients: list) -> str:
        """
        Format ingredients list as markdown.

        Args:
            ingredients: List of ingredient dictionaries

        Returns:
            Formatted markdown string
        """
        if not ingredients:
            return "- No ingredients listed"

        lines = []
        for ing in ingredients:
            item = ing.get('item', 'Unknown')
            quantity = ing.get('quantity', '')
            notes = ing.get('notes', '')

            line = f"- {quantity} {item}".strip()
            if notes:
                line += f" _{notes}_"
            lines.append(line)

        return '\n'.join(lines)

    def format_instructions(self, instructions: list) -> str:
        """
        Format instructions as markdown.

        Args:
            instructions: List of instruction dictionaries

        Returns:
            Formatted markdown string
        """
        if not instructions:
            return "1. No instructions provided"

        lines = []
        for inst in instructions:
            step = inst.get('step', len(lines) + 1)
            instruction = inst.get('instruction', 'No instruction')
            lines.append(f"{step}. {instruction}")

        return '\n'.join(lines)

    def generate_frontmatter(self, recipe_data: Dict[str, Any], metadata: Dict[str, Any], image_path: Optional[str] = None) -> str:
        """
        Generate YAML frontmatter for Hugo.

        Args:
            recipe_data: Parsed recipe data
            metadata: Instagram video metadata
            image_path: Optional path to recipe image

        Returns:
            YAML frontmatter string
        """
        tags = recipe_data.get('tags', [])
        if not isinstance(tags, list):
            tags = []

        # Add default tags
        tags.append('recipe')
        tags.append('instagram')

        difficulty = recipe_data.get('difficulty', 'Unknown')
        servings = recipe_data.get('servings', 'Unknown')

        # Create a short summary (first 150 chars of description)
        description = recipe_data.get('description', '')
        if not description:
            description = metadata.get('description', '')
        summary = description[:150] + '...' if len(description) > 150 else description

        # Format tags for Hugo
        tags_formatted = '\n  - '.join(tags)

        frontmatter = f"""---
title: "{recipe_data.get('title', 'Untitled Recipe')}"
date: {datetime.now().strftime('%Y-%m-%d')}
tags:
  - {tags_formatted}
difficulty: {difficulty}
servings: {servings}
source: Instagram
source_url: {metadata.get('url', '')}
author: {metadata.get('uploader', 'Unknown')}
description: "{summary}" """

        # Add image path if available
        if image_path:
            frontmatter += f"\nimage: {image_path}"

        # Add time information
        time_info = recipe_data.get('time', {})
        if time_info.get('total'):
            frontmatter += f"\ntotal_time: {time_info.get('total')}"
        if time_info.get('prep'):
            frontmatter += f"\nprep_time: {time_info.get('prep')}"
        if time_info.get('cook'):
            frontmatter += f"\ncook_time: {time_info.get('cook')}"

        frontmatter += "\n---\n\n"
        return frontmatter

    def generate_recipe_note(
        self,
        recipe_data: Dict[str, Any],
        video_metadata: Dict[str, Any],
        transcript: Optional[str] = None,
        include_enhancements: bool = True,
        image_path: Optional[str] = None
    ) -> str:
        """
        Generate complete Hugo recipe markdown.

        Args:
            recipe_data: Parsed recipe data
            video_metadata: Instagram video metadata
            transcript: Optional video transcript
            include_enhancements: Whether to include enhancement sections
            image_path: Optional path to recipe image

        Returns:
            Complete markdown note content
        """
        # Start with frontmatter
        content = self.generate_frontmatter(recipe_data, video_metadata, image_path)

        # Title and description (image is already in frontmatter for hero section)
        content += f"# {recipe_data.get('title', 'Untitled Recipe')}\n\n"

        description = recipe_data.get('description', video_metadata.get('description', ''))
        if description:
            content += f"_{description}_\n\n"

        # Metadata section
        content += "## 📊 Info\n\n"
        time_info = recipe_data.get('time', {})
        content += f"- **Prep Time:** {time_info.get('prep', 'Unknown')}\n"
        content += f"- **Cook Time:** {time_info.get('cook', 'Unknown')}\n"
        content += f"- **Total Time:** {time_info.get('total', 'Unknown')}\n"
        content += f"- **Servings:** {recipe_data.get('servings', 'Unknown')}\n"
        content += f"- **Difficulty:** {recipe_data.get('difficulty', 'Unknown')}\n\n"

        # Ingredients
        content += "## 🛒 Ingredients\n\n"
        content += self.format_ingredients(recipe_data.get('ingredients', []))
        content += "\n\n"

        # Instructions
        content += "## 👨‍🍳 Instructions\n\n"
        content += self.format_instructions(recipe_data.get('instructions', []))
        content += "\n\n"

        # Tips
        tips = recipe_data.get('tips', [])
        if tips:
            content += "## 💡 Tips\n\n"
            for tip in tips:
                content += f"- {tip}\n"
            content += "\n"

        # Enhancements
        if include_enhancements and 'enhancements' in recipe_data:
            enhancements = recipe_data['enhancements']

            # Substitutions
            substitutions = enhancements.get('substitutions', [])
            if substitutions:
                content += "## 🔄 Substitutions\n\n"
                for sub in substitutions:
                    ingredient = sub.get('ingredient', 'Unknown')
                    alternatives = sub.get('alternatives', [])
                    if alternatives:
                        alt_list = ', '.join(alternatives)
                        content += f"- **{ingredient}:** {alt_list}\n"
                content += "\n"

            # Storage
            storage = enhancements.get('storage')
            if storage:
                content += "## 🥫 Storage\n\n"
                content += f"{storage}\n\n"

            # Pairings
            pairings = enhancements.get('pairings', [])
            if pairings:
                content += "## 🍽️ Pairings\n\n"
                for pairing in pairings:
                    content += f"- {pairing}\n"
                content += "\n"

            # Nutritional highlights
            nutritional_highlights = enhancements.get('nutritional_highlights')
            if nutritional_highlights:
                content += "## 🥗 Nutritional Highlights\n\n"
                content += f"{nutritional_highlights}\n\n"

        # Source section
        content += "## 📱 Source\n\n"
        content += f"- **Platform:** Instagram\n"
        content += f"- **Author:** {video_metadata.get('uploader', 'Unknown')}\n"
        content += f"- **URL:** {video_metadata.get('url', '')}\n"
        content += f"- **Downloaded:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"

        if video_metadata.get('like_count'):
            content += f"- **Likes:** {video_metadata.get('like_count', 0):,}\n"
        if video_metadata.get('comment_count'):
            content += f"- **Comments:** {video_metadata.get('comment_count', 0):,}\n"

        content += "\n"

        # Transcript (in collapsible section)
        if transcript:
            content += "## 📝 Video Transcript\n\n"
            content += "```\n"
            content += transcript
            content += "\n```\n\n"

        # Tags section
        tags = recipe_data.get('tags', [])
        if tags:
            content += "---\n\n"
            content += "**Tags:** " + " ".join([f"#{tag}" for tag in tags]) + "\n"

        return content

    def save_recipe(
        self,
        recipe_data: Dict[str, Any],
        video_metadata: Dict[str, Any],
        transcript: Optional[str] = None,
        filename: Optional[str] = None,
        include_enhancements: bool = True,
        download_thumbnail: bool = True
    ) -> str:
        """
        Generate and save recipe note to Hugo content directory.

        Args:
            recipe_data: Parsed recipe data
            video_metadata: Instagram video metadata
            transcript: Optional video transcript
            filename: Optional custom filename (without extension)
            include_enhancements: Whether to include enhancement sections
            download_thumbnail: Whether to download the recipe thumbnail image

        Returns:
            Path to the saved file
        """
        # Download thumbnail image if available
        image_path = None
        thumbnail_url = video_metadata.get('thumbnail')
        if download_thumbnail and thumbnail_url:
            recipe_id = video_metadata.get('id', 'unknown')
            image_path = self.download_image(thumbnail_url, recipe_id)

        # Generate content
        content = self.generate_recipe_note(
            recipe_data,
            video_metadata,
            transcript,
            include_enhancements,
            image_path
        )

        # Generate filename
        if filename is None:
            title = recipe_data.get('title', 'Untitled_Recipe')
            filename = self.sanitize_filename(title)

        filepath = self.content_path / f"{filename}.md"

        # Handle duplicate filenames
        counter = 1
        while filepath.exists():
            filepath = self.content_path / f"{filename}_{counter}.md"
            counter += 1

        # Save file
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

        logger.info(f"Recipe saved to: {filepath}")
        return str(filepath)


def main():
    """Test the Hugo generator."""
    import sys
    import json

    if len(sys.argv) < 2:
        print("Usage: python hugo_generator.py <recipe_json_file>")
        print("\nExample:")
        print("  python hugo_generator.py recipe.json")
        sys.exit(1)

    json_file = sys.argv[1]

    try:
        with open(json_file, 'r') as f:
            data = json.load(f)

        # Create sample data structure
        recipe_data = {
            "title": "Test Recipe",
            "description": "A delicious test recipe",
            "ingredients": [
                {"item": "eggs", "quantity": "3", "notes": "room temperature"},
                {"item": "flour", "quantity": "2 cups", "notes": ""}
            ],
            "instructions": [
                {"step": 1, "instruction": "Beat the eggs"},
                {"step": 2, "instruction": "Mix in flour"}
            ],
            "time": {"prep": "10 min", "cook": "20 min", "total": "30 min"},
            "servings": "4",
            "difficulty": "Easy",
            "tags": ["breakfast", "quick"],
            "tips": ["Use fresh eggs for best results"]
        }

        video_metadata = {
            "url": "https://www.instagram.com/reel/test/",
            "uploader": "Test Chef",
            "like_count": 1000,
            "comment_count": 50
        }

        generator = HugoGenerator()
        output_path = generator.save_recipe(recipe_data, video_metadata)

        print(f"\nRecipe note created: {output_path}")

    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
