import io

import jwt
import pytest
from datetime import datetime, timedelta, timezone
from reportlab.pdfgen import canvas
from sqlalchemy import text

from app import auth
from app.database import engine
from tests.conftest import SAMPLE_RESUME


# ---------- basics ----------
def test_home(client):
    assert client.get("/").json()["message"].startswith("SkillBridge AI")


def test_cors_allows_configured_origin_only(client):
    ok = client.options("/auth/login", headers={
        "Origin": "https://demo.example.com", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type"})
    assert ok.headers["access-control-allow-origin"] == "https://demo.example.com"
    bad = client.options("/auth/login", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_roadmap_falls_back_to_built_in_generator(client):
    r = client.post("/ai/roadmap", json={"job_title": "Backend Developer", "have": ["python"],
                                         "missing": ["docker", "sql", "git"]})
    assert r.status_code == 200
    assert "Week 1" in r.json()["roadmap"] and "docker" in r.json()["roadmap"]


# ---------- registration ----------
@pytest.mark.parametrize("email, password", [
    ("not-an-email", "password123"),
    ("a@b.com", "short"),
    ("a@b.com", "x" * 73),
])
def test_register_rejects_invalid_input(client, email, password):
    assert client.post("/auth/register", json={"email": email, "password": password}).status_code == 400


def test_register_normalizes_email_and_rejects_duplicates(client):
    r = client.post("/auth/register", json={"email": "  Priya@Mail.com ", "password": "correct horse"})
    assert r.status_code == 200 and r.json()["email"] == "priya@mail.com"
    dup = client.post("/auth/register", json={"email": "PRIYA@mail.com", "password": "another pass"})
    assert dup.status_code == 409


def test_password_is_stored_as_a_bcrypt_hash(user):
    with engine.connect() as conn:
        stored = conn.execute(text("select password_hash from users")).scalar()
    assert stored.startswith("$2") and "correct horse" not in stored


# ---------- login ----------
def test_login_works_and_is_case_insensitive(client, user):
    r = client.post("/auth/login", json={"email": "PRIYA@MAIL.COM", "password": "correct horse"})
    assert r.status_code == 200 and "token" in r.json()


def test_wrong_password_and_unknown_email_give_the_same_error(client, user):
    wrong = client.post("/auth/login", json={"email": "priya@mail.com", "password": "wrong password"})
    ghost = client.post("/auth/login", json={"email": "ghost@mail.com", "password": "whatever123"})
    assert wrong.status_code == ghost.status_code == 401
    assert wrong.json()["detail"] == ghost.json()["detail"]


def test_login_is_rate_limited_after_five_failures(client, user):
    for _ in range(5):
        client.post("/auth/login", json={"email": "priya@mail.com", "password": "bad password"})
    blocked = client.post("/auth/login", json={"email": "priya@mail.com", "password": "correct horse"})
    assert blocked.status_code == 429


# ---------- tokens ----------
def test_me_requires_a_valid_token(client, user):
    headers, email = user
    assert client.get("/auth/me", headers=headers).json() == {"email": email}
    assert client.get("/auth/me").status_code == 401


def test_tampered_expired_and_forged_tokens_are_rejected(client, user):
    headers, _ = user
    token = headers["Authorization"].split()[1]
    expired = jwt.encode({"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         auth.SECRET_KEY, algorithm="HS256")
    forged = jwt.encode({"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(days=1)},
                        "some-other-secret", algorithm="HS256")
    for bad in (token[:-3] + "abc", expired, forged):
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401


# ---------- guests vs users ----------
def test_guest_can_analyze_but_not_save_progress(client):
    r = client.post("/analyze/text", json={"text": SAMPLE_RESUME}).json()
    assert r["logged_in"] is False and r["top_matches"]
    assert client.post("/progress/toggle", json={"skill": "pytorch"}).status_code == 401
    assert client.get("/progress").status_code == 401


def test_learning_skills_updates_progress_and_history(client, user):
    headers, _ = user
    first = client.post("/analyze/text", json={"text": SAMPLE_RESUME}, headers=headers).json()
    assert first["logged_in"] is True

    assert client.post("/progress/toggle", json={"skill": "hacking"}, headers=headers).status_code == 400
    learned = client.post("/progress/toggle", json={"skill": "pytorch"}, headers=headers).json()["learned"]
    assert learned == ["pytorch"]

    second = client.post("/analyze/text", json={"text": first["source_text"]}, headers=headers).json()
    assert "pytorch" in second["learned_skills"]
    assert second["top_matches"][0]["match_percent"] >= first["top_matches"][0]["match_percent"]

    progress = client.get("/progress", headers=headers).json()
    assert progress["learned"] == ["pytorch"] and len(progress["history"]) == 2

    again = client.post("/progress/toggle", json={"skill": "pytorch"}, headers=headers).json()["learned"]
    assert again == []   # toggling twice unlearns


def test_users_cannot_see_each_others_data(client, user):
    headers, _ = user
    client.post("/progress/toggle", json={"skill": "docker"}, headers=headers)
    client.post("/analyze/text", json={"text": SAMPLE_RESUME}, headers=headers)

    other = client.post("/auth/register", json={"email": "other@mail.com", "password": "second user pw"}).json()
    data = client.get("/progress", headers={"Authorization": f"Bearer {other['token']}"}).json()
    assert data == {"learned": [], "history": []}


def test_pdf_upload_works_for_logged_in_users(client, user):
    headers, _ = user
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 800
    for line in SAMPLE_RESUME.split("\n"):
        c.drawString(30, y, line[:120])
        y -= 14
    c.save()
    r = client.post("/analyze/resume", headers=headers,
                    files={"file": ("cv.pdf", buf.getvalue(), "application/pdf")})
    assert r.status_code == 200
    assert r.json()["logged_in"] is True and "python" in r.json()["detected_skills"]


# ---------- deleting an account ----------
def test_deleting_an_account_removes_everything(client, user):
    headers, email = user
    client.post("/progress/toggle", json={"skill": "docker"}, headers=headers)
    client.post("/analyze/text", json={"text": SAMPLE_RESUME}, headers=headers)

    assert client.delete("/auth/me", headers=headers).status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 401
    with engine.connect() as conn:
        counts = [conn.execute(text(f"select count(*) from {t}")).scalar()
                  for t in ("users", "user_analyses", "user_learned")]
    assert counts == [0, 0, 0]
    # the same email can sign up again
    assert client.post("/auth/register", json={"email": email, "password": "fresh start pw"}).status_code == 200