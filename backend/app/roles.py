"""Role database (built from O*NET): search any job title and compare a resume with a role."""
import json
import os
import re
import threading
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.extractor import extract_skills

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "roles.json"
MIN_SCORE = 0.08

# --- resume -> role recommendation (first-guess weights; tune them with real resumes) ---
W_TEXT, W_TOOLS, W_TITLE = 0.40, 0.35, 0.25
MIN_KNOWN_TERMS = 4                # text similarity only counts when this many known words/phrases are present
MIN_FIT = 0.15                     # roles below this blended score are not shown


class RolesUnavailable(Exception):
    pass


# ---------- text helpers ----------
def _stem(tok: str) -> str:
    if len(tok) > 3 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _tokens(text: str) -> list:
    toks = [_stem(t) for t in re.findall(r"[a-z0-9+#]+", text.lower())]
    return [t for t in toks if t not in ENGLISH_STOP_WORDS]


def _analyzer(text: str) -> list:
    toks = _tokens(text)
    return toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9+#]+", text.lower()))


def _role_titles(role: dict) -> list:
    return [role["title"]] + list(role.get("job_titles", []))


def _ngrams(tokens: list, n_max: int):
    for n in range(1, n_max + 1):
        for i in range(len(tokens) - n + 1):
            yield " ".join(tokens[i:i + n])


