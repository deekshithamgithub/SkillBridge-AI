"""
Test setup. This runs BEFORE the app is imported, so tests can never touch your real
database (Neon) or call the Gemini API, whatever is in your .env file.
"""
import os
import tempfile

_tmp_dir = tempfile.mkdtemp(prefix="skillbridge_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_dir}/test.db"   # throw-away database
os.environ["SECRET_KEY"] = "test-secret-key-not-used-anywhere-else"
os.environ["GEMINI_API_KEY"] = ""                              # force the built-in roadmap
os.environ["ALLOWED_ORIGINS"] = "https://demo.example.com"
os.environ["ROLES_PATH"] = f"{_tmp_dir}/roles_not_built.json"   # does not exist unless a test builds one

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database():
    # safety net: refuse to run against anything except a local SQLite file
    assert str(engine.url).startswith("sqlite"), "Tests must never run against a real database"
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    auth._FAILS.clear()
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def user(client):
    """A registered user: returns (auth headers, email)."""
    r = client.post("/auth/register", json={"email": "priya@mail.com", "password": "correct horse"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}, "priya@mail.com"


SAMPLE_RESUME = (
    "Priya Sharma priya@mail.com +91 98765 43210 linkedin.com/in/priya github.com/priya\n"
    "Education\nB.Tech Computer Science 2025\n"
    "Experience\nData Science Intern. Built a churn model using Python, Pandas and sklearn that improved "
    "accuracy by 12%. Automated weekly reports with SQL, reducing manual work by 6 hours per week.\n"
    "Projects\nDeveloped REST APIs with Flask serving 500+ users and deployed them using Docker. "
    "Designed a dashboard with matplotlib to analyze 10000 records. Implemented a recommender and "
    "optimized training time by 30%.\n"
    "Skills\nPython, SQL, Git, ML, Flask, Docker, matplotlib, pandas\n"
    "Achievements\nWon a college hackathon among 200 teams. Completed a data analytics certification.\n"
)