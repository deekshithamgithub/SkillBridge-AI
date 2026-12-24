import io

from reportlab.pdfgen import canvas

from app.extractor import extract_skills, read_pdf
from app.resume import analyze_resume
from tests.conftest import SAMPLE_RESUME


def check(result, label_part):
    return next(c for c in result["checks"] if label_part in c["label"])


def test_good_resume_scores_high():
    r = analyze_resume(SAMPLE_RESUME, extract_skills(SAMPLE_RESUME))
    assert r["score"] >= 80
    assert all(c["ok"] for c in r["checks"] if "section" in c["label"])


def test_empty_resume_scores_low_without_crashing():
    r = analyze_resume("", set())
    assert r["score"] <= 10
    assert len(r["tips"]) > 0


def test_phone_and_url_digits_are_not_measurable_results():
    text = "Priya priya@mail.com +91 98765 43210 linkedin.com/in/priya-12345\nProjects\nBuilt things."
    r = analyze_resume(text, set())
    assert "0 found" in check(r, "Measurable")["label"]


def test_real_numbers_count_as_measurable_results():
    r = analyze_resume("Improved accuracy by 12% and served 500+ users", set())
    assert "2 found" in check(r, "Measurable")["label"]


def test_link_check_accepts_urls_and_header_labels():
    assert check(analyze_resume("Name\nhttps://github.com/priya", set()), "LinkedIn")["ok"]
    assert check(analyze_resume("Priya | LinkedIn | GitHub\nEducation", set()), "LinkedIn")["ok"]


def test_link_check_ignores_github_mentioned_in_the_body():
    text = "Priya\nEducation\nB.Tech\nProjects\nSkills\nBuilt an API and hosted the code on GitHub."
    assert not check(analyze_resume(text, set()), "LinkedIn")["ok"]


def _make_pdf(with_link: bool) -> io.BytesIO:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(50, 800, "Priya Sharma  priya@mail.com")
    c.drawString(50, 760, "GitHub")                       # the word only, like many resumes
    if with_link:
        c.linkURL("https://github.com/priya", (50, 755, 90, 772), relative=0)
    c.drawString(50, 720, "Education")
    c.save()
    buf.seek(0)
    return buf


def test_read_pdf_recovers_hidden_hyperlink_targets():
    """Regression test: clickable words like 'GitHub' hide their URL inside the PDF."""
    assert "github.com/priya" in read_pdf(_make_pdf(with_link=True)).lower()


def test_read_pdf_without_links_has_no_urls():
    assert "github.com" not in read_pdf(_make_pdf(with_link=False)).lower()