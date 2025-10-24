"""
Parse recipe content using OpenAI GPT API.
"""
import json
import os
from pathlib import Path
from typing import Optional, Dict, Any
import openai
from dotenv import load_dotenv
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
        openai_api_key: Optional[str] = None,
        model: str = "gpt-4o",
        archetype_path: str = "./frontend/archetypes/default.md",
        prompts_dir: str = "./prompts"
    ):
        """
        Initialize the RecipeParser.

        Args:
            openai_api_key: OpenAI API key. If None, will try to get from environment.
            model: OpenAI model to use (default: gpt-4o)
            archetype_path: Path to Hugo archetype file that defines the recipe template
            prompts_dir: Directory containing prompt template files
        """
        self.api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError(
                "OpenAI API key not provided. "
                "Set OPENAI_API_KEY environment variable or pass it to the constructor."
            )

        openai.api_key = self.api_key
        self.model = model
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
        before_sleep=lambda retry_state: logger.warning(f"OpenAI API call failed, retrying... (attempt {retry_state.attempt_number})")
    )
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
        logger.info("Parsing recipe using OpenAI GPT...")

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
            response = openai.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.3
            )

            # Validate response structure
            if not response.choices:
                raise RuntimeError("OpenAI API returned empty choices list")
            if not response.choices[0].message.content:
                raise RuntimeError("OpenAI API returned empty content")

            recipe_json = response.choices[0].message.content
            recipe_data = json.loads(recipe_json)

            logger.info(f"Recipe parsed successfully: {recipe_data.get('title', 'Unknown')}")
            return recipe_data

        except json.JSONDecodeError as e:
            raise RuntimeError(f"Failed to parse recipe JSON: {e}")
        except Exception as e:
            raise RuntimeError(f"Failed to parse recipe: {str(e)}")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((openai.APIError, openai.APIConnectionError, openai.RateLimitError)),
        before_sleep=lambda retry_state: logger.warning(f"OpenAI API call failed during enhancement, retrying... (attempt {retry_state.attempt_number})")
    )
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
            response = openai.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.5
            )

            # Validate response structure
            if not response.choices:
                raise RuntimeError("OpenAI API returned empty choices list")
            if not response.choices[0].message.content:
                raise RuntimeError("OpenAI API returned empty content")

            enhancements = json.loads(response.choices[0].message.content)
            recipe_data['enhancements'] = enhancements

            logger.info("Recipe enhanced successfully")
            return recipe_data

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
