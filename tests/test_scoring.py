import pytest

from app.letters import check_letter
from app.scoring import location_status, pay_status, reject_reason, score_jobs
from app.skills import extract_skills
from app.sources import make_job, matches

PREFS = {"roles": ["machine learning"], "internships_only": True, "paid_only": True}


def job(title="Machine Learning Intern", desc="Python and SQL", location="Worldwide", **kw):
    return make_job("Test", title, "Acme", "https://x.test/1", desc, location, **kw)


def test_skills_respect_word_boundaries():
    assert extract_skills("JavaScript and NoSQL") == ["JavaScript"]
    assert set(extract_skills("Python, C++ and ML.")) == {"Python", "C++", "Machine Learning"}


@pytest.mark.parametrize("text,expected", [
    ("This is an unpaid internship", "unpaid"), ("This is not an unpaid role. Stipend given", "paid"),
    ("Monthly stipend of 10,000", "paid"), ("Learn a lot", "not stated"), ("No stipend is offered", "unpaid")])
def test_pay(text, expected):
    assert pay_status(job(desc=text)) == expected


@pytest.mark.parametrize("location,remote,expected", [
    ("India", True, "yes"), ("Bengaluru, India", False, "yes"), ("Worldwide", True, "yes"), ("USA", True, "no"),
    ("Remote, USA", True, "no"), ("Remote", True, "check"), ("", True, "check"), ("Berlin", False, "no"),
    ("Indiana", True, "no")])
def test_location(location, remote, expected):
    assert location_status(job(location=location, remote=remote)) == expected


def test_filters():
    assert reject_reason(job(), PREFS) is None
    assert reject_reason(job(title="Internal Tools Engineer"), PREFS) == "not an internship"
    assert reject_reason(job(desc="unpaid"), PREFS) == "unpaid"
    assert reject_reason(job(title="Senior Junior Engineer"), {**PREFS, "internships_only": False}) == "senior role"


def test_better_match_scores_higher(resume):
    good = job(desc="Python, SQL, scikit-learn and Pandas for machine learning")
    bad = job(title="Sales Intern", desc="Call customers, use Excel and Tableau")
    ranked = score_jobs(resume, [bad, good], PREFS)
    assert ranked[0]["title"] == "Machine Learning Intern"
    assert all(0 <= j["score"] <= 100 for j in ranked)
    assert abs(sum(ranked[0]["breakdown"].values()) - ranked[0]["score"]) < 0.11


def test_search_needs_every_word():
    assert matches(job(), "machine intern") and not matches(job(), "java intern")


def test_letter_check_flags_invented_skill(resume):
    assert check_letter("I have used Kubernetes and Python.", resume, job()) == ["Kubernetes"]


def test_unsafe_link_is_dropped():
    assert make_job("T", "A", "B", "javascript:alert(1)", "x")["url"] == ""
