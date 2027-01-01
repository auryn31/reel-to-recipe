"""
Parse recipe content using the DeepSeek chat API (via the OpenAI-compatible SDK).
"""
import json
import os
from pathlib import Path
from typing import Optional, Dict, Any
import openai
from dotenv import load_dotenv
from config import get_settings
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import logging

# Load environment variables from .env file
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)


class RecipeParser:
    """Parse recipe information from video transcripts and descriptions."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        archetype_path: str = "./frontend/archetypes/default.md",
        prompts_dir: str = "./prompts"
    ):
        """
        Initialize the RecipeParser.

        Args:
            api_key: DeepSeek API key. If None, DEEPSEEK_API_KEY is used.
            model: Model name. If None, DEEPSEEK_MODEL (default deepseek-flash) is used.
            archetype_path: Path to Hugo archetype file that defines the recipe template
            prompts_dir: Directory containing prompt template files
        """
        settings = get_settings(api_key)
        self.client = openai.OpenAI(api_key=settings.api_key, base_url=settings.base_url)
        self.model = model or settings.model
        self.archetype_path = Path(archetype_path)
        self.prompts_dir = Path(prompts_dir)

        # Load templates
        self.archetype_template = self._load_file(self.archetype_path, "archetype")
        self.parsing_prompt = self._load_file(self.prompts_dir / "recipe_parsing.txt", "parsing prompt")
        self.enhancement_prompt = self._load_file(self.prompts_dir / "recipe_enhancement.txt", "enhancement prompt")

        # Validate critical prompts are loaded
        if not self.parsing_prompt:
            raise ValueError(
                f"Failed to load parsing prompt template from {self.prompts_dir / 'recipe_parsing.txt'}. "
                "This file is required for recipe parsing."
            )
        if not self.enhancement_prompt:
            raise ValueError(
                f"Failed to load enhancement prompt template from {self.prompts_dir / 'recipe_enhancement.txt'}. "
                "This file is required for recipe enhancement."
            )

    def _load_file(self, file_path: Path, description: str) -> str:
        """
        Load a text file.

        Args:
            file_path: Path to the file
            description: Description of the file for logging

        Returns:
            Content of the file, or empty string if not found
        """
        try:
            if file_path.exists():
                with open(file_path, 'r', encoding='utf-8') as f:
                    return f.read()
            else:
                print(f"Warning: {description} file not found at {file_path}")
                return ""
        except Exception as e:
            print(f"Warning: Failed to load {description} file: {e}")
            return ""

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((openai.APIError, openai.APIConnectionError, openai.RateLimitError)),
        before_sleep=lambda retry_state: logger.warning(f"LLM API call failed, retrying... (attempt {retry_state.attempt_number})"),
        reraise=True
    )
    def _chat_json(self, system_prompt: str, user_prompt: str, temperature: float) -> Dict[str, Any]:
        """Call the chat API in JSON mode (with retries) and return the parsed object."""
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"},
            temperature=temperature,
            # Plain extraction doesn't need chain-of-thought: faster, cheaper, and temperature applies
            extra_body={"thinking": {"type": "disabled"}}
        )
        if not response.choices:
            raise RuntimeError("LLM API returned empty choices list")
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("LLM API returned empty content")
        data = json.loads(content)
        if not isinstance(data, dict):
            raise RuntimeError("LLM API returned JSON that is not an object")
        return data

    def parse_recipe(
        self,
        video_transcript: str,
        video_description: str,
        video_title: str = ""
    ) -> Dict[str, Any]:
        """
        Parse recipe information from video transcript and description.

        Args:
            video_transcript: Transcribed text from the video
            video_description: Description from the Instagram post
            video_title: Title of the video

        Returns:
            Dictionary with parsed recipe information
        """
        logger.info("Parsing recipe using LLM...")

        # Build system prompt with archetype template
        system_prompt = self.parsing_prompt

        if self.archetype_template:
            archetype_section = f"""

RECIPE TEMPLATE STRUCTURE:
The recipe will be used to populate this Hugo markdown template. Ensure your JSON output contains all necessary data to fill this template:

```markdown
{self.archetype_template}
```

Your JSON should provide data for all the sections shown in the template above.
"""
            system_prompt = system_prompt + archetype_section

        user_prompt = f"""Please extract recipe information from the following:

VIDEO TITLE:
{video_title}

VIDEO DESCRIPTION:
{video_description}

VIDEO TRANSCRIPT:
{video_transcript}

Extract all recipe details and return as JSON."""

        try:
            recipe_data = self._chat_json(system_prompt, user_prompt, 0.3)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Failed to parse recipe JSON: {e}")

        logger.info(f"Recipe parsed successfully: {recipe_data.get('title', 'Unknown')}")
        return recipe_data

    def enhance_recipe(self, recipe_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enhance recipe with additional information like nutritional estimates or substitutions.

        Args:
            recipe_data: Parsed recipe data

        Returns:
            Enhanced recipe data
        """
        logger.info("Enhancing recipe with additional details...")

        system_prompt = self.enhancement_prompt

        user_prompt = f"""Enhance this recipe with substitutions, storage tips, and pairing suggestions:

{json.dumps(recipe_data, indent=2)}"""

        try:
            enhancements = self._chat_json(system_prompt, user_prompt, 0.5)
            recipe_data['enhancements'] = enhancements
            logger.info("Recipe enhanced successfully")
        except Exception as e:
            logger.warning(f"Failed to enhance recipe: {e}")
        return recipe_data


def main():
    """Test the recipe parser."""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python recipe_parser.py <transcript_or_description>")
        print("\nExample:")
        print('  python recipe_parser.py "First, crack 3 eggs into a bowl..."')
        sys.exit(1)

    text = sys.argv[1]

    try:
        parser = RecipeParser()
        recipe = parser.parse_recipe(
            video_transcript=text,
            video_description="",
            video_title="Test Recipe"
        )

        print("\n" + "="*50)
        print("PARSED RECIPE")
        print("="*50)
        print(json.dumps(recipe, indent=2))
        print("="*50)

        # Enhance
        enhanced = parser.enhance_recipe(recipe)
        print("\n" + "="*50)
        print("ENHANCEMENTS")
        print("="*50)
        print(json.dumps(enhanced.get('enhancements', {}), indent=2))
        print("="*50)

    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
