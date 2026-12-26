"""Parsers are tested on responses shaped like each API's documentation, without the network."""
from app import db, sources

REPLIES = {
    "remotive": {"jobs": [{"id": 1, "url": "https://remotive.com/1", "title": "ML Intern", "company_name": "A",
                           "job_type": "internship", "candidate_required_location": "Worldwide", "salary": "",
                           "description": "<p>Python &amp; SQL</p><script>x</script>", "publication_date": "2026-12-01"}]},
    "jobicy": {"jobs": [{"id": 2, "url": "https://jobicy.com/2", "jobTitle": "ML Intern &#8211; AI", "companyName": "B",
                         "jobIndustry": ["Data Science"], "jobType": ["Internship"], "jobGeo": "APAC",
                         "jobDescription": "<p>Python</p>", "salaryMin": 100, "salaryMax": 200, "salaryCurrency": "USD"}]},
    "arbeitnow": {"data": [{"slug": "c", "url": "https://www.arbeitnow.com/c", "title": "ML Intern", "company_name": "C",
                            "description": "Python", "remote": True, "tags": ["AI"], "job_types": ["internship"],
                            "location": "Berlin", "created_at": 1790000000}]},
}


def test_all_sources_parse_and_cache(env, monkeypatch):
    db.init()
    calls = []

    def fake(url, params=None):
        calls.append(url)
        return next(v for k, v in REPLIES.items() if k in url)

    monkeypatch.setattr(sources, "_get", fake)
    for name in sources.SOURCES:
        jobs = sources.search_jobs(name, "ml intern")
        assert jobs and jobs[0]["title"].startswith("ML Intern") and "<" not in jobs[0]["description"]
    before = len(calls)
    sources.search_jobs("remotive", "python")
    assert len(calls) == before, "a second Remotive search must use the cache"
