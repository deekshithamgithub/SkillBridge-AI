import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SKILLS = json.loads((DATA / "skills.json").read_text())


def _build():
    alias_to_skill = {}
    for canonical, aliases in SKILLS.items():
        for alias in aliases:
            alias_to_skill.setdefault(alias.lower(), canonical)
    # longest aliases first so "node.js" wins over "node", "machine learning" over "ml"
    ordered = sorted(alias_to_skill, key=len, reverse=True)
    pattern = re.compile(
        r"(?<![a-z0-9+#.])(" + "|".join(re.escape(a) for a in ordered) + r")(?![a-z0-9+#])"
    )
    return alias_to_skill, pattern


_ALIAS_TO_SKILL, _PATTERN = _build()


def extract_skills(text: str) -> set:
    return {_ALIAS_TO_SKILL[m.group(1)] for m in _PATTERN.finditer(text.lower())}


def read_pdf(path_or_file) -> str:
    import pdfplumber
    parts, links = [], []
    with pdfplumber.open(path_or_file) as pdf:
        for page in pdf.pages:
            parts.append(page.extract_text() or "")
            # clickable words like "GitHub" hide their URL in a link annotation,
            # which extract_text() does not return, so collect them separately
            try:
                for link in page.hyperlinks:
                    uri = link.get("uri")
                    if uri:
                        links.append(uri)
            except Exception:
                pass
    if links:
        parts.append("\n" + "\n".join(dict.fromkeys(links)))  # de-duplicated, order kept
    return "\n".join(parts)