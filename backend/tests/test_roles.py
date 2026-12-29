import csv

import pytest

from app import roles
from app.roles import RoleIndex, compare_software
from scripts.build_roles import build_roles

SKILL_HEADER = ["O*NET-SOC Code", "Title", "Element ID", "Element Name", "Scale ID", "Scale Name", "Data Value",
                "N", "Standard Error", "Lower CI Bound", "Upper CI Bound", "Recommend Suppress", "Not Relevant",
                "Date", "Domain Source"]


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def rating(code, title, element, value, scale="IM", suppress="N", irrelevant="N"):
    return [code, title, "1.A", element, scale, "Importance", value, "8", "0.1", "3", "4", suppress, irrelevant,
            "07/2024", "Analyst"]


@pytest.fixture
def onet_dir(tmp_path):
    d = tmp_path / "onet"
    d.mkdir()
    N, A, S = "29-1141.00", "13-2011.00", "15-1252.00"
    write(d / "occupation_data.csv", ["O*NET-SOC Code", "Title", "Description"], [
        (N, "Registered Nurses", "Assess patient health problems and needs and develop nursing care plans."),
        (A, "Accountants and Auditors", "Examine and interpret accounting records and prepare financial statements."),
        (S, "Software Developers", "Research, design and develop computer software and applications."),
        ("43-9999.00", "Office Workers, All Other", "All other office workers."),
    ])
    write(d / "job_titles.csv", ["O*NET-SOC Code", "Title", "Job Title", "Short Title", "Source(s)"], [
        (N, "Registered Nurses", "Staff Nurse", "", "02"), (N, "Registered Nurses", "RN", "", "02"),
        (N, "Registered Nurses", "Registered Nurses", "", "02"),  # duplicate of the occupation title
        (A, "Accountants and Auditors", "Chartered Accountant", "", "02"), (A, "Accountants and Auditors", "CPA", "", "02"),
        (S, "Software Developers", "Software Engineer", "", "02"), (S, "Software Developers", "Programmer", "", "02"),
    ])
    write(d / "essential_skills.csv", SKILL_HEADER, [
        rating(N, "Registered Nurses", "Active Listening", 4.5), rating(N, "Registered Nurses", "Active Listening", 5.9, "LV"),
        rating(A, "Accountants and Auditors", "Mathematics", 4.1),
        rating(S, "Software Developers", "Reading Comprehension", 3.7),
    ])
    write(d / "transferable_skills.csv", SKILL_HEADER, [
        rating(N, "Registered Nurses", "Critical Thinking", 4.2),
        rating(N, "Registered Nurses", "Programming", 1.2),                        # below the importance cut-off
        rating(A, "Accountants and Auditors", "Critical Thinking", 3.9),
        rating(S, "Software Developers", "Programming", 4.4),
        rating(S, "Software Developers", "Complex Problem Solving", 4.2),
    ])
    write(d / "knowledge.csv", SKILL_HEADER, [
        rating(N, "Registered Nurses", "Medicine and Dentistry", 4.7),
        rating(N, "Registered Nurses", "Fine Arts", 4.9, irrelevant="Y"),            # not relevant -> skipped
        rating(N, "Registered Nurses", "Sociology and Anthropology", 4.8, suppress="Y"),  # low precision -> skipped
        rating(A, "Accountants and Auditors", "Economics and Accounting", 4.8),
        rating(S, "Software Developers", "Computers and Electronics", 4.7),
    ])
    write(d / "software_skills.csv", ["O*NET-SOC Code", "Title", "Workplace Example", "Element ID", "Element Name",
                                      "Hot Technology", "In Demand"], [
        (N, "Registered Nurses", "Microsoft Word", "1", "Word processing software", "Y", "N"),
        (N, "Registered Nurses", "Epic Systems", "2", "Medical software", "Y", "Y"),
        (N, "Registered Nurses", "Cerner Millennium", "3", "Medical software", "N", "Y"),
        (A, "Accountants and Auditors", "Microsoft Excel", "4", "Spreadsheet software", "Y", "Y"),
        (A, "Accountants and Auditors", "QuickBooks", "5", "Accounting software", "N", "Y"),
        (A, "Accountants and Auditors", "Tableau", "6", "Analytics software", "Y", "N"),
        (S, "Software Developers", "Python", "7", "Development software", "Y", "Y"),
        (S, "Software Developers", "Git", "8", "Configuration software", "Y", "Y"),
        (S, "Software Developers", "Amazon Web Services AWS software", "9", "Cloud software", "Y", "Y"),
    ])
    return d


@pytest.fixture
def built(onet_dir, tmp_path):
    out = tmp_path / "roles.json"
    stats = build_roles(onet_dir, out)
    import json
    return stats, json.loads(out.read_text())["roles"]


