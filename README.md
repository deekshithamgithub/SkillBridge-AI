# SkillBridge AI

![CI](https://github.com/deekshithamgithub/SkillBridge-AI/actions/workflows/ci.yml/badge.svg)

Career gap analysis for **any field**. Upload a resume, see which roles fit, what each role needs, and track your progress as you learn.

**Live demo:** YOUR-VERCEL-LINK
*(The backend runs on free hosting and may take about a minute to wake up on the first visit.)*

![Analysis](docs/analysis.png)
![Role explorer](docs/explorer.png)

## Features
- **Resume analysis** from PDF or text: skill extraction with alias handling (`sklearn` → scikit-learn), an ATS-style resume score with tips, and detection of hidden hyperlinks inside PDFs
- **Tech job matching** from real job postings: weighted core vs nice-to-have skills, partial credit for related skills, blended with TF-IDF text similarity, plus a skill-gap radar chart
- **Explore any job role**: search ~900 occupations from O*NET (typo-tolerant, alternate titles like "RN") to see key skills, knowledge areas, and tools, and compare the tools with your resume
- **Roles that fit your resume** across all fields, with the reasons (job titles and tools found)
- **AI profiles** (Gemini) for roles O*NET does not cover, clearly labeled, cached, with a daily limit
- **Accounts**: bcrypt password hashing, JWT sessions, login rate limiting, per-user history and learned-skill tracking; guests can still analyze resumes
- **AI learning roadmaps** with a rule-based fallback when the AI is unavailable
- **116 automated tests** (pytest) and a GitHub Actions pipeline

## Architecture
```mermaid
flowchart LR
  U[Browser: React + Recharts] -->|REST/JSON| A[FastAPI]
  A --> E[Skill extractor]
  A --> M[Job matcher: weighted skills + TF-IDF]
  A --> R[Resume scorer]
  A --> O[O*NET role index: search + recommend]
  A --> D[(Postgres / SQLite)]
  A --> G[Gemini: roadmaps + AI role profiles]
```

## Tech stack
React, Vite, Recharts · FastAPI, SQLAlchemy, scikit-learn, pdfplumber · PostgreSQL (Neon) / SQLite · pytest, GitHub Actions · Render + Vercel

## Run locally
```bash
# backend
cd backend
python -m venv venv && venv\Scripts\activate      # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# frontend (new terminal)
cd frontend
npm install
npm run dev
```
Create `backend/.env` (never commit it):

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs login tokens (generate with `python -c "import secrets; print(secrets.token_hex(32))"`) |
| `DATABASE_URL` | Optional. A Postgres URL; defaults to a local SQLite file |
| `GEMINI_API_KEY` | Optional. Enables AI roadmaps and AI role profiles |
| `GEMINI_MODEL` | Optional. Overrides the default Gemini model |
| `ALLOWED_ORIGINS` | Frontend URL(s) allowed by CORS in production |

Run the tests: `cd backend && pip install -r requirements-dev.txt && pytest -q`

### Rebuilding the role data
`backend/data/roles.json` is built from the O*NET CSV files:
`python scripts/build_roles.py <folder with the O*NET CSV files>`

## Data and licenses
- Job role data (skills, knowledge, tools) is derived from the
  [O*NET 31.1 Database](https://www.onetcenter.org/database.html) by the U.S. Department of Labor,
  Employment and Training Administration (USDOL/ETA), used under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). O*NET® is a trademark of USDOL/ETA.
  SkillBridge AI has summarized and filtered this information; USDOL/ETA has not approved, endorsed, or tested these modifications.
- Tech role skill profiles in `backend/data/jobs.json` are derived from the
  [LinkedIn Job Postings (2023 - 2024)](https://www.kaggle.com/datasets/arshkon/linkedin-job-postings)
  dataset by Arsh Koneru, licensed CC BY-SA 4.0. The derived file contains only aggregated skill statistics,
  not the original postings, and is shared under the same license.

## Design decisions and limitations
- Matching and recommendation weights (core skill = 2x, related skill = 0.5, resume-to-role blend 40/35/25) are hand-set baselines, not learned from data.
- Skill extraction is dictionary-based, so skills missing from `skills.json` are invisible to it.
- O*NET describes US occupations; some local job titles may map to a nearby US title.
- AI-generated role profiles can be wrong; they are labeled and cached.
- Login tokens are stored in `localStorage`, and there is no email verification or password reset yet.

## Project structure
```
backend/   FastAPI app, matching logic, importers (scripts/), tests/
frontend/  React app
docs/      screenshots
```