#!/bin/bash
# Rebuild Hugo site from scratch

set -e

echo "🧹 Cleaning old generated files..."
cd frontend
rm -rf public/*
rm -rf resources/_gen/*  # Hugo's resource cache

echo "🔨 Rebuilding Hugo site..."
hugo --gc --minify

echo ""
echo "✅ Hugo site rebuilt successfully!"
echo ""
echo "Generated files:"
ls -lh public/ | head -10
echo ""
echo "Recipe pages:"
ls -1 public/recipes/ 2>/dev/null | wc -l | xargs echo "Total recipes:"
