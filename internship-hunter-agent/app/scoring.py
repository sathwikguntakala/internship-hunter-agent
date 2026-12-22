"""Filter and score jobs against the resume.

Scoring uses fixed rules instead of an LLM, so the same input always gives the
same score, every point can be explained, and the behaviour can be tested.
"""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .skills import extract_skills

WEIGHTS = {"skills": 45, "role": 20, "similarity": 20, "location": 15}

INTERN = re.compile(r"\b(intern|interns|internship|internships|trainee|working student|werkstudent|praktikum|praktikant)\b", re.I)
JUNIOR = re.compile(r"\b(junior|entry[- ]level|graduate|fresher|freshers)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr\.?|lead|principal|staff|manager|director|head of)(?!\w)", re.I)
UNPAID = re.compile(r"\b(unpaid|without (?:a )?(?:pay|stipend)|no stipend|non[- ]paid|stipend\s*:\s*(?:none|nil|no))\b", re.I)
NOT_UNPAID = re.compile(r"\b(?:not|never|isn't|no)\s+(?:an?\s+)?unpaid\b", re.I)
PAID = re.compile(r"(stipend|salary|compensation|per month|/month|per hour|\bpaid internship)", re.I)
OPEN_LOCATION = re.compile(r"\b(worldwide|anywhere|global|india|asia|apac)\b", re.I)


def is_internship(job):
    return bool(INTERN.search(f"{job['title']} {job['job_type']}"))


def pay_status(job):
    text = f"{job['title']} {job['description']}"
    if UNPAID.search(NOT_UNPAID.sub("", text)):
        return "unpaid"
    return "paid" if job["salary"] or PAID.search(text) else "not stated"


def location_status(job):
    """Can someone in India take this job? Returns yes, check or no."""
    location = job["location"].strip()
    if re.search(r"\bindia\b", location, re.I):
        return "yes"
    if not job["remote"]:
        return "no"
    if not location or job["source"] == "Arbeitnow":
        return "check"  # Arbeitnow gives the office city even when the job is remote
    # A bare "Remote" names no country, so it is worth checking. "Remote, USA" is not open.
    if not re.sub(r"\bremote\b|\W", "", location, flags=re.I):
        return "check"
    return "yes" if OPEN_LOCATION.search(location) else "no"


def reject_reason(job, prefs):
    if prefs["internships_only"]:
        if not is_internship(job):
            return "not an internship"
    elif not is_internship(job) and not JUNIOR.search(f"{job['title']} {job['job_type']}"):
        return "not entry level"
    if SENIOR.search(job["title"]) and not is_internship(job):
        return "senior role"
    if prefs["paid_only"] and pay_status(job) == "unpaid":
        return "unpaid"
    if location_status(job) == "no":
        return "not open to India"
    return None


def role_match(job, roles):
    """Best share of role words found in the title, or half credit in the description."""
    title, body = job["title"].lower(), job["description"].lower()
    has = lambda word, text: re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text)
    best = 0.0
    for role in roles:
        words = [w for w in re.findall(r"[a-z+#]+", role.lower()) if w not in {"intern", "internship"}]
        if words:
            best = max(best, sum(1.0 if has(w, title) else 0.5 if has(w, body) else 0 for w in words) / len(words))
    return best


def similarities(resume_text, jobs):
    docs = [resume_text] + [f"{j['title']} {j['description']}" for j in jobs]
    try:
        matrix = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit_transform(docs)
    except ValueError:  # no usable words
        return [0.0] * len(jobs)
    return cosine_similarity(matrix[0], matrix[1:])[0].tolist()


def score_jobs(resume_text, jobs, prefs):
    if not jobs:
        return []
    mine = set(extract_skills(resume_text))
    scored = []
    for job, sim in zip(jobs, similarities(resume_text, jobs)):
        wanted = extract_skills(f"{job['title']} {job['description']} {' '.join(job['tags'])}")
        matched = [s for s in wanted if s in mine]
        location = location_status(job)
        shares = {
            # A post that lists no known skills gets a low neutral value, not full marks.
            "skills": len(matched) / len(wanted) if wanted else 0.3,
            "role": role_match(job, prefs["roles"]),
            "similarity": min(1.0, sim / 0.35),  # 0.35 is already a strong resume-to-job match
            "location": {"yes": 1.0, "check": 0.5, "no": 0.0}[location],
        }
        parts = {k: round(WEIGHTS[k] * v, 1) for k, v in shares.items()}
        scored.append({**job, "score": round(sum(parts.values()), 1), "breakdown": parts,
                       "matched": matched, "missing": [s for s in wanted if s not in mine],
                       "pay": pay_status(job), "eligibility": location})
    return sorted(scored, key=lambda j: j["score"], reverse=True)
