#!/bin/bash
# Rebuild Hugo site from scratch

set -e

echo "🧹 Cleaning old generated files..."
cd frontend
rm -rf public/*
rm -rf resources/_gen/*  # Hugo's resource cache

echo "🔨 Rebuilding Hugo site..."

# Get WEBSITE_URL from .env if it exists
if [ -f "../.env" ]; then
    WEBSITE_URL=$(grep "^WEBSITE_URL=" ../.env | cut -d'=' -f2)
fi

# Default to localhost if not set
WEBSITE_URL=${WEBSITE_URL:-http://localhost:8000}

echo "Using baseURL: $WEBSITE_URL"
hugo --gc --minify --baseURL "$WEBSITE_URL"

echo ""
echo "✅ Hugo site rebuilt successfully!"
echo ""
echo "Generated files:"
ls -lh public/ | head -10
echo ""
echo "Recipe pages:"
ls -1 public/recipes/ 2>/dev/null | wc -l | xargs echo "Total recipes:"
