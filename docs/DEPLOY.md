# Deploying FreeMeet Backend to the Cloud

This guide shows you how to run the FreeMeet backend as a cloud service so users don't have to install Python locally.

## What you'll get

- A public URL like `wss://your-app.railway.app` that your Chrome extension connects to
- The backend runs 24/7 on the cloud host
- Users just install the extension, paste the URL in settings, and start transcribing
- Scales automatically for multiple users (with limits depending on plan)

## Cost overview (updated for 2026)

| Provider | Cheapest CPU tier | Best for |
|----------|------------------|----------|
| **Railway** | ~$5/month (starter) | Easiest setup, recommended |
| **Render** | Free tier (spins down after 15min idle) or $7/mo | Solid free option for low traffic |
| **Fly.io** | ~$5/month shared-CPU | Fast cold starts globally |
| **DigitalOcean App Platform** | $5/month | Simple deployment |
| **RunPod (GPU)** | ~$0.20/hr spot | If you need `large-v3` + speaker separation |

**CPU is enough** for the `base` model and handles turn-taking meetings well. GPU only matters if you want `medium`/`large-v3` or real multi-speaker separation.

---

## Option 1: Railway (Recommended — 5 minutes)

Railway has the simplest deploy-from-GitHub flow.

### Steps

1. **Push this repo to GitHub** if you haven't already.

2. **Sign up at [railway.app](https://railway.app)** (GitHub OAuth, no credit card for the first $5 of free trial credit).

3. Click **New Project → Deploy from GitHub repo** and select your FreeMeet repo.

4. Railway will detect the `Dockerfile` automatically. Click **Deploy**.

5. **Wait 5-10 minutes** for the first build (downloads Whisper model).

6. Once deployed, click on the service → **Settings → Networking → Generate Domain**. You'll get a URL like `freemeet-backend-production.up.railway.app`.

7. **Test it** in your browser: `https://freemeet-backend-production.up.railway.app/health` should return JSON.

8. **Configure the extension:**
   - Click the FreeMeet icon in Chrome
   - Switch to **Cloud** tab
   - Paste: `wss://freemeet-backend-production.up.railway.app`
   - Click **Save**
   - Click **Test** — should say "Running"

9. **Optional hardening:** add environment variables in Railway → **Variables**:
   ```
   CORS_ORIGINS = https://meet.google.com,chrome-extension://YOUR_EXTENSION_ID
   WHISPER_MODEL = base
   ```

Done. Your Chrome extension now uses the cloud backend.

---

## Option 2: Render (Free tier available)

Good if you want a free tier for testing. Downside: free tier spins down after 15 minutes of inactivity, so the first chunk after idle is slow (~30s cold start).

1. **Sign up at [render.com](https://render.com)**.
2. **New → Web Service → Connect GitHub repo**.
3. Settings:
   - **Runtime:** Docker
   - **Branch:** main
   - **Region:** pick closest to your users
   - **Instance Type:** Free (for testing) or Starter ($7/mo for always-on)
4. Click **Create Web Service**.
5. Wait for build (~10 min first time).
6. Copy the `.onrender.com` URL, prefix with `wss://`, paste into extension popup.

---

## Option 3: Fly.io (Global edge, ~$5/mo)

Fast if you have users in multiple regions.

```bash
# Install flyctl: https://fly.io/docs/hands-on/install-flyctl/
fly auth login
cd /path/to/freemeet-transcriber
fly launch --dockerfile Dockerfile --no-deploy
# edit fly.toml if needed, then:
fly deploy
```

Fly gives you `your-app.fly.dev`. Use `wss://your-app.fly.dev` in the extension.

---

## Option 4: Self-host on a VPS (DigitalOcean / Hetzner / any Ubuntu box)

Most control, cheapest long-term.

```bash
# On your VPS (Ubuntu 22.04+):
sudo apt update && sudo apt install -y docker.io docker-compose-plugin nginx certbot python3-certbot-nginx

# Clone the repo
git clone https://github.com/YOUR_USERNAME/freemeet-transcriber.git
cd freemeet-transcriber

# Build and run
docker build -t freemeet .
docker run -d --name freemeet --restart unless-stopped -p 127.0.0.1:8000:8000 freemeet

# Set up nginx reverse proxy with SSL (replace YOUR_DOMAIN)
sudo tee /etc/nginx/sites-available/freemeet <<EOF
server {
    listen 80;
    server_name YOUR_DOMAIN;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$host;
        proxy_read_timeout 86400;
    }
}
EOF
sudo ln -s /etc/nginx/sites-available/freemeet /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# Get a free SSL cert
sudo certbot --nginx -d YOUR_DOMAIN
```

Use `wss://YOUR_DOMAIN` in the extension.

---

## Option 5: RunPod (for GPU — if you want the premium tier)

1. Sign up at [runpod.io](https://runpod.io) ($5-10 signup credits).
2. **Deploy → Pods → GPU Cloud → RTX 4090 Spot** (~$0.20/hr).
3. Choose **Custom Template** and point it to your Docker image:
   - Push your image to Docker Hub first: `docker push yourname/freemeet:latest`
   - Or use GitHub Container Registry
4. Set environment: `WHISPER_MODEL=large-v3`
5. Expose port 8000 as HTTPS.
6. Use the public endpoint URL in your extension: `wss://pod-id-8000.proxy.runpod.net`

---

## Securing your cloud backend

**Without any auth, anyone who finds your URL can use your backend and burn your hosting bill.** Minimum steps:

### Quick: CORS restriction
Set environment variable on the host:
```
CORS_ORIGINS = https://meet.google.com,chrome-extension://YOUR_EXTENSION_ID_HERE
```
This blocks browsers from other origins from calling your API. Not bulletproof (doesn't stop direct requests) but raises the bar.

### Better: API key auth (not yet implemented)
Add an API key check in `websocket_handler.py`. This is your homework — the current code doesn't have auth built in. Without it, your cloud endpoint is effectively open to the world.

---

## Monitoring costs

- **Railway/Render:** check dashboard weekly
- **RunPod:** set a spending limit in account settings
- **Self-hosted:** just a fixed monthly VPS bill

If your backend gets popular, switch to a **paid tier model** where users provide an API key. Otherwise you'll burn money fast on bandwidth + compute.

---

## Troubleshooting

**"WS not open" in extension:**
- Check the URL is correct in popup
- Visit `https://your-url/health` in browser — should return JSON
- Check Railway/Render logs for errors

**"CORS error" in browser console:**
- Set `CORS_ORIGINS` env var to include Meet and your extension origin
- Extension origin is `chrome-extension://EXTENSION_ID_HERE` — find it at `chrome://extensions`

**Slow first request after idle:**
- On free tiers, container sleeps. First request wakes it (~20-30s)
- Upgrade to always-on tier OR accept the cold start

**Out-of-memory on startup:**
- `medium` and `large-v3` models need 4-8 GB RAM
- Upgrade plan OR set `WHISPER_MODEL=base`
