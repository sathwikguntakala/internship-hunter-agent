"""Job sources. Only public APIs that allow automated access are used, and no site is scraped."""
import hashlib
import html
import json
import re

import httpx

from . import config, db

SOURCES = ["remotive", "jobicy", "arbeitnow"]


def clean_html(text):
    text = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", text or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()


def make_job(source, title, company, url, description, location="", job_type="", salary="",
             remote=True, tags=(), posted=""):
    url = url if re.match(r"https?://", url or "") else ""
    key = url or f"{title}|{company}|{description}"
    return {"id": hashlib.sha256(key.encode()).hexdigest()[:16], "source": source,
            "title": html.unescape(title or "").strip(), "company": html.unescape(company or "").strip(),
            "url": url, "description": clean_html(description)[:8000], "location": location or "",
            "job_type": job_type or "", "salary": salary or "", "remote": bool(remote),
            "tags": list(tags or []), "posted": str(posted or "")}


def _get(url, params=None):
    r = httpx.get(url, params=params, timeout=25, follow_redirects=True,
                  headers={"User-Agent": "internship-hunter-agent/1.0"})
    r.raise_for_status()
    return r.json()


def _as_text(value):
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value or "")


def fetch_remotive(_query):
    # The full list is fetched once and searched locally, to respect the daily limit.
    return [make_job("Remotive", j["title"], j["company_name"], j["url"], j.get("description"),
                     j.get("candidate_required_location"), (j.get("job_type") or "").replace("_", " "),
                     j.get("salary"), True, j.get("tags"), j.get("publication_date"))
            for j in _get("https://remotive.com/api/remote-jobs")["jobs"]]


def fetch_jobicy(query):
    jobs = _get("https://jobicy.com/api/v2/remote-jobs", {"count": 100, "tag": query}).get("jobs") or []
    out = []
    for j in jobs:
        low, high = j.get("salaryMin"), j.get("salaryMax")
        salary = f"{low or ''}-{high or ''} {j.get('salaryCurrency') or ''}".strip(" -") if low or high else ""
        out.append(make_job("Jobicy", j["jobTitle"], j["companyName"], j["url"],
                            j.get("jobDescription") or j.get("jobExcerpt"), _as_text(j.get("jobGeo")),
                            _as_text(j.get("jobType")), salary, True, j.get("jobIndustry"), j.get("pubDate")))
    return out


def fetch_arbeitnow(_query):
    jobs = []
    for page in (1, 2, 3):
        data = _get("https://www.arbeitnow.com/api/job-board-api", {"page": page}).get("data") or []
        jobs += [make_job("Arbeitnow", j["title"], j["company_name"], j["url"], j.get("description"),
                          j.get("location"), _as_text(j.get("job_types")), "", j.get("remote"),
                          j.get("tags"), j.get("created_at")) for j in data]
        if not data:
            break
    return jobs


FETCHERS = {"remotive": fetch_remotive, "jobicy": fetch_jobicy, "arbeitnow": fetch_arbeitnow}


def matches(job, query):
    """Every word of the query must appear in the job."""
    text = f"{job['title']} {job['job_type']} {' '.join(job['tags'])} {job['description']}".lower()
    return all(re.search(rf"(?<!\w){re.escape(w)}", text) for w in query.lower().split())


def search_jobs(source, query, demo=False):
    query = query.strip()[:80]
    if len(query) < 2:
        raise ValueError("The search query is too short.")
    if demo:
        jobs = [make_job(**j) for j in json.loads(config.SAMPLE_JOBS.read_text(encoding="utf-8"))]
    else:
        if source not in FETCHERS:
            raise ValueError(f"Unknown source: {source}")
        key = f"{source}:{query.lower()}" if source == "jobicy" else source
        jobs = db.cache_get(key, config.CACHE_HOURS * 3600)
        if jobs is None:
            jobs = FETCHERS[source](query)
            db.cache_set(key, jobs)
    return [j for j in jobs if matches(j, query)]
