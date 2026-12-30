import os

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth
from app import db as store
from app.ai import make_roadmap
from app.database import Base, engine, get_db
from app.extractor import SKILLS, extract_skills, read_pdf
from app.matcher import rank_jobs, skills_to_learn_first
from app.models import User
from app.resume import analyze_resume
from app import roles as role_db
from app import ai_roles

app = FastAPI(title="SkillBridge AI v3")
Base.metadata.create_all(engine)  # creates the tables on first start

ORIGINS = [
    o.strip().rstrip("/")
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


def build_response(text: str, user, db: Session):
    detected = extract_skills(text)
    learned = store.get_learned(db, user.id) if user else set()
    user_skills = detected | learned

    matches = rank_jobs(user_skills, text)
    if user and matches:
        store.save_analysis(db, user.id, matches[0]["title"], matches[0]["match_percent"], user_skills)

    words = len(text.split())
    return {
        "logged_in": user is not None,
        "detected_skills": sorted(detected),
        "learned_skills": sorted(learned),
        "top_matches": matches,
        "learn_first": skills_to_learn_first(matches)[:6],
        "resume": analyze_resume(text, detected) if words >= 60 else None,
        "source_text": text[:8000],
    }


class TextInput(BaseModel):
    text: str


class AuthInput(BaseModel):
    email: str
    password: str


class ToggleInput(BaseModel):
    skill: str

class AiRoleInput(BaseModel):
    role: str


class RoadmapInput(BaseModel):
    job_title: str
    have: list[str] = []
    missing: list[str]
    weeks: int = 4


@app.get("/")
def home():
    return {"message": "SkillBridge AI v3 is running"}


# ---------- accounts ----------
@app.post("/auth/register")
def register(body: AuthInput, db: Session = Depends(get_db)):
    email = auth.normalize_email(body.email)
    auth.validate_credentials(email, body.password)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="This email is already registered. Try logging in.")
    user = User(email=email, password_hash=auth.hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two requests registering the same email at once
        db.rollback()
        raise HTTPException(status_code=409, detail="This email is already registered. Try logging in.")
    return {"token": auth.create_token(user.id), "email": user.email}


@app.post("/auth/login")
def login(body: AuthInput, db: Session = Depends(get_db)):
    email = auth.normalize_email(body.email)
    auth.check_rate_limit(email)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        auth.fake_verify(body.password)
        ok = False
    else:
        ok = auth.verify_password(body.password, user.password_hash)
    if not ok:
        auth.record_failure(email)
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    auth.clear_failures(email)
    return {"token": auth.create_token(user.id), "email": user.email}


@app.get("/auth/me")
def me(user: User = Depends(auth.require_user)):
    return {"email": user.email}


@app.delete("/auth/me")
def delete_me(user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    store.delete_user(db, user.id)
    return {"deleted": True}
# ---------- job roles from any field (O*NET) ----------
# ---------- job roles from any field (O*NET) ----------
def _role_index():
    try:
        return role_db.get_index()
    except role_db.RolesUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


def _find_role(code: str, db: Session):
    if code.startswith("ai:"):  # AI-generated profiles live in the database, not in the O*NET file
        return ai_roles.get_cached(db, code)
    return _role_index().get(code)


@app.get("/roles/search")
def roles_search(q: str = "", limit: int = 8):
    return {"results": _role_index().search(q, max(1, min(limit, 20)))}


@app.post("/roles/recommend")
def roles_recommend(body: TextInput, limit: int = 6):
    return {"results": _role_index().recommend(body.text, max(1, min(limit, 12)))}


@app.post("/roles/ai-profile")
def roles_ai_profile(body: AiRoleInput, db: Session = Depends(get_db)):
    try:
        profile, cached = ai_roles.generate_profile(db, body.role)
    except ai_roles.AIError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    return {**profile, "cached": cached}


@app.get("/roles/{code}")
def role_detail(code: str, db: Session = Depends(get_db)):
    role = _find_role(code, db)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return {**role, "job_titles": role.get("job_titles", [])[:12]}


@app.post("/roles/{code}/compare")
def role_compare(code: str, body: TextInput, db: Session = Depends(get_db)):
    role = _find_role(code, db)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return role_db.compare_software(role, body.text)

# ---------- analysis (works for guests; logged-in users also get saved progress) ----------
@app.post("/analyze/text")
def analyze_text(body: TextInput, user=Depends(auth.optional_user), db: Session = Depends(get_db)):
    return build_response(body.text, user, db)


@app.post("/analyze/resume")
async def analyze_resume_pdf(file: UploadFile = File(...), user=Depends(auth.optional_user),
                             db: Session = Depends(get_db)):
    return build_response(read_pdf(file.file), user, db)


# ---------- progress (login required) ----------
@app.post("/progress/toggle")
def progress_toggle(body: ToggleInput, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    if body.skill not in SKILLS:
        raise HTTPException(status_code=400, detail="Unknown skill")
    return {"learned": sorted(store.toggle_learned(db, user.id, body.skill))}


@app.get("/progress")
def progress(user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return {"learned": sorted(store.get_learned(db, user.id)), "history": store.get_history(db, user.id)}


@app.post("/ai/roadmap")
def ai_roadmap(body: RoadmapInput):
    try:
        return {"roadmap": make_roadmap(body.job_title, body.have, body.missing, body.weeks)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI error: {e}")