@pytest.fixture
def index(built):
    idx = RoleIndex(built[1])
    roles.set_index(idx)
    yield idx
    roles.set_index(None)


# ---------- importer ----------
def test_importer_drops_roles_without_data(built):
    stats, data = built
    assert stats["occupations_read"] == 4 and stats["roles_written"] == 3
    assert "Office Workers, All Other" not in [r["title"] for r in data]


def test_importer_merges_skill_files_and_skips_unwanted_ratings(built):
    nurse = next(r for r in built[1] if r["title"] == "Registered Nurses")
    assert [s["name"] for s in nurse["skills"]] == ["Active Listening", "Critical Thinking"]   # merged, sorted, no Programming
    assert [k["name"] for k in nurse["knowledge"]] == ["Medicine and Dentistry"]               # no suppressed / irrelevant
    assert nurse["skills"][0]["importance"] == 88                                              # (4.5 - 1) / 4 * 100


def test_importer_ranks_software_and_dedupes_titles(built):
    nurse = next(r for r in built[1] if r["title"] == "Registered Nurses")
    assert [s["name"] for s in nurse["software"]] == ["Epic Systems", "Cerner Millennium", "Microsoft Word"]
    assert nurse["software"][0]["hot"] and nurse["software"][0]["in_demand"]
    assert nurse["job_titles"] == ["Staff Nurse", "RN"]


def test_importer_explains_missing_files(tmp_path):
    with pytest.raises(SystemExit) as e:
        build_roles(tmp_path, tmp_path / "out.json")
    assert "occupation_data" in str(e.value)


def test_importer_explains_wrong_columns(onet_dir, tmp_path):
    write(onet_dir / "occupation_data.csv", ["Code", "Name"], [("1", "x")])
    with pytest.raises(SystemExit) as e:
        build_roles(onet_dir, tmp_path / "out.json")
    assert "Found columns" in str(e.value)


# ---------- search ----------
@pytest.mark.parametrize("query, expected", [
    ("Registered Nurses", "Registered Nurses"),
    ("nurse", "Registered Nurses"),             # singular of the plural title
    ("RN", "Registered Nurses"),                # alternate title
    ("staff nurse", "Registered Nurses"),
    ("chartered accountant", "Accountants and Auditors"),
    ("accontant", "Accountants and Auditors"),  # typo
    ("software engineer", "Software Developers"),
    ("softwre developer", "Software Developers"),
])
def test_search_finds_the_right_role(index, query, expected):
    assert index.search(query)[0]["title"] == expected


def test_search_shows_which_title_matched(index):
    top = index.search("programmer")[0]
    assert top["title"] == "Software Developers" and top["matched_title"] == "Programmer"


def test_search_ignores_gibberish_and_tiny_queries(index):
    assert index.search("zzzzqqq") == []
    assert index.search("a") == []
    assert index.search("") == []


# ---------- comparing a resume with a role ----------
def role(index, title):
    return next(r for r in index.roles if r["title"] == title)


def test_compare_finds_tools_written_in_different_ways(index):
    text = "Worked with Excel and QuickBooks to close monthly books."
    r = compare_software(role(index, "Accountants and Auditors"), text)
    status = {s["name"]: s["status"] for s in r["software"]}
    assert status == {"Microsoft Excel": "have", "QuickBooks": "have", "Tableau": "missing"}
    assert r["missing_top"] == ["Tableau"]


def test_compare_does_not_confuse_common_words_with_tools(index):
    r = compare_software(role(index, "Accountants and Auditors"), "You will excel in a fast team.")
    assert next(s for s in r["software"] if s["name"] == "Microsoft Excel")["status"] == "missing"


def test_compare_understands_tech_aliases_and_acronyms(index):
    r = compare_software(role(index, "Software Developers"), "Built apps in python, deployed on AWS.")
    status = {s["name"]: s["status"] for s in r["software"]}
    assert status["Python"] == "have" and status["Amazon Web Services AWS software"] == "have"
    assert status["Git"] == "missing"


def test_compare_weights_in_demand_tools_more(index):
    r = compare_software(role(index, "Registered Nurses"), "Experienced with Epic Systems.")
    # Epic: weight 4 (hot + in demand), Cerner: 3, Word: 2  ->  4 / 9
    assert r["percent"] == 44.4 and r["matched"] == 1 and r["total"] == 3


def test_compare_with_a_role_without_software(index):
    r = compare_software({"software": []}, "anything")
    assert r["percent"] is None and r["total"] == 0


# ---------- API ----------
def test_api_explains_when_the_role_database_is_missing(client):
    roles.set_index(None)
    r = client.get("/roles/search", params={"q": "nurse"})
    assert r.status_code == 503 and "build_roles" in r.json()["detail"]


