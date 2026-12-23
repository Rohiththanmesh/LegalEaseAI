# LegalEaseAI

**LegalEaseAI** helps non-lawyers understand legal agreements and contracts. Upload digital or scanned PDFs, DOCX, TXT, or images to extract clauses, read plain-English explanations, track deadlines & reminders, export PDF summaries, and ask grounded questions backed by exact inline source citations.

> **Disclaimer:** Informational only, not legal advice. Consult a qualified lawyer for important decisions.

---

## Architecture

```mermaid
flowchart LR
    U[Browser / Next.js + Auth.js v5] -->|JWT| API[FastAPI Async API]
    API -->|AES-256-GCM Envelope Crypto| S3[(MinIO / S3)]
    API -->|Read/Write| PG[(PostgreSQL 16 + pgvector + FTS)]
    API -->|Enqueue| R[(Redis)]
    R --> W[Celery Worker]
    R --> B[Celery Beat Reminders]
    B -->|SMTP| MP[Mailpit / SMTP]
    W -->|Decrypt + Parse / OCRmyPDF| P[Parser + Normalized BBoxes]
    P --> C[Clause Segmenter + Cross-Refs]
    C -->|Optional PII Redaction| LLM[LLM Wrapper: Gemini / OpenAI / Anthropic]
    C --> D[Deadlines & Relative Date Math]
    C --> EMB[Embeddings: Gemini / Local BGE]
    EMB --> PG
    U -->|Cited Q&A| API
    API -->|Hybrid FTS + Vector + RRF + Rerank| PG
    API -->|Strict JSON Schema| LLM
    LLM --> V[Deterministic Verifier]
    V -->|Audit Log| PG
    V -->|Inline Citations + Flags| U
```

---

## Quick Start (Without Docker — Local Standalone Mode)

You can run LegalEaseAI on Windows with just **Python 3.12** and **Node.js 22 LTS** (no Postgres, Redis, MinIO, or Docker needed):
- Uses SQLite (`backend/legalease.db`) with BM25 lexical + Python cosine-similarity hybrid search
- Uses AES-256-GCM encrypted local disk storage (`backend/local_storage/`)
- Runs parsing, clause analysis, indexing, and deadline extraction inline in background threads

```powershell
# 1. Backend
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-local.txt
copy .env.local.example .env      # optionally add GEMINI_API_KEY
python scripts/seed.py
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 2. Frontend (separate terminal)
cd frontend
npm install
npm run dev
```
Or run `.\scripts\run_local.ps1` from the project root after installing dependencies.

---

## Quick Start (Docker Desktop)

1. **Copy environment template**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` to set:
   - `JWT_SECRET_KEY`, `AUTH_SECRET`, and a 32-byte base64 `ENCRYPTION_MASTER_KEY`
   - `GEMINI_API_KEY` (default LLM & embeddings; local `sentence-transformers` fallback is wired if unset)
   - Optional: `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` to enable Google OAuth

2. **Start all services**
   ```bash
   docker compose up --build
   ```
   To also enable the **ClamAV** malware scanner container (`~1 GB RAM`):
   ```bash
   # In .env, set MALWARE_SCAN_PROVIDER=clamav
   docker compose --profile security up --build
   ```

3. **Access local services**
   - **Frontend (Next.js):** http://localhost:3000
   - **FastAPI OpenAPI Docs (Swagger):** http://localhost:8000/docs
   - **MinIO Console:** http://localhost:9001 (`minioadmin` / `minioadmin_dev_password`)
   - **Mailpit Email UI:** http://localhost:8025

4. **Seed demo user & sample contracts**
   ```bash
   docker compose exec api python scripts/seed.py
   ```
   Demo credentials: `demo@legalease.ai` / `DemoPass123!`

---

## Testing & Evaluation

### Unit & Integration Tests
```bash
# Unit tests (parsing, clause segmentation, cross-refs, relative dates, verifier, PII)
docker compose exec api pytest tests/unit

# End-to-end integration test (requires running Docker services)
docker compose exec -e RUN_INTEGRATION_TESTS=1 api pytest tests/integration
```

### Retrieval & Anti-Hallucination Evaluation
```bash
# Offline deterministic retrieval Recall@3 benchmark (no API key required)
docker compose exec api python eval/evaluate.py --offline

# Live grounded Q&A benchmark (citation accuracy, refusal rate, hallucination rate)
docker compose exec api python eval/evaluate.py --base-url http://api:8000 --email demo@legalease.ai --password DemoPass123!
```

---

## Key Features & Safeguards

- **Upload & OCR:** Multi-file drag-and-drop for PDF, scanned PDF, DOCX, TXT, PNG, JPG, TIFF. Per-page digital-vs-OCR detection via PyMuPDF + `pdfplumber` + pluggable OCR (`tesseract`/`ocrmypdf` default, `azure_di`, `aws_textract`). Stores normalized bounding boxes & flags low-confidence pages.
- **Clauses & Plain Language:** Hierarchy-aware clause segmentation, cross-reference resolver (`Clause 9`, `Section 4.2`, `Article III`), 14-tag classification, structured field extraction, grade-8 plain-English explanation, risk flags, and side-by-side original vs. simplified toggle.
- **Hybrid Cited Q&A:** Postgres full-text (`ts_rank_cd`) + `pgvector` cosine similarity fused with RRF and reranked (`local` cross-encoder / Cohere / lexical fallback). Inline `[1][2]` citations scroll the PDF viewer and highlight the exact passage.
- **Mandatory Anti-Hallucination Layer:** Strict JSON schema `{answer, claims, confidence, not_found}`. Verifier checks chunk ID validity, verbatim quote existence, and exact match of numbers, dates, and party names. Drops unsupported claims, returns `"I couldn't find this in your document"` when ungrounded, flags low OCR/ambiguous/jurisdiction-dependent terms, attaches disclaimer, and logs every query to `audit_logs`.
- **Deadlines, Reminders & Export:** Extracts dates/notice periods/recurring obligations, computes absolute dates with visible calculation formulas, offers List & Calendar views, `.ics` export, hourly Celery Beat email reminders (Mailpit/SMTP), and downloadable WeasyPrint PDF summaries.
- **Security & Privacy:** AES-256-GCM envelope encryption at rest, per-user isolation, HMAC-signed short-lived file preview URLs, magic-byte/MIME validation, opt-in ClamAV profile, reversible PII redaction before LLM calls, rate limiting, and permanent account/data deletion.

---

## Project Layout

```text
LegalEaseAI/
├── docker-compose.yml
├── .env.example
├── infra/          # postgres init, minio init, nginx config, Dockerfiles
├── backend/        # FastAPI async API, Alembic migrations, OCR, RAG, verifier, Celery, tests, eval
└── frontend/       # Next.js 15 App Router, Auth.js v5, PDF.js workspace, Tailwind + UI components
```

## Notes
- **MVP Scope:** Two-document comparison was intentionally omitted to keep the initial release focused.
- **Auth.js Version:** Uses **Auth.js v5 (`next-auth@5.0.0-beta.25`)**, the current App Router release.
- **Local ML Optional Extra:** `sentence-transformers` is wired as fallback for embeddings and reranking; install with `pip install ".[local-ml]"` if running without Gemini/Cohere keys.
