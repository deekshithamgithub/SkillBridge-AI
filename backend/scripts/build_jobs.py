"""
Build data/jobs.json from a CSV of real job postings.

Usage (run from the backend/ folder):
    python scripts/build_jobs.py path/to/job_postings.csv
    python scripts/build_jobs.py job_postings.csv --max-rows 50000 --min-postings 20 --top-roles 60
"""
import argparse
import csv
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.extractor import extract_skills  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402

TITLE_COLS = ["title", "job_title", "job title", "jobtitle", "position", "role"]
DESC_COLS = ["description", "job_description", "job description", "jobdescription", "summary", "job_summary"]

SOFT = {"communication", "problem solving", "leadership", "agile", "project management"}
NOISE_WORDS = {
    "senior", "sr", "junior", "jr", "lead", "principal", "staff", "associate", "intern",
    "internship", "trainee", "fresher", "entry", "level", "i", "ii", "iii", "iv", "remote",
    "hybrid", "contract", "contractor", "temporary", "part", "time", "full", "freelance",
}


def pick(columns, candidates):
    lowered = {c.lower().strip(): c for c in columns}
    for cand in candidates:
        if cand in lowered:
            return lowered[cand]
    return None


def normalize_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)          # drop (Remote), [Contract]
    t = re.split(r"\s[-|,@/]\s|,|\|", t)[0]          # keep the part before " - ", "|", ","
    words = [w for w in re.findall(r"[a-z+#.]+", t) if w not in NOISE_WORDS]
    return " ".join(words).strip()


ACRONYMS = {"devops": "DevOps", "ui": "UI", "ux": "UX", "ml": "ML", "ai": "AI", "qa": "QA",
            "sql": "SQL", "etl": "ETL", "bi": "BI", "it": "IT", "sap": "SAP", "nlp": "NLP", "api": "API",
            ".net": ".NET", "ios": "iOS", "aws": "AWS", "sre": "SRE"}


def pretty(title: str) -> str:
    return " ".join(ACRONYMS.get(w, w.capitalize()) for w in title.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_path")
    ap.add_argument("--max-rows", type=int, default=40000)
    ap.add_argument("--min-postings", type=int, default=15, help="postings a role needs to be kept")
    ap.add_argument("--top-roles", type=int, default=60)
    ap.add_argument("--min-skills", type=int, default=4, help="skip roles with fewer detected skills")
    ap.add_argument("--core", type=float, default=0.35, help="share of postings for a core skill")
    ap.add_argument("--nice", type=float, default=0.12, help="share of postings for a nice skill")
    args = ap.parse_args()

    csv.field_size_limit(10**9)
    counts, skill_counts, texts = Counter(), defaultdict(Counter), defaultdict(list)
    rows = used = 0

    with open(args.csv_path, newline="", encoding="utf-8-sig", errors="ignore") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            sys.exit(
                f"'{args.csv_path}' has no header row. The file is empty or the download was "
                f"incomplete (size on disk: {Path(args.csv_path).stat().st_size} bytes). Download it again."
            )
        tcol, dcol = pick(reader.fieldnames, TITLE_COLS), pick(reader.fieldnames, DESC_COLS)
        if not tcol or not dcol:
            sys.exit(f"Could not find title/description columns. Found: {reader.fieldnames}")
        print(f"Using columns: title='{tcol}', description='{dcol}'")

        for row in reader:
            rows += 1
            if rows > args.max_rows:
                break
            title = normalize_title(row.get(tcol) or "")
            desc = row.get(dcol) or ""
            if len(title) < 3 or len(desc) < 80:
                continue
            skills = extract_skills(desc)
            counts[title] += 1
            used += 1
            for s in skills:
                skill_counts[title][s] += 1
            if len(texts[title]) < 60:               # cap text kept per role
                texts[title].append(desc[:1500])

    print(f"Read {min(rows, args.max_rows)} rows, {used} usable postings, {len(counts)} distinct titles")

    jobs, role_docs = [], []
    for title, n in counts.most_common():
        if n < args.min_postings or len(jobs) >= args.top_roles:
            continue
        freq = {s: c / n for s, c in skill_counts[title].items()}
        hard = sorted(((s, v) for s, v in freq.items() if s not in SOFT), key=lambda x: -x[1])
        core = [s for s, v in hard if v >= args.core][:7]
        nice = [s for s, v in hard if args.nice <= v < args.core][:7]
        soft = [s for s, v in sorted(freq.items(), key=lambda x: -x[1]) if s in SOFT and v >= 0.25][:1]
        nice += soft
        if len(core) + len(nice) < args.min_skills or not core:
            continue
        jobs.append({"title": pretty(title), "postings": n, "core": core, "nice": nice})
        role_docs.append(" ".join(texts[title]))

    if not jobs:
        sys.exit("No roles qualified. Try --min-postings 5 or a larger --max-rows.")

    # context keywords per role: top TF-IDF terms of that role's text vs other roles
    vec = TfidfVectorizer(stop_words="english", max_features=5000, ngram_range=(1, 2), min_df=1)
    matrix = vec.fit_transform(role_docs)
    terms = vec.get_feature_names_out()
    for i, job in enumerate(jobs):
        row = matrix[i].toarray()[0]
        top = [terms[j] for j in row.argsort()[::-1][:25]]
        job["description"] = "Typical focus: " + ", ".join(top)
        job["id"] = i + 1

    out = ROOT / "data" / "jobs.json"
    if out.exists():
        shutil.copy(out, ROOT / "data" / "jobs.backup.json")
    out.write_text(json.dumps(jobs, indent=1))
    print(f"\nWrote {len(jobs)} roles to {out}")
    for j in jobs[:10]:
        print(f"  {j['title']:<32} ({j['postings']} postings)  core={j['core']}")


if __name__ == "__main__":
    main()