def test_api_search_detail_and_compare(client, index):
    found = client.get("/roles/search", params={"q": "RN"}).json()["results"]
    assert found[0]["title"] == "Registered Nurses"

    code = found[0]["code"]
    detail = client.get(f"/roles/{code}").json()
    assert detail["skills"][0]["name"] == "Active Listening" and detail["software"]

    cmp_ = client.post(f"/roles/{code}/compare", json={"text": "I use Epic Systems daily"}).json()
    assert cmp_["matched"] == 1


def test_api_unknown_role_is_404(client, index):
    assert client.get("/roles/00-0000.00").status_code == 404
    assert client.post("/roles/00-0000.00/compare", json={"text": "x"}).status_code == 404


def test_api_search_limit_is_clamped(client, index):
    assert len(client.get("/roles/search", params={"q": "engineer", "limit": 500}).json()["results"]) <= 20


def test_exact_title_beats_roles_that_merely_mention_the_word():
    """Typing 'nurse' should give Registered Nurses, not a role that repeats the word far more often."""
    crowded = {"code": "29-1171.00", "title": "Nurse Practitioners", "description": "nurse " * 30,
               "job_titles": ["Nurse Practitioner"] * 1 + ["Family Nurse Practitioner", "Advanced Practice Nurse"],
               "skills": [], "knowledge": [], "software": []}
    plain = {"code": "29-1141.00", "title": "Registered Nurses",
             "description": "Assess patients, keep records, give medication, coordinate care with doctors, "
                            "teach families, monitor equipment, follow safety rules and report changes quickly.",
             "job_titles": ["Nurse", "RN", "Staff Nurse"], "skills": [], "knowledge": [], "software": []}
    assert RoleIndex([crowded, plain]).search("nurse")[0]["title"] == "Registered Nurses"

    

# ---------- recommending roles for a resume ----------
NURSE_RESUME = ("Staff Nurse at City Hospital for four years. Patient care, medication, charting in Epic Systems "
                "and coordinating with doctors.")
ACCOUNTANT_RESUME = "Chartered Accountant. Prepared financial statements and reconciliations in Excel and QuickBooks."
DEVELOPER_RESUME = "Software engineer intern. Built REST APIs in Python, used Git and Docker, deployed on AWS."


@pytest.mark.parametrize("text, expected", [
    (NURSE_RESUME, "Registered Nurses"),
    (ACCOUNTANT_RESUME, "Accountants and Auditors"),
    (DEVELOPER_RESUME, "Software Developers"),
    ("Assess patient health needs, develop nursing care plans, give medication and monitor patients.",
     "Registered Nurses"),   # no title, no tools
])
def test_recommend_ranks_the_right_field_first(index, text, expected):
    assert index.recommend(text)[0]["title"] == expected


def test_recommend_explains_why(index):
    top = index.recommend(NURSE_RESUME)[0]
    assert top["tools_matched"] == ["Epic Systems"]
    assert "Staff Nurse" in top["titles_matched"]
    assert top["tools_total"] == 3 and top["tools_percent"] > 0


def test_recommend_tool_mentions_follow_the_same_rules_as_compare(index):
    plain = index.recommend("You will excel in accounting and financial statements.")[0]
    assert "Microsoft Excel" not in plain["tools_matched"]
    assert "Microsoft Excel" in index.recommend("Advanced Excel for financial statements.")[0]["tools_matched"]


@pytest.mark.parametrize("text", [
    "", "   ", "hello world this is a test", "I like to play cricket on weekends",
    "I have good health",            # one known word must not be enough to pick a role
])
def test_recommend_says_nothing_when_the_text_points_nowhere(index, text):
    assert index.recommend(text) == []


def test_recommend_results_are_sorted_limited_and_in_range(index):
    results = index.recommend(DEVELOPER_RESUME + " " + ACCOUNTANT_RESUME, limit=2)
    fits = [r["fit_percent"] for r in results]
    assert len(results) <= 2 and fits == sorted(fits, reverse=True)
    assert all(0 <= f <= 100 for f in fits)


def test_api_recommend(client, index):
    r = client.post("/roles/recommend", json={"text": NURSE_RESUME}).json()["results"]
    assert r[0]["title"] == "Registered Nurses"
    assert client.post("/roles/recommend", json={"text": ""}).json() == {"results": []}
    assert len(client.post("/roles/recommend?limit=500", json={"text": DEVELOPER_RESUME}).json()["results"]) <= 12


def test_api_recommend_explains_when_the_role_database_is_missing(client):
    roles.set_index(None)
    assert client.post("/roles/recommend", json={"text": "nurse"}).status_code == 503