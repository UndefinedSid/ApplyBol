# ApplyBol — Voice-First Off-Campus Job Application Copilot for Bharat

> Speak naturally in **English, Hinglish, or regional languages** to build a structured career profile and autofill off-campus job applications (Google Forms, Workday, LinkedIn Easy Apply, Superset) with **hybrid ML + grounded AI**.

---

## Architecture

```text
Browser / Chrome Extension (Manifest V3) OR Web Copilot (GET /)
        │
        ▼
FastAPI Backend (backend/)
  ├── POST /api/v1/onboard/voice   ──► ASRService (Mock / Groq Whisper / faster-whisper)
  ├── POST /api/v1/onboard/text    ──► ProfileExtractorService (JSON Schema + Pydantic)
  ├── POST /api/v1/form/map        ──► Stage 1: Scikit-learn TF-IDF Cosine Similarity (<10ms)
  └── POST /api/v1/form/map-voice  ──► Stage 2: Grounded LLM Tailoring (open-ended only)
        │
        ▼
MySQL 8.0 (Docker) / SQLite (Zero-config local dev)
  ├── user_profiles
  ├── voice_onboarding_logs
  └── form_mapping_logs ──► Streamlit Telemetry Dashboard (dashboard/app.py)
```

---

## 1. Quick Start (Zero API Keys Required)

ApplyBol starts out of the box in **Demo Mode (`mock`)** with **no `.env` file** and **no secret keys** required.

### Option A: One-Command Docker Compose (Backend + MySQL 8.0)
```bash
docker compose up --build
```
- **Web App:** `http://localhost:8000/`
- **Swagger API Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

### Option B: Local Development (`uv`)
```bash
# 1. Start FastAPI backend (SQLite)
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000

# 2. (Optional) Start Streamlit Telemetry Dashboard in another terminal
cd dashboard
uv venv && uv pip install -r requirements.txt
.venv/bin/streamlit run app.py
```
- **Web App:** `http://127.0.0.1:8000/`
- **Dashboard:** `http://localhost:8501`

### Option C: Full Production Stack (MySQL + FastAPI + Streamlit + Nginx)
```bash
docker compose -f docker-compose.prod.yml up -d --build
```
- **Web App & API:** `http://localhost/`
- **Dashboard:** `http://localhost/dashboard/`

---

## 2. Using Real Voice AI (Real-Life Job Applications)

To switch from `mock` mode to **live Hinglish/English Whisper ASR + LLM tailoring**:

1. Copy `.env.example` to `backend/.env`:
   ```env
   ASR_PROVIDER=groq
   LLM_PROVIDER=groq
   GROQ_API_KEY=your_groq_api_key
   LLM_API_KEY=your_groq_api_key
   LLM_MODEL=llama-3.3-70b-versatile
   ```
   *(You can also set `ASR_PROVIDER=faster_whisper` for offline PyTorch/CTranslate2 inference.)*

2. **Load the Chrome Extension (`extension/`):**
   - Open `chrome://extensions` in Chrome → enable **Developer mode** → click **Load unpacked** → select `extension/`.
   - Click the **ApplyBol** extension icon → complete **Step 1 (Voice Onboarding)** once.
   - Open any job portal (or `extension/demo_form.html`), click the floating **ApplyBol Mic** button (bottom-right), speak your intent (e.g., *"Fill my basic details and tailor PipelineIQ for this backend role"*), review the `ML` / `AI Tailored` fields, and click **Fill All Approved**.

---

## 3. Database Details

| Environment | Engine | Connection String |
| :--- | :--- | :--- |
| Local Dev / Render Free | SQLite | `sqlite:///./applybol.db` |
| Docker Compose / Prod | MySQL 8.0 | `mysql+pymysql://applybol:applybol_password@mysql:3306/applybol` |

Tables are auto-created on startup via SQLAlchemy (`init_db()`):
- `user_profiles`: Stores validated `profile_json` and `raw_transcript` per `user_id`.
- `voice_onboarding_logs`: Records `asr_provider`, `extractor_provider`, `asr_latency_ms`, and `extraction_latency_ms`.
- `form_mapping_logs`: Records `ml_mapped_count`, `llm_mapped_count`, and `mapping_latency_ms` per form fill.

---

## 4. Tests & ML Benchmark

```bash
cd backend
uv run pytest -v
uv run python -m app.eval.benchmark
```
- **Test Suite:** 9 unit & integration tests covering `/`, `/health`, voice/text onboarding, hybrid ML/LLM mapping, `max_length` enforcement, and error handling.
- **ML Benchmark:** Evaluates Stage-1 TF-IDF vs. Stage-2 routing across 15 real-world portal fields (Google Forms, Superset, Workday, LinkedIn).

---

## 5. Cloud Deployment (Render / AWS EC2)

- **Render:** Connect this repository using [`render.yaml`](render.yaml) (Blueprint) — deploys automatically with dynamic `$PORT` binding and `/health` checks.
- **AWS EC2:** Run `docker compose -f docker-compose.prod.yml up -d --build` behind [`infra/nginx/applybol.conf`](infra/nginx/applybol.conf) and enable HTTPS via Certbot (`sudo certbot --nginx -d your-domain.com`) so browser `MediaRecorder` works on production origins.
