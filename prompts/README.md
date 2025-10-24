# Prompts Directory

This directory contains all GPT prompt templates used by the recipe parser.

## Files

### recipe_parsing.txt
System prompt for extracting recipe data from Instagram video transcripts.

**Key requirements:**
- English-only output
- Metric units only (ml, g, kg, °C)
- Structured JSON format

**When to edit:** To change how recipes are extracted, what fields are captured, or how data is structured.

### recipe_enhancement.txt
System prompt for enhancing recipes with substitutions, storage tips, and pairings.

**Key requirements:**
- 100% vegan substitutions only
- No dairy, eggs, meat, fish, honey
- Focus on protein-rich, whole food alternatives

**When to edit:** To adjust substitution preferences, add new vegan alternatives, or change nutritional focus.

## Usage

The `RecipeParser` class automatically loads these templates on initialization. Changes take effect immediately without code modifications.

```python
# Templates are loaded automatically
parser = RecipeParser(openai_api_key="...")
```

## Best Practices

1. **Keep critical requirements intact** - Don't remove vegan constraints or unit conversion requirements
2. **Test after changes** - Process a few recipes to verify output quality
3. **Version control** - Commit prompt changes separately from code changes
4. **Document significant changes** - Add notes about major prompt modifications

## Format

- Plain text files (`.txt`)
- UTF-8 encoding
- No special formatting required
- Can include JSON examples, bullet points, etc.
