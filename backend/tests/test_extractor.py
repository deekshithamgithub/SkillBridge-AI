import pytest

from app.extractor import extract_skills


@pytest.mark.parametrize("text, expected", [
    ("I know sklearn", {"scikit-learn"}),
    ("Experience with ML and NLP", {"machine learning", "nlp"}),
    ("Built apps with Node.js and React.js", {"node.js", "react"}),
    ("C++ and C# developer", {"c++", "c#"}),
    ("PostgreSQL, MySQL and SQLite", {"sql"}),
    ("Git/GitHub workflow", {"git"}),
])
def test_aliases_map_to_canonical_skills(text, expected):
    assert extract_skills(text) == expected


def test_java_is_not_found_inside_javascript():
    assert extract_skills("JavaScript developer") == {"javascript"}


def test_matching_ignores_case():
    assert extract_skills("PYTHON and Docker") == {"python", "docker"}


@pytest.mark.parametrize("text", [
    "You will excel in a fast-paced team",     # the word "excel" is not the tool
    "Go above and beyond for customers",       # "go" is not the language
    "Spring is a nice season",                 # "spring" is not the framework
    "",
])
def test_common_words_are_not_skills(text):
    assert extract_skills(text) == set()


@pytest.mark.parametrize("text, skill", [
    ("Advanced MS Excel", "excel"),
    ("Golang services", "go"),
    ("Statistics in R programming", "r"),
])
def test_ambiguous_skills_need_explicit_wording(text, skill):
    assert skill in extract_skills(text)