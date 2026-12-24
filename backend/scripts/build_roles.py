"""
Build data/roles.json from the O*NET database CSV files (any field, ~900+ occupations).

Usage (run from the backend/ folder):
    python scripts/build_roles.py C:\\Users\\you\\datasets\\onet
The folder must contain (anywhere inside it): occupation_data.csv, job_titles.csv, software_skills.csv,
knowledge.csv, essential_skills.csv, transferable_skills.csv  (the O*NET 31.x CSV files).

Data: O*NET Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA),
CC BY 4.0. This script summarizes and filters it (see README for the attribution text).
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def key(name: str) -> str:
    """'O*NET-SOC Code', 'onetsoc_code' -> 'onetsoccode' (works for Excel-style and snake_case headers)."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_file(src: Path, stems, required=True):
    wanted = {key(s) for s in stems}
    for p in sorted(src.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".csv", ".txt") and key(p.stem) in wanted:
            return p
    if required:
        raise SystemExit(f"Could not find {' or '.join(stems)} (.csv) inside {src}. "
                         f"Download the O*NET CSV files and put them in that folder.")
    return None


def load_rows(path: Path, needed):
    delimiter = "\t" if path.suffix.lower() == ".txt" else ","
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f, delimiter=delimiter)
        if not reader.fieldnames:
            raise SystemExit(f"{path.name} has no header row. The file is empty or the download was incomplete.")
        have = {key(h) for h in reader.fieldnames}
        for group in needed:  # each group is a list of acceptable alternative column names
            if not any(key(c) in have for c in group):
                raise SystemExit(f"{path.name}: missing a '{group[0]}' column. Found columns: {reader.fieldnames}")
        return [{key(k): (v or "").strip() for k, v in row.items() if k is not None} for row in reader]


def pick(row, *names):
    for n in names:
        v = row.get(key(n))
        if v:
            return v
    return ""


def importance_ratings(path: Path):
    """code -> {element name: importance 1-5}, skipping suppressed / not-relevant ratings."""
    rows = load_rows(path, [["O*NET-SOC Code"], ["Element Name"], ["Data Value"]])
    out = defaultdict(dict)
    used = 0
    for r in rows:
        if r.get("notrelevant") == "Y" or r.get("recommendsuppress") == "Y":
            continue
        if "scaleid" in r and r["scaleid"] != "IM":
            continue
        try:
            value = float(r["datavalue"])
        except (KeyError, ValueError):
            continue
        out[r["onetsoccode"]][r["elementname"]] = value
        used += 1
    if not used:
        print(f"  warning: no usable importance (IM) ratings in {path.name}")
    return out


def pct(importance: float) -> int:
    """O*NET importance runs 1-5; show it as 0-100."""
    return max(0, min(100, round((importance - 1) / 4 * 100)))


def top_items(ratings: dict, limit: int, min_importance: float):
    items = [(name, v) for name, v in ratings.items() if v >= min_importance]
    items.sort(key=lambda x: (-x[1], x[0]))
    return [{"name": n, "importance": pct(v)} for n, v in items[:limit]]


def build_roles(src, out_path, top_skills=12, top_knowledge=8, top_software=40, max_titles=80, min_importance=3.0):
    src = Path(src)
    occ_file = find_file(src, ["occupation_data", "Occupation Data"])
    titles_file = find_file(src, ["job_titles", "Job Titles", "alternate_titles", "Alternate Titles"])
    soft_file = find_file(src, ["software_skills", "Software Skills", "technology_skills", "Technology Skills"])
    know_file = find_file(src, ["knowledge"], required=False)
    skill_files = [f for f in (find_file(src, ["essential_skills"], False), find_file(src, ["transferable_skills"], False),
                               find_file(src, ["skills"], False)) if f]
    if not skill_files:
        raise SystemExit("Could not find essential_skills.csv / transferable_skills.csv in " + str(src))

    occupations = load_rows(occ_file, [["O*NET-SOC Code"], ["Title"]])
    print(f"occupations: {len(occupations)}")

    titles = defaultdict(list)
    for r in load_rows(titles_file, [["O*NET-SOC Code"], ["Job Title", "Alternate Title"]]):
        for t in (pick(r, "Job Title", "Alternate Title"), pick(r, "Short Title")):
            if t:
                titles[r["onetsoccode"]].append(t)

    software = defaultdict(dict)
    for r in load_rows(soft_file, [["O*NET-SOC Code"], ["Workplace Example", "Example"]]):
        name = pick(r, "Workplace Example", "Example")
        entry = software[r["onetsoccode"]].setdefault(name, {
            "name": name, "category": pick(r, "Element Name", "Commodity Title"), "hot": False, "in_demand": False})
        entry["hot"] |= pick(r, "Hot Technology") == "Y"
        entry["in_demand"] |= pick(r, "In Demand") == "Y"

    skills = defaultdict(dict)
    for f in skill_files:
        for code, ratings in importance_ratings(f).items():
            skills[code].update(ratings)
    knowledge = importance_ratings(know_file) if know_file else {}
    if not know_file:
        print("  note: knowledge.csv not found, knowledge areas will be empty")

    roles = []
    for o in occupations:
        code, title = o["onetsoccode"], o["title"]
        seen, job_titles = {title.lower()}, []
        for t in titles.get(code, []):
            if t.lower() not in seen:
                seen.add(t.lower())
                job_titles.append(t)
        sw = sorted(software.get(code, {}).values(), key=lambda s: (not s["in_demand"], not s["hot"], s["name"].lower()))
        role = {
            "code": code, "title": title, "description": o.get("description", ""),
            "job_titles": job_titles[:max_titles],
            "skills": top_items(skills.get(code, {}), top_skills, min_importance),
            "knowledge": top_items(knowledge.get(code, {}), top_knowledge, min_importance),
            "software": sw[:top_software],
        }
        if len(role["skills"]) + len(role["knowledge"]) + len(role["software"]) >= 3:
            roles.append(role)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"meta": {"source": "O*NET Database (USDOL/ETA), CC BY 4.0", "built": date.today().isoformat(),
                        "note": "Summarized and filtered by SkillBridge AI"}, "roles": roles}
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"occupations_read": len(occupations), "roles_written": len(roles),
            "with_software": sum(1 for r in roles if r["software"]), "bytes": out_path.stat().st_size}


def main():
    ap = argparse.ArgumentParser(description="Build data/roles.json from O*NET CSV files")
    ap.add_argument("folder")
    ap.add_argument("--out", default=str(ROOT / "data" / "roles.json"))
    ap.add_argument("--min-importance", type=float, default=3.0, help="O*NET importance (1-5) a skill needs to be listed")
    args = ap.parse_args()
    stats = build_roles(args.folder, args.out, min_importance=args.min_importance)
    print(f"\nWrote {stats['roles_written']} roles ({stats['with_software']} with software lists), "
          f"{stats['bytes'] / 1e6:.1f} MB -> {args.out}")


if __name__ == "__main__":
    main()