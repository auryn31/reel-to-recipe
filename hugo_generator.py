"""
Generate Hugo-formatted markdown files for recipes.

All recipe text comes from an LLM / Instagram and is treated as untrusted: values are
JSON-quoted in the YAML frontmatter and HTML/markdown-escaped in the body, because the
site renders markdown with unsafe HTML enabled.
"""
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
import html
import ipaddress
import json
import re
import socket
import requests
from urllib.parse import urlparse
import logging
from PIL import Image
from io import BytesIO

# Configure logging
logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 10 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 50_000_000  # guard against decompression bombs


def yaml_str(value: Any) -> str:
    """Render a value as a YAML-safe double-quoted scalar (JSON strings are valid YAML)."""
    return json.dumps(" ".join(str(value if value is not None else "").split()), ensure_ascii=False)


def md_text(value: Any) -> str:
    """Escape untrusted text for a single markdown line (HTML, links, newlines)."""
    text = " ".join(str(value if value is not None else "").split())
    text = html.escape(text, quote=False)
    return text.replace("[", "\\[").replace("]", "\\]")


def slugify(name: str) -> str:
    """Lowercase, hyphen-separated slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "recipe"


def _is_public_url(url: str) -> bool:
    """True if the URL is http(s) and every resolved address is publicly routable."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        for info in socket.getaddrinfo(parsed.hostname, port, proto=socket.IPPROTO_TCP):
            if not ipaddress.ip_address(info[4][0]).is_global:
                return False
        return True
    except (ValueError, OSError):
        return False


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
        title = " ".join(str(title or "").split())
        sanitized = re.sub(r'[^\w\- ]', '', title).replace(' ', '_')
        sanitized = sanitized.strip('._-')[:100]
        return sanitized or "Untitled_Recipe"

    def download_image(self, url: str, recipe_id: str, max_width: int = 800, quality: int = 85) -> Optional[str]:
        """
        Download image from URL, optimize it, and save to Hugo static/images directory.

        Only public http(s) hosts are fetched (no redirects), downloads are size-capped,
        and the image is resized and re-encoded as WebP.

        Args:
            url: Image URL
            recipe_id: Identifier used in the filename (sanitised here)
            max_width: Maximum width in pixels (default: 800)
            quality: WebP quality 1-100 (default: 85)

        Returns:
            Relative path to the downloaded image, or None if download failed
        """
        if not url:
            return None

        if not _is_public_url(url):
            logger.warning("Refusing to download thumbnail from a non-public or invalid URL")
            return None

        try:
            logger.info(f"Downloading image from {url[:50]}...")
            with requests.get(url, timeout=10, stream=True, allow_redirects=False) as response:
                response.raise_for_status()
                content = BytesIO()
                for chunk in response.iter_content(chunk_size=65536):
                    content.write(chunk)
                    if content.tell() > MAX_IMAGE_BYTES:
                        raise ValueError("image exceeds size limit")

            content.seek(0)
            img = Image.open(content)
            original_size = img.size

            # Flatten transparency onto white, convert everything else to RGB
            if img.mode in ('RGBA', 'LA', 'P'):
                img = img.convert('RGBA')
                background = Image.new('RGB', img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[-1])
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
                logger.info(f"  Resized from {original_size[0]}x{original_size[1]} to {max_width}x{new_height}")

            safe_id = re.sub(r"[^A-Za-z0-9_-]", "", str(recipe_id)) or "unknown"
            image_filename = f"{safe_id}.webp"
            image_path = self.images_path / image_filename
            img.save(image_path, 'WebP', quality=quality, method=6)

            file_size_kb = image_path.stat().st_size / 1024
            logger.info(f"Image optimized and saved: {image_filename} ({file_size_kb:.1f} KB)")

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
        if not ingredients or not isinstance(ingredients, list):
            return "- No ingredients listed"

        lines = []
        for ing in ingredients:
            if not isinstance(ing, dict):
                lines.append(f"- {md_text(ing)}")
                continue
            item = md_text(ing.get('item', 'Unknown'))
            quantity = md_text(ing.get('quantity', ''))
            notes = md_text(ing.get('notes', ''))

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
        if not instructions or not isinstance(instructions, list):
            return "1. No instructions provided"

        lines = []
        for inst in instructions:
            if isinstance(inst, dict):
                instruction = inst.get('instruction', 'No instruction')
            else:
                instruction = inst
            # Numbering is regenerated so LLM-provided step values can't break the list
            lines.append(f"{len(lines) + 1}. {md_text(instruction)}")

        return '\n'.join(lines)

    def generate_frontmatter(
        self,
        recipe_data: Dict[str, Any],
        metadata: Dict[str, Any],
        image_path: Optional[str] = None,
        slug: Optional[str] = None
    ) -> str:
        """
        Generate YAML frontmatter for Hugo.

        Args:
            recipe_data: Parsed recipe data
            metadata: Instagram video metadata
            image_path: Optional path to recipe image
            slug: Optional explicit URL slug

        Returns:
            YAML frontmatter string
        """
        raw_tags = recipe_data.get('tags', [])
        tags = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else []
        for default_tag in ('recipe', 'instagram'):
            if default_tag not in tags:
                tags.append(default_tag)

        description = str(recipe_data.get('description') or metadata.get('description') or '')
        summary = description[:150] + '...' if len(description) > 150 else description

        time_info = recipe_data.get('time', {})
        if not isinstance(time_info, dict):
            time_info = {}

        lines = [
            "---",
            f"title: {yaml_str(recipe_data.get('title', 'Untitled Recipe'))}",
            f"date: {datetime.now().strftime('%Y-%m-%d')}",
        ]
        if slug:
            lines.append(f"slug: {yaml_str(slug)}")
        lines += [
            f"tags: [{', '.join(yaml_str(t) for t in tags)}]",
            f"difficulty: {yaml_str(recipe_data.get('difficulty', 'Unknown'))}",
            f"servings: {yaml_str(recipe_data.get('servings', 'Unknown'))}",
            "source: Instagram",
            f"source_url: {yaml_str(metadata.get('url', ''))}",
            f"author: {yaml_str(metadata.get('uploader') or 'Unknown')}",
            f"description: {yaml_str(summary)}",
        ]
        if image_path:
            lines.append(f"image: {yaml_str(image_path)}")
        for key, field in (('total_time', 'total'), ('prep_time', 'prep'), ('cook_time', 'cook')):
            if time_info.get(field):
                lines.append(f"{key}: {yaml_str(time_info[field])}")

        return "\n".join(lines) + "\n---\n\n"

    def generate_recipe_note(
        self,
        recipe_data: Dict[str, Any],
        video_metadata: Dict[str, Any],
        transcript: Optional[str] = None,
        include_enhancements: bool = True,
        image_path: Optional[str] = None,
        slug: Optional[str] = None
    ) -> str:
        """
        Generate complete Hugo recipe markdown.

        Args:
            recipe_data: Parsed recipe data
            video_metadata: Instagram video metadata
            transcript: Optional video transcript
            include_enhancements: Whether to include enhancement sections
            image_path: Optional path to recipe image
            slug: Optional explicit URL slug

        Returns:
            Complete markdown note content
        """
        content = self.generate_frontmatter(recipe_data, video_metadata, image_path, slug)

        content += f"# {md_text(recipe_data.get('title', 'Untitled Recipe'))}\n\n"

        description = recipe_data.get('description', video_metadata.get('description', ''))
        if description:
            content += f"_{md_text(description)}_\n\n"

        time_info = recipe_data.get('time', {})
        if not isinstance(time_info, dict):
            time_info = {}

        content += "## 📊 Info\n\n"
        content += f"- **Prep Time:** {md_text(time_info.get('prep', 'Unknown'))}\n"
        content += f"- **Cook Time:** {md_text(time_info.get('cook', 'Unknown'))}\n"
        content += f"- **Total Time:** {md_text(time_info.get('total', 'Unknown'))}\n"
        content += f"- **Servings:** {md_text(recipe_data.get('servings', 'Unknown'))}\n"
        content += f"- **Difficulty:** {md_text(recipe_data.get('difficulty', 'Unknown'))}\n\n"

        content += "## 🛒 Ingredients\n\n"
        content += self.format_ingredients(recipe_data.get('ingredients', []))
        content += "\n\n"

        content += "## 👨‍🍳 Instructions\n\n"
        content += self.format_instructions(recipe_data.get('instructions', []))
        content += "\n\n"

        tips = recipe_data.get('tips', [])
        if tips and isinstance(tips, list):
            content += "## 💡 Tips\n\n"
            for tip in tips:
                content += f"- {md_text(tip)}\n"
            content += "\n"

        enhancements = recipe_data.get('enhancements')
        if include_enhancements and isinstance(enhancements, dict):
            substitutions = enhancements.get('substitutions', [])
            if substitutions and isinstance(substitutions, list):
                section = ""
                for sub in substitutions:
                    if not isinstance(sub, dict):
                        continue
                    alternatives = sub.get('alternatives', [])
                    if alternatives and isinstance(alternatives, list):
                        alt_list = ', '.join(md_text(a) for a in alternatives)
                        section += f"- **{md_text(sub.get('ingredient', 'Unknown'))}:** {alt_list}\n"
                if section:
                    content += f"## 🔄 Substitutions\n\n{section}\n"

            storage = enhancements.get('storage')
            if storage:
                content += f"## 🥫 Storage\n\n{md_text(storage)}\n\n"

            pairings = enhancements.get('pairings', [])
            if pairings and isinstance(pairings, list):
                content += "## 🍽️ Pairings\n\n"
                for pairing in pairings:
                    content += f"- {md_text(pairing)}\n"
                content += "\n"

            nutritional_highlights = enhancements.get('nutritional_highlights')
            if nutritional_highlights:
                content += f"## 🥗 Nutritional Highlights\n\n{md_text(nutritional_highlights)}\n\n"

        content += "## 📱 Source\n\n"
        content += "- **Platform:** Instagram\n"
        content += f"- **Author:** {md_text(video_metadata.get('uploader') or 'Unknown')}\n"
        content += f"- **URL:** {md_text(video_metadata.get('url', ''))}\n"
        content += f"- **Downloaded:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"

        for label, key in (('Likes', 'like_count'), ('Comments', 'comment_count')):
            value = video_metadata.get(key)
            if isinstance(value, int) and value:
                content += f"- **{label}:** {value:,}\n"

        content += "\n"

        if transcript:
            # Use a fence longer than any backtick run in the transcript so it can't be closed early
            longest_run = max((len(m) for m in re.findall(r"`+", transcript)), default=0)
            fence = "`" * max(3, longest_run + 1)
            content += "## 📝 Video Transcript\n\n"
            content += f"{fence}text\n{html.escape(transcript, quote=False)}\n{fence}\n\n"

        tags = recipe_data.get('tags', [])
        if tags and isinstance(tags, list):
            content += "---\n\n"
            content += "**Tags:** " + " ".join(
                "#" + re.sub(r"[^\w-]", "", str(tag)) for tag in tags
            ) + "\n"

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
            Path to the saved file. The page's URL slug is the file stem, slugified
            (see slug_for_path).
        """
        image_path = None
        thumbnail_url = video_metadata.get('thumbnail')
        if download_thumbnail and thumbnail_url:
            recipe_id = video_metadata.get('id', 'unknown')
            image_path = self.download_image(thumbnail_url, recipe_id)

        if filename is None:
            filename = self.sanitize_filename(recipe_data.get('title', 'Untitled_Recipe'))
        else:
            filename = self.sanitize_filename(filename)

        # Create exclusively so concurrent saves can never overwrite each other
        counter = 0
        while True:
            stem = filename if counter == 0 else f"{filename}_{counter}"
            filepath = self.content_path / f"{stem}.md"
            content = self.generate_recipe_note(
                recipe_data,
                video_metadata,
                transcript,
                include_enhancements,
                image_path,
                slug=self.slug_for_path(filepath)
            )
            try:
                with open(filepath, 'x', encoding='utf-8') as f:
                    f.write(content)
                break
            except FileExistsError:
                counter += 1

        logger.info(f"Recipe saved to: {filepath}")
        return str(filepath)

    @staticmethod
    def slug_for_path(filepath: Path) -> str:
        """URL slug used for a recipe file (stored explicitly in its frontmatter)."""
        return slugify(Path(filepath).stem)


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
