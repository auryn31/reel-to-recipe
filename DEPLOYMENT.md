# Docker Deployment Guide

This guide explains how to deploy the Recipe Website using Docker.

## Prerequisites

- Docker (version 20.10 or higher)
- Docker Compose (version 2.0 or higher)
- Your OpenAI API key
- Your Telegram Bot token (from @BotFather)

## Quick Start

### 1. Clone and Configure

```bash
# Clone the repository (or upload files to your server)
cd /path/to/instagram_reel

# Copy environment variables template
cp .env.example .env

# Edit .env file with your actual values
nano .env
```

### 2. Configure Environment Variables

Edit `.env` and set the following required variables:

```bash
# Required
OPENAI_API_KEY=your-actual-openai-api-key
TELEGRAM_BOT_TOKEN=your-actual-bot-token

# Optional but recommended
TELEGRAM_WHITELIST=your-telegram-user-id
WEBSITE_URL=https://your-domain.com  # or http://your-server-ip:8000
```

To get your Telegram user ID:
1. Start the bot after deployment
2. Send `/myid` command to the bot
3. Add the ID to TELEGRAM_WHITELIST in .env
4. Restart the container

### 3. Build and Run

```bash
# Build and start the container
docker-compose up -d

# View logs
docker-compose logs -f

# Check status
docker-compose ps
```

The website will be available at:
- Local: http://localhost:8000
- Public: http://your-server-ip:8000

### 4. Test the Installation

```bash
# Check health endpoint
curl http://localhost:8000/health

# Send a test message to your Telegram bot
# Send an Instagram reel URL to the bot
```

## Production Deployment

### Using a Reverse Proxy (Nginx)

For production, use Nginx as a reverse proxy with SSL:

```nginx
server {
    listen 80;
    server_name recipes.yourdomain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name recipes.yourdomain.com;

    ssl_certificate /path/to/fullchain.pem;
    ssl_certificate_key /path/to/privkey.pem;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Update your `.env`:
```bash
WEBSITE_URL=https://recipes.yourdomain.com
```

Restart the container:
```bash
docker-compose down
docker-compose up -d
```

### Using Traefik

Add labels to docker-compose.yml:

```yaml
services:
  recipe-server:
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.recipe.rule=Host(`recipes.yourdomain.com`)"
      - "traefik.http.routers.recipe.entrypoints=websecure"
      - "traefik.http.routers.recipe.tls.certresolver=myresolver"
      - "traefik.http.services.recipe.loadbalancer.server.port=8000"
```

## Management Commands

### View Logs
```bash
docker-compose logs -f recipe-server
```

### Restart Container
```bash
docker-compose restart
```

### Stop Container
```bash
docker-compose down
```

### Update Application
```bash
# Pull latest changes
git pull

# Rebuild and restart
docker-compose down
docker-compose up -d --build
```

### Access Container Shell
```bash
docker-compose exec recipe-server bash
```

### Backup Recipe Data
```bash
# Backup volumes
docker run --rm -v instagram_reel_recipe-content:/data -v $(pwd):/backup ubuntu tar czf /backup/recipe-content.tar.gz -C /data .
docker run --rm -v instagram_reel_recipe-images:/data -v $(pwd):/backup ubuntu tar czf /backup/recipe-images.tar.gz -C /data .
```

### Restore Recipe Data
```bash
# Restore volumes
docker run --rm -v instagram_reel_recipe-content:/data -v $(pwd):/backup ubuntu tar xzf /backup/recipe-content.tar.gz -C /data
docker run --rm -v instagram_reel_recipe-images:/data -v $(pwd):/backup ubuntu tar xzf /backup/recipe-images.tar.gz -C /data
```

## Troubleshooting

### Container won't start
```bash
# Check logs
docker-compose logs recipe-server

# Verify environment variables
docker-compose config
```

### Hugo build fails
```bash
# Enter container
docker-compose exec recipe-server bash

# Manually rebuild Hugo
cd /app/hugo-site/recipe-website
hugo --gc --minify
```

### Telegram bot not responding
```bash
# Check bot token is correct
docker-compose exec recipe-server env | grep TELEGRAM

# Check whitelist (if enabled)
docker-compose exec recipe-server env | grep WHITELIST

# View bot logs
docker-compose logs -f | grep telegram
```

### Website not accessible
```bash
# Check if port 8000 is exposed
docker ps

# Check if container is running
docker-compose ps

# Check health
curl http://localhost:8000/health
```

## Security Recommendations

1. **Use whitelist**: Always set TELEGRAM_WHITELIST in production
2. **Use HTTPS**: Always use SSL/TLS in production (via Nginx/Traefik)
3. **Secure API keys**: Never commit .env file to git
4. **Regular updates**: Keep Docker images updated
5. **Backup data**: Regularly backup recipe volumes
6. **Monitor logs**: Set up log monitoring for errors

## Performance Tuning

### Increase Resources

Edit docker-compose.yml:

```yaml
services:
  recipe-server:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
```

### Optimize Hugo Build

For faster builds, reduce minification in production if needed:

```bash
# Inside container
hugo --gc  # Without --minify
```

## Monitoring

### Health Check
```bash
# Check container health
docker inspect --format='{{.State.Health.Status}}' recipe-server
```

### Resource Usage
```bash
# Monitor resources
docker stats recipe-server
```

## Support

For issues or questions:
1. Check logs: `docker-compose logs -f`
2. Verify environment variables
3. Check Docker and Docker Compose versions
4. Review this deployment guide
