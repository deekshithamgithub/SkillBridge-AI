import re

ACTION_VERBS = {
    "built", "developed", "designed", "implemented", "created", "led", "managed",
    "optimized", "improved", "deployed", "automated", "analyzed", "engineered",
    "launched", "reduced", "increased", "trained", "integrated", "architected",
    "collaborated", "delivered", "migrated", "tested", "maintained", "researched",
}

SECTIONS = {
    "education": ["education", "academic"],
    "experience": ["experience", "internship", "employment", "work history"],
    "projects": ["projects", "project work"],
    "skills": ["skills", "technical skills", "technologies"],
    "achievements": ["achievements", "certifications", "certificates", "awards", "publications"],
}


def analyze_resume(text: str, skills_found: set) -> dict:
    low = text.lower()
    # text without URLs, emails and phone numbers, so their digits and words are not counted
    clean = re.sub(r"https?://\S+|www\.\S+|\S+@\S+|\b[\w.-]+\.(?:com|in|io|org|net|dev|co)\b\S*|\+?\d[\d\s().-]{8,}\d", " ", text)
    words = re.findall(r"[a-zA-Z']+", clean)
    checks, tips = [], []

    def add(label, points, maximum, tip=None):
        checks.append({"label": label, "points": round(points, 1), "max": maximum, "ok": points >= maximum * 0.7})
        if tip and points < maximum * 0.7:
            tips.append(tip)

    # contact (15)
    has_email = bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text))
    has_phone = bool(re.search(r"(\+?\d[\d\s-]{8,}\d)", text))
    head = "\n".join([ln for ln in low.splitlines() if ln.strip()][:4])  # contact area: first 4 lines
    has_links = bool(
        re.search(r"linkedin\.com|github\.com", low)   # visible URL or link target read from the PDF
        or re.search(r"\blinkedin\b", head)             # "LinkedIn" label in the header
        or re.search(r"\bgithub\b", head)               # "GitHub" label in the header
    )
    add("Email", 5 if has_email else 0, 5, "Add a professional email address.")
    add("Phone number", 5 if has_phone else 0, 5, "Add a phone number.")
    add("LinkedIn / GitHub link", 5 if has_links else 0, 5, "Add your LinkedIn and GitHub URLs. Recruiters check them.")

    # sections (30)
    for name, keys in SECTIONS.items():
        present = any(re.search(rf"(^|\n)\s*{re.escape(k)}\b", low) for k in keys)
        add(f"{name.title()} section", 6 if present else 0, 6, f"Add a clear '{name.title()}' section heading.")

    # action verbs (15)
    verbs = {w.lower() for w in words if w.lower() in ACTION_VERBS}
    add(f"Action verbs ({len(verbs)} found)", min(len(verbs), 8) / 8 * 15, 15,
        "Start bullet points with strong verbs like Built, Developed, Optimized, Deployed.")

    # measurable results (20)
    metrics = re.findall(r"\b\d+(?:\.\d+)?\s?%|\b(?!(?:19|20)\d{2}\b)\d{2,}[\d,]*\+?", clean)
    add(f"Measurable results ({len(metrics)} found)", min(len(metrics), 4) / 4 * 20, 20,
        "Add numbers to your achievements, e.g. 'improved accuracy by 12%' or 'served 500+ users'.")

    # length (10)
    n = len(words)
    length_pts = 10 if 250 <= n <= 900 else (5 if 120 <= n < 250 or 900 < n <= 1200 else 0)
    add(f"Length ({n} words)", length_pts, 10, "Aim for roughly 300-700 words (one page for freshers).")

    # skills coverage (10)
    add(f"Recognised skills ({len(skills_found)})", min(len(skills_found), 10), 10,
        "List more relevant technical skills, using the standard names recruiters search for.")

    score = round(sum(c["points"] for c in checks))
    return {"score": score, "checks": checks, "tips": tips[:6]}