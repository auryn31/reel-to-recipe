# Hugo BaseURL Configuration

## 🎯 Problem
Hugo was using hardcoded `http://localhost:8000/` in generated HTML, even when `WEBSITE_URL` was set to a different domain in `.env`.

## ✅ Solution
Hugo now reads the baseURL from the `WEBSITE_URL` environment variable at build time.

---

## 📝 How It Works

### 1. Hugo Config (`frontend/hugo.toml`)
```toml
baseURL = '/'
```
Set to `/` for relative URLs in the generated HTML.

### 2. Build Process (`server.py`)
```python
hugo_cmd = ["hugo", "--gc", "--minify", "--baseURL", WEBSITE_URL]
```
Passes `--baseURL` flag when building, using value from `.env`

### 3. Environment Variable (`.env`)
```bash
WEBSITE_URL=https://recipes.auryn.dev
```
This is the single source of truth for your domain.

---

## 🔄 Apply the Fix

### If Running Locally:
```bash
# 1. The config is already updated
# 2. Just rebuild Hugo
./rebuild-hugo.sh

# Or manually
cd frontend
hugo --gc --minify --baseURL "$(grep WEBSITE_URL ../.env | cut -d'=' -f2)"
cd ..
```

### If Running in Docker:
```bash
# 1. Rebuild the container (code changed)
docker-compose down
docker-compose build
docker-compose up -d

# 2. Verify the baseURL in logs
docker-compose logs recipe-server | grep "baseURL"

# Should show: Building Hugo site with baseURL: https://recipes.auryn.dev
```

---

## 🧪 Verify It's Working

### Check Generated HTML:
```bash
# Look at the homepage HTML
grep -i "localhost" frontend/public/index.html

# Should return nothing! All URLs should be relative or use your domain
```

### Check in Browser:
1. Open https://recipes.auryn.dev
2. View page source (Ctrl+U or Cmd+Option+U)
3. Search for "localhost:8000"
4. Should find 0 results!

### Check RSS Feed:
```bash
curl https://recipes.auryn.dev/index.xml | grep -i "localhost"

# Should return nothing
```

---

## 📋 When You Change WEBSITE_URL

```bash
# 1. Update .env
nano .env
# Change: WEBSITE_URL=https://new-domain.com

# 2. Restart (Docker reads new env var)
docker-compose restart

# 3. Rebuild Hugo (applies new baseURL)
curl -X POST http://localhost:8000/api/rebuild

# Or manually:
docker-compose exec recipe-server bash -c "cd frontend && hugo --gc --minify --baseURL 'https://new-domain.com'"
```

---

## 🎓 Understanding BaseURL

### What is baseURL?
- Used by Hugo to generate absolute URLs in:
  - RSS feeds
  - Sitemaps
  - Canonical links
  - Social media meta tags

### Relative vs Absolute URLs:
```html
<!-- Relative URL (works anywhere) -->
<a href="/recipes/chocolate-cake/">Recipe</a>

<!-- Absolute URL (uses baseURL) -->
<link rel="canonical" href="https://recipes.auryn.dev/recipes/chocolate-cake/">

<!-- RSS feed (uses baseURL) -->
<link>https://recipes.auryn.dev/recipes/chocolate-cake/</link>
```

### Why Use '/' in hugo.toml?
- Makes all navigation links relative
- Site works during development at localhost
- Only absolute URLs (RSS, canonical) use the baseURL passed at build time

---

## 🔧 Troubleshooting

### Issue: Still seeing localhost in HTML
```bash
# 1. Check what WEBSITE_URL is set to
echo $WEBSITE_URL
# Or in Docker:
docker-compose exec recipe-server printenv WEBSITE_URL

# 2. Rebuild Hugo completely
curl -X POST http://localhost:8000/api/rebuild

# 3. Clear browser cache and reload
```

### Issue: Links broken after changing domain
```bash
# Rebuild with new baseURL
docker-compose exec recipe-server bash -c "cd frontend && hugo --gc --minify --baseURL '$WEBSITE_URL'"
```

### Issue: RSS feed shows wrong domain
```bash
# RSS feeds use absolute URLs from baseURL
# Rebuild to update:
curl -X POST http://localhost:8000/api/rebuild

# Check RSS:
curl https://recipes.auryn.dev/index.xml
```

---

## 📚 Key Files Modified

- `frontend/hugo.toml` - Changed baseURL to `/`
- `server.py` - Passes `--baseURL` flag when building
- `rebuild-hugo.sh` - Reads WEBSITE_URL from .env
- `Dockerfile` - Builds with relative baseURL

---

## ✅ Checklist

- [ ] `frontend/hugo.toml` has `baseURL = '/'`
- [ ] `.env` has correct `WEBSITE_URL`
- [ ] Container rebuilt: `docker-compose build`
- [ ] Hugo rebuilt: `curl -X POST http://localhost:8000/api/rebuild`
- [ ] Verified: No "localhost" in generated HTML
- [ ] Tested: Website works at your domain

---

## 💡 Pro Tips

1. **Use relative baseURL** (`/`) in hugo.toml for flexibility
2. **Pass absolute baseURL** via `--baseURL` flag at build time
3. **Rebuild Hugo** whenever you change domains
4. **Check RSS feeds** - they're the most likely place to find absolute URLs

Now your Hugo site will always use the correct domain! 🎉
