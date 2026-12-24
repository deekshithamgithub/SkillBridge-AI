import pytest

from app import matcher
from app.matcher import _analyze_job, rank_jobs, skills_to_learn_first

JOB = {"id": 1, "title": "Test Role", "core": ["python", "sql"], "nice": ["docker"]}


def test_full_match_is_100_percent():
    r = _analyze_job({"python", "sql", "docker"}, JOB, semantic=0)
    assert r["skill_percent"] == 100.0
    assert r["missing_core"] == [] and r["missing_nice"] == []


def test_no_skills_is_zero_percent():
    r = _analyze_job(set(), JOB, semantic=0)
    assert r["skill_percent"] == 0.0
    assert r["missing_core"] == ["python", "sql"]


def test_core_skills_count_double():
    only_core = _analyze_job({"python"}, JOB, 0)["skill_percent"]    # 2 of 5 points
    only_nice = _analyze_job({"docker"}, JOB, 0)["skill_percent"]    # 1 of 5 points
    assert only_core == 40.0
    assert only_nice == 20.0


def test_related_skill_gives_half_credit():
    job = {"id": 2, "title": "DL", "core": ["pytorch"], "nice": []}
    r = _analyze_job({"tensorflow"}, job, 0)
    assert r["skill_percent"] == 50.0
    assert r["related"] == [{"need": "pytorch", "have": "tensorflow"}]
    assert r["skills"][0]["status"] == "related"


def test_final_score_blends_skill_fit_and_text_similarity():
    assert _analyze_job({"python", "sql", "docker"}, JOB, semantic=0)["match_percent"] == 75.0
    assert _analyze_job({"python", "sql", "docker"}, JOB, semantic=1)["match_percent"] == 100.0
    assert _analyze_job(set(), JOB, semantic=1)["match_percent"] == 25.0


def test_rank_jobs_is_sorted_limited_and_in_range():
    results = rank_jobs({"python", "sql", "git"}, "python sql git", top_n=3)
    scores = [r["match_percent"] for r in results]
    assert len(results) <= 3
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= s <= 100 for s in scores)


def test_rank_jobs_handles_empty_input():
    results = rank_jobs(set(), "", top_n=5)
    assert all(0 <= r["match_percent"] <= 100 for r in results)


def test_more_skills_never_lowers_the_best_score():
    few = rank_jobs({"python"}, "python", top_n=1)[0]["match_percent"]
    many = rank_jobs({"python", "sql", "pandas", "git", "docker"}, "python", top_n=1)[0]["match_percent"]
    assert many >= few


def test_learn_first_ranks_by_weight_and_skips_soft_skills():
    top_jobs = [
        {"missing_core": ["docker", "communication"], "missing_nice": ["git"]},
        {"missing_core": ["docker"], "missing_nice": ["git", "leadership"]},
    ]
    assert skills_to_learn_first(top_jobs) == ["docker", "git"]   # docker: 2+2, git: 1+1


def test_every_related_skill_exists_in_the_skill_list():
    from app.extractor import SKILLS
    unknown = [k for k, v in matcher.RELATED.items() if k not in SKILLS or any(x not in SKILLS for x in v)]
    assert unknown == []


def test_every_job_uses_known_skills_and_has_core_skills():
    from app.extractor import SKILLS
    for job in matcher.JOBS:
        assert job["core"], f"{job['title']} has no core skills"
        for s in job["core"] + job["nice"]:
            assert s in SKILLS, f"{job['title']} uses unknown skill {s!r}"