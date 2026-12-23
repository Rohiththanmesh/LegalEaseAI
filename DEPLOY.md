# Deploying LegalEaseAI

LegalEaseAI ships ready for **Vercel (frontend) + Render (backend)** or a **self-hosted Docker Compose** server.

> **Security Note:** Never reuse local dev secrets or an API key pasted into chat. Rotate `GEMINI_API_KEY` and generate fresh random secrets before going live.

---

## Generate Production Secrets

```bash
# JWT_SECRET_KEY & AUTH_SECRET
python -c "import secrets; print(secrets.token_hex(32))"

# ENCRYPTION_MASTER_KEY (must be 32-byte URL-safe base64)
python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

---

## Option 1: Vercel (Frontend) + Render (Backend) — Recommended

### 1. Deploy Backend on Render
1. Push your repo to GitHub (`https://github.com/Rohiththanmesh/LegalEaseAI`).
2. In Render → **New** → **Blueprint**, select the repo (`render.yaml` is detected automatically).
3. Ensure the `pgvector` extension is enabled on your Postgres database:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```
4. Fill in the prompted environment variables:
   - `ENCRYPTION_MASTER_KEY` (same value on `legalease-api` and `legalease-worker`)
   - `DATABASE_URL` (`postgresql+asyncpg://...` matching `DATABASE_SYNC_URL`)
   - `GEMINI_API_KEY` (use a fresh rotated key)
   - `S3_ENDPOINT_URL`, `S3_PUBLIC_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET_NAME` (AWS S3, Cloudflare R2, or Backblaze B2)
   - `FRONTEND_URL` & `CORS_ORIGINS` (your Vercel URL, e.g. `https://legalease-ai.vercel.app`)
5. Deploy and verify `https://<your-api>.onrender.com/healthz` returns `{"status":"ok"}`.

### 2. Deploy Frontend on Vercel
1. In Vercel → **Add New Project**, import `Rohiththanmesh/LegalEaseAI`.
2. Set **Root Directory** to `frontend`.
3. Add environment variables:
   - `NEXT_PUBLIC_API_URL` = `https://<your-api>.onrender.com`
   - `INTERNAL_BACKEND_URL` = `https://<your-api>.onrender.com`
   - `AUTH_SECRET` = freshly generated secret
   - `AUTH_URL` = `https://<your-app>.vercel.app`
   - `AUTH_TRUST_HOST` = `true`
   - Optional: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
4. Click **Deploy**.
5. Once live, update `FRONTEND_URL` and `CORS_ORIGINS` on Render to match your Vercel URL.

---

## Option 2: Docker Compose (VPS / Ubuntu Server)

```bash
git clone https://github.com/Rohiththanmesh/LegalEaseAI.git
cd LegalEaseAI
cp .env.example .env
# Edit .env with strong secrets, domain URLs, GEMINI_API_KEY, and SMTP credentials
docker compose up -d --build
# Optional ClamAV malware scanning (~1 GB RAM):
# docker compose --profile security up -d --build
```

Put `infra/nginx/nginx.conf` behind HTTPS (Caddy, Certbot/Let's Encrypt, or Cloudflare) and point your domain at the server.

---

## Pre-Flight Checklist
- [ ] `APP_ENV=production` (startup refuses insecure default secrets automatically)
- [ ] Fresh `JWT_SECRET_KEY`, `AUTH_SECRET`, `ENCRYPTION_MASTER_KEY`
- [ ] Rotated `GEMINI_API_KEY`
- [ ] `CORS_ORIGINS` restricted strictly to your production frontend origin
- [ ] Private S3/R2 bucket with no public read access
- [ ] HTTPS enabled on both frontend and backend URLs
- [ ] Verify `/healthz`, login, upload, Summary, High-risk filter, Cited Q&A, Deadlines `.ics`, and PDF export
