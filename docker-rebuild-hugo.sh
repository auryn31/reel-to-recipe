#!/bin/bash
# Rebuild Hugo site inside Docker container

echo "🧹 Cleaning and rebuilding Hugo site in Docker..."

docker-compose exec recipe-server bash -c "
    cd /app/frontend && \
    echo '🗑️  Removing old generated files...' && \
    rm -rf public/* resources/_gen/* && \
    echo '🔨 Building Hugo site...' && \
    hugo --gc --minify && \
    echo '' && \
    echo '✅ Hugo site rebuilt!' && \
    echo '' && \
    echo 'Total recipes:' && \
    ls -1 public/recipes/ 2>/dev/null | wc -l
"

echo ""
echo "Done! Visit your site to see the changes."
