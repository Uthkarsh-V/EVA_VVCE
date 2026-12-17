# E.V.A — Educational Virtual Assistant (VVCE CSE AI & ML)

A complete, Python-core campus AI and academic management platform built for **Vidyavardhaka College of Engineering (VVCE), Mysuru — Dept. of CSE (AI & ML)**.

E.V.A enforces **retrieval-layer Role-Based Access Control (RBAC)** across four stakeholder tiers (**Student**, **Staff**, **Management**, and **Parent**) so a lower-privilege tier cannot prompt-inject or retrieve another tier's data.

---

## Core Tech Stack
- **Backend Core:** Python 3.13, FastAPI, Pydantic v2, Uvicorn
- **Database:** SQLAlchemy 2.0 ORM with **SQLite** (`eva_vvce.db`) out of the box + complete **Supabase / PostgreSQL** schema with Row-Level Security (`supabase/schema.sql`)
- **Security & Auth:** Argon2id password hashing (`argon2-cffi`), HS256 JWT (`PyJWT`), Retrieval-Layer RBAC Gate, Prompt-Injection & Cross-USN Guard, SQL Audit Log
- **AI / NLP Engine:** Hybrid Deterministic + TF-IDF Cosine Intent Classifier (`scikit-learn`), Hybrid BM25 + TF-IDF Cosine RAG with mandatory citations, Optional Groq/OpenAI LLM fallback (always explicitly labelled `AI-Generated Fallback`)
- **Frontend:** Responsive dark-mode Single-Page Web Application served by FastAPI (`app/templates/index.html`, `app/static/css/styles.css`, `app/static/js/app.js`)
- **Testing:** `pytest` adversarial RBAC battery + feature & E2E HTTP suite

---

## Quick Start (Windows PowerShell / Terminal)

```powershell
# 1. Install dependencies (if not already installed)
pip install -r requirements.txt

# 2. Launch E.V.A (auto-creates SQLite DB and seeds VVCE AIML data)
python run.py
```

Open **http://127.0.0.1:8000** in your browser.
API docs (Swagger): **http://127.0.0.1:8000/docs**

### Running Tests
```powershell
pytest -v
```

---

## Demo Accounts (Pre-seeded VVCE AIML Data)
| Role | Username | Password | Scope |
|---|---|---|---|
| **Student** | `uthkarsh` | `student123` | USN `4VV24CI172`, Section A (also `aashsish`, `chandan`) |
| **Staff + Senior Prof** | `prof_seema` | `staff123` | Staff studio, attendance/marks, material upload, guide approval |
| **Management** | `hod_aiml` | `mgmt123` | Read-only aggregated analytics, NBA/NAAC report, timetable gen, audit logs |
| **Parent** | `parent_uthkarsh` | `parent123` | Linked strictly to `4VV24CI172`, Kannada/Hindi/English WhatsApp loop |

---

## Switching to Supabase (PostgreSQL)
1. Copy `.env.example` to `.env` (or connect directly inside the live website via the top-right **Connect Supabase** button when signed in as Faculty/Management).
2. Open your Supabase project → **SQL Editor** and run `supabase/schema.sql`.
3. Set `DATABASE_URL` in `.env` to your Supabase Session Pooler Postgres URI:
   ```env
   DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
   ```
4. Restart `python run.py` — SQLAlchemy automatically uses Supabase Postgres and seeds initial data if empty.

---

## Cloud Deployment for a Permanent Live Weblink (Render / Railway / Docker)
1. Push this project folder to a GitHub repository.
2. **Option A — Render (Free Web Service using `render.yaml`)**:
   - Go to [Render Dashboard](https://dashboard.render.com) → **New + → Blueprint** (or **Web Service**) and select your GitHub repo.
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Add `DATABASE_URL` (your Supabase Session Pooler URI) under **Environment Variables** for persistent cloud data.
   - Render gives you a permanent HTTPS URL like `https://eva-vvce-aiml.onrender.com`.
3. **Option B — Docker / Railway**:
   - Deploy directly via the included `Dockerfile` or `Procfile`.
