import json
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA = Path(__file__).resolve().parent.parent / "data"
JOBS = json.loads((DATA / "jobs.json").read_text())

CORE_W, NICE_W = 2, 1      # core skills count double
PARTIAL = 0.5              # credit for a related skill
SKILL_SHARE = 0.75         # final score = 75% skill fit + 25% text similarity

# if the job needs the key and you have one of the values, you get partial credit
RELATED = {
    "pytorch": ["tensorflow", "keras"], "tensorflow": ["pytorch", "keras"], "keras": ["tensorflow", "pytorch"],
    "fastapi": ["flask", "django"], "flask": ["fastapi", "django"], "django": ["flask", "fastapi"],
    "docker": ["kubernetes"], "kubernetes": ["docker"],
    "terraform": ["ansible"], "ansible": ["terraform"],
    "aws": ["azure", "gcp"], "azure": ["aws", "gcp"], "gcp": ["aws", "azure"],
    "machine learning": ["scikit-learn", "deep learning"],
    "deep learning": ["pytorch", "tensorflow", "keras"],
    "nlp": ["deep learning", "generative ai"], "computer vision": ["deep learning"],
    "generative ai": ["nlp", "deep learning"],
    "react": ["javascript", "angular", "vue"], "angular": ["react", "vue"], "vue": ["react", "angular"],
    "typescript": ["javascript"], "javascript": ["typescript"],
    "node.js": ["javascript", "express"], "express": ["node.js"], "next.js": ["react"],
    "rest api": ["fastapi", "flask", "django", "node.js", "spring boot", "express"],
    "java": ["c++", "kotlin", "c#"], "c++": ["java", "c#"], "c#": ["java", ".net"], ".net": ["c#"],
    "kotlin": ["java"], "spring boot": ["java"],
    "android": ["kotlin", "flutter"], "ios": ["swift", "flutter"], "swift": ["ios"],
    "flutter": ["react native"], "react native": ["react", "flutter"],
    "mongodb": ["sql", "redis"], "sql": ["mongodb"], "redis": ["mongodb"],
    "tableau": ["power bi"], "power bi": ["tableau"],
    "data visualization": ["tableau", "power bi"],
    "spark": ["hadoop"], "hadoop": ["spark"], "etl": ["airflow"], "airflow": ["etl"],
    "data warehousing": ["sql"],
    "software testing": ["selenium"], "selenium": ["software testing"],
}


def _job_doc(job):
    return f"{job['title']}. {job['description']} " + " ".join(job["core"] * 2 + job["nice"])


_vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
_job_matrix = _vectorizer.fit_transform([_job_doc(j) for j in JOBS])


def _credit(skill, user_skills):
    if skill in user_skills:
        return 1.0, "have", None
    for rel in RELATED.get(skill, []):
        if rel in user_skills:
            return PARTIAL, "related", rel
    return 0.0, "missing", None


def _analyze_job(user_skills, job, semantic):
    earned = total = 0.0
    skills, missing_core, missing_nice, related = [], [], [], []

    for kind, weight, names in (("core", CORE_W, job["core"]), ("nice", NICE_W, job["nice"])):
        for name in names:
            credit, status, via = _credit(name, user_skills)
            earned += credit * weight
            total += weight
            skills.append({"name": name, "type": kind, "status": status})
            if status == "related":
                related.append({"need": name, "have": via})
            if status != "have":
                (missing_core if kind == "core" else missing_nice).append(name)

    skill_score = earned / total
    final = SKILL_SHARE * skill_score + (1 - SKILL_SHARE) * semantic
    return {
        "job_id": job["id"],
        "title": job["title"],
        "postings": job.get("postings"),
        "match_percent": round(final * 100, 1),
        "skill_percent": round(skill_score * 100, 1),
        "context_percent": round(semantic * 100, 1),
        "skills": skills,
        "related": related,
        "missing_core": missing_core,
        "missing_nice": missing_nice,
    }


def rank_jobs(user_skills: set, user_text: str = "", top_n: int = 5) -> list:
    doc = f"{user_text} " + " ".join(user_skills)
    sims = cosine_similarity(_vectorizer.transform([doc]), _job_matrix)[0]
    top = sims.max() if sims.max() > 0 else 1.0
    relative = sims / top  # best text match = 1.0

    results = [_analyze_job(user_skills, j, float(s)) for j, s in zip(JOBS, relative)]
    return sorted(results, key=lambda r: r["match_percent"], reverse=True)[:top_n]


SOFT = {"communication", "problem solving", "leadership", "agile", "project management"}


def skills_to_learn_first(top_jobs: list) -> list:
    counts = {}
    for job in top_jobs:
        for s in [x for x in job["missing_core"] if x not in SOFT]:
            counts[s] = counts.get(s, 0) + CORE_W
        for s in [x for x in job["missing_nice"] if x not in SOFT]:
            counts[s] = counts.get(s, 0) + NICE_W
    return [s for s, _ in sorted(counts.items(), key=lambda x: -x[1])]