# ---------- search ----------
class RoleIndex:
    def __init__(self, roles: list, meta: dict | None = None):
        self.roles = roles
        self.meta = meta or {}
        self.by_code = {r["code"]: r for r in roles}

        def titles(r):
            return [r["title"]] + list(r.get("job_titles", []))

        word_docs = [" ".join([r["title"]] * 3 + r.get("job_titles", []) + [r.get("description", "")]) for r in roles]
        title_docs = [" ".join([r["title"]] * 2 + r.get("job_titles", [])) for r in roles]
        self._word = TfidfVectorizer(analyzer=_analyzer, sublinear_tf=True)
        self._word_m = self._word.fit_transform(word_docs)
        self._char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4), sublinear_tf=True)
        self._char_m = self._char.fit_transform([d.lower() for d in title_docs])

        self._rec_lock = threading.Lock()
        self._rec_ready = False

        self._exact = {}
        self._title_tokens = []
        for r in roles:
            self._title_tokens.append([frozenset(_tokens(t)) for t in titles(r)])
            for t in titles(r):
                self._exact.setdefault(_norm(t), r["code"])

    def search(self, query: str, limit: int = 8) -> list:
        q = (query or "").strip()
        if len(q) < 2 or not self.roles:
            return []
        word = cosine_similarity(self._word.transform([q]), self._word_m)[0]
        char = cosine_similarity(self._char.transform([q.lower()]), self._char_m)[0]
        scores = 0.6 * word + 0.4 * char

        exact_code = self._exact.get(_norm(q))
        qtokens = frozenset(_tokens(q))
        for i, r in enumerate(self.roles):
            if exact_code == r["code"]:
                scores[i] += 0.6
            if qtokens and any(qtokens <= toks for toks in self._title_tokens[i]):
                scores[i] += 0.15

        results = []
        for i in scores.argsort()[::-1][:limit]:
            if scores[i] < MIN_SCORE:
                break
            r = self.roles[i]
            results.append({"code": r["code"], "title": r["title"],
                            "matched_title": self._best_title(r, q), "score": round(float(scores[i]), 3)})
        return results

    @staticmethod
    def _best_title(role: dict, query: str) -> str:
        nq = _norm(query)
        return max([role["title"]] + list(role.get("job_titles", [])),
                   key=lambda t: SequenceMatcher(None, nq, _norm(t)).ratio())

    # ---------- recommend roles for a resume ----------
    def _prepare_recommend(self):
        with self._rec_lock:
            if self._rec_ready:
                return
            n = len(self.roles)
            docs = []
            self._tool_alias = defaultdict(list)   # normalized alias -> [(role index, tool name, weight)]
            self._tool_canon = defaultdict(list)   # canonical skill (python, sql...) -> same entries
            self._tool_total = np.zeros(n)
            canon_cache = {}
            for i, r in enumerate(self.roles):
                software = r.get("software", [])
                docs.append(" ".join(
                    [r["title"]] * 2 + r.get("job_titles", []) + [r.get("description", "")]
                    + [x["name"] for x in r.get("skills", [])] + [x["name"] for x in r.get("knowledge", [])]
                    + [x["name"] for x in software]))
                for sw in software:
                    weight = 1 + (1 if sw.get("hot") else 0) + (2 if sw.get("in_demand") else 0)
                    self._tool_total[i] += weight
                    entry = (i, sw["name"], weight)
                    for alias in _aliases(sw["name"]):
                        key = _norm(alias)
                        if key:
                            self._tool_alias[key].append(entry)
                    if sw["name"] not in canon_cache:
                        canon_cache[sw["name"]] = extract_skills(sw["name"])
                    for c in canon_cache[sw["name"]]:
                        self._tool_canon[c].append(entry)
            self._rec_vec = TfidfVectorizer(analyzer=_analyzer, sublinear_tf=True)
            self._rec_m = self._rec_vec.fit_transform(docs)

            self._title_map = defaultdict(set)     # stemmed title -> role indexes
            self._title_orig = {}
            for i, r in enumerate(self.roles):
                for t in _role_titles(r):
                    key = " ".join(_tokens(t))
                    if key:
                        self._title_map[key].add(i)
                        self._title_orig.setdefault(key, t)
            self._rec_ready = True

    def recommend(self, text: str, limit: int = 6) -> list:
        """Rank every role by how well it fits a resume. Returns [] when the text says too little."""
        text = (text or "")[:20000]
        if not self.roles or len(text.split()) < 3:
            return []
        self._prepare_recommend()
        n = len(self.roles)

        # 1) text similarity, relative to the best-matching role (so it does not depend on index size).
        #    Words the index does not know are ignored, so very short texts are not trusted.
        query = self._rec_vec.transform([text])
        sims = cosine_similarity(query, self._rec_m)[0] if query.nnz >= MIN_KNOWN_TERMS else np.zeros(n)
        best_sim = float(sims.max())
        text_score = sims / best_sim if best_sim > 0 else np.zeros(n)

        # 2) tools mentioned (weighted by hot / in-demand), needs a few matches to reach full credit
        plain_grams = set(_ngrams(_norm(text).split(), 4))
        found = {}
        for g in plain_grams:
            entries = self._tool_alias.get(g)
            if not entries:
                continue
            if g in AMBIGUOUS and not re.search(r"\b(" + re.escape(g.capitalize()) + "|" + re.escape(g.upper()) + r")\b", text):
                continue
            for i, name, w in entries:
                found[(i, name)] = w
        for c in extract_skills(text):
            for i, name, w in self._tool_canon.get(c, []):
                found[(i, name)] = w
        have_w, matched = np.zeros(n), np.zeros(n)
        tools_by_role = defaultdict(list)
        for (i, name), w in found.items():
            have_w[i] += w
            matched[i] += 1
            tools_by_role[i].append((w, name))
        tools_score = np.divide(have_w, self._tool_total, out=np.zeros(n), where=self._tool_total > 0)
        tools_score = tools_score * np.minimum(1.0, matched / 3)

        # 3) job titles found in the resume; a title shared by many roles counts for little
        title_score = np.zeros(n)
        titles_by_role = defaultdict(list)
        for g in set(_ngrams(_tokens(text), 6)):
            idxs = self._title_map.get(g)
            if not idxs:
                continue
            base = 1.0 if len(g.split()) >= 2 else 0.3
            for i in idxs:
                title_score[i] += base / len(idxs)
                titles_by_role[i].append(self._title_orig[g])
        title_score = np.minimum(1.0, title_score)

        score = W_TEXT * text_score + W_TOOLS * tools_score + W_TITLE * title_score
        results = []
        for i in score.argsort()[::-1][:limit]:
            if score[i] < MIN_FIT:
                break
            r = self.roles[i]
            results.append({
                "code": r["code"], "title": r["title"],
                "fit_percent": round(float(score[i]) * 100),
                "text_percent": round(float(text_score[i]) * 100),
                "tools_percent": round(float(tools_score[i]) * 100),
                "tools_matched": [name for _, name in sorted(tools_by_role[i], key=lambda x: (-x[0], x[1]))][:6],
                "tools_total": len(r.get("software", [])),
                "titles_matched": sorted(set(titles_by_role[i]))[:3],
            })
        return results

    def get(self, code: str):
        return self.by_code.get(code)


_INDEX = None
_LOCK = threading.Lock()


def get_index() -> RoleIndex:
    global _INDEX
    if _INDEX is None:
        with _LOCK:
            if _INDEX is None:
                path = Path(os.getenv("ROLES_PATH") or DEFAULT_PATH)
                if not path.exists():
                    raise RolesUnavailable(
                        "The role database has not been built yet. Run scripts/build_roles.py (see the README).")
                data = json.loads(path.read_text(encoding="utf-8"))
                _INDEX = RoleIndex(data["roles"], data.get("meta", {}))
    return _INDEX


def set_index(index):  # used by tests; set_index(None) forces a reload from disk
    global _INDEX
    _INDEX = index


# ---------- comparing a resume with a role's software / tools ----------
VENDORS = ("microsoft", "oracle", "google", "adobe", "atlassian", "amazon", "ibm", "apache", "autodesk",
           "salesforce", "vmware", "cisco", "red hat", "jetbrains", "github", "sap")
SUFFIXES = (" software", " tools", " suite", " platform", " applications", " application", " program")
# common English words: only count them when written with a capital letter, like "Excel" or "Word"
AMBIGUOUS = {"excel", "word", "access", "outlook", "project", "teams", "office", "visio", "classroom",
             "analytics", "spark", "slack", "notion", "swift", "ruby", "express", "pivot"}


def _aliases(name: str) -> set:
    base = name.strip().lower()
    out = {base}
    stripped = base
    for s in SUFFIXES:
        if stripped.endswith(s):
            stripped = stripped[: -len(s)].strip()
    out.add(stripped)
    for v in VENDORS:
        if stripped.startswith(v + " "):
            out.add(stripped[len(v) + 1:].strip())
    for inner in re.findall(r"\(([^)]+)\)", name):
        out.add(inner.strip().lower())
    last = name.replace(" software", "").split()[-1] if name.split() else ""
    if len(last) >= 2 and last.isupper():  # "Amazon Web Services AWS" -> "aws"
        out.add(last.lower())
    return {a for a in out if len(a) >= 3}


def _mentions(name: str, text: str, canonical: set) -> bool:
    if extract_skills(name) & canonical:  # e.g. "scikit-learn" / "sklearn" / "Python"
        return True
    for alias in _aliases(name):
        if alias in AMBIGUOUS:
            pattern, flags = r"\b(" + re.escape(alias.capitalize()) + "|" + re.escape(alias.upper()) + r")\b", 0
        else:
            pattern, flags = r"(?<![A-Za-z0-9+#.])" + re.escape(alias) + r"(?![A-Za-z0-9+#])", re.IGNORECASE
        if re.search(pattern, text, flags):
            return True
    return False


def compare_software(role: dict, text: str) -> dict:
    canonical = extract_skills(text)
    items, have_w, total_w = [], 0, 0
    for sw in role.get("software", []):
        weight = 1 + (1 if sw.get("hot") else 0) + (2 if sw.get("in_demand") else 0)
        have = _mentions(sw["name"], text, canonical)
        total_w += weight
        have_w += weight if have else 0
        items.append({**sw, "weight": weight, "status": "have" if have else "missing"})
    missing = sorted((i for i in items if i["status"] == "missing"), key=lambda i: (-i["weight"], i["name"]))
    return {
        "software": items,
        "matched": sum(1 for i in items if i["status"] == "have"),
        "total": len(items),
        "percent": round(100 * have_w / total_w, 1) if total_w else None,
        "missing_top": [i["name"] for i in missing[:6]],
    }