import json

from fastapi.testclient import TestClient

from app import config, graph, llm
from tests.conftest import wait


def start(client, resume, **prefs):
    assert client.post("/api/resume", files={"file": ("r.txt", resume)}).status_code == 200
    r = client.post("/api/runs", json={"demo": True, **prefs})
    assert r.status_code == 202, r.text
    return wait(client)


def by_status(client, status):
    return [j for j in client.get("/api/state").json()["jobs"] if j["status"] == status]


def test_run_needs_resume(client):
    assert client.post("/api/runs", json={"demo": True}).status_code == 400


def test_full_flow_waits_for_every_decision(client, resume):
    assert start(client, resume)["status"] == "waiting"
    pending = by_status(client, "pending")
    assert len(pending) >= 3
    titles = " ".join(j["company"] for j in client.get("/api/state").json()["jobs"])
    for removed in ("Brightleaf", "Harbor", "Cobalt", "Quarry"):  # unpaid, US only, senior, on-site
        assert removed not in titles
    first, *rest = pending
    r = client.post(f"/api/jobs/{first['id']}/decision", json={"action": "approve", "letter": "My edited letter"})
    assert r.json()["status"] == "approved" and r.json()["letter"] == "My edited letter"
    assert client.get("/api/state").json()["run"]["status"] == "waiting"
    assert client.post(f"/api/jobs/{first['id']}/decision", json={"action": "reject"}).status_code == 409
    for j in rest:
        client.post(f"/api/jobs/{j['id']}/decision", json={"action": "reject"})
    state = client.get("/api/state").json()
    assert state["run"]["status"] == "done"
    assert state["stats"]["precision"] == round(100 / len(pending))
    assert client.post(f"/api/jobs/{first['id']}/applied", json={}).json()["status"] == "applied"


def test_paused_review_survives_restart(env, resume):
    from app.main import app
    with TestClient(app) as c:
        start(c, resume)
        job = by_status(c, "pending")[0]
    with TestClient(app) as c:  # new graph, same database files
        r = c.post(f"/api/jobs/{job['id']}/decision", json={"action": "approve"})
        assert r.status_code == 200 and r.json()["status"] == "approved"


def test_import_job(client, resume):
    client.post("/api/resume", files={"file": ("r.txt", resume)})
    body = {"title": "Python Intern", "company": "Pasted", "description": "Python and SQL internship with a stipend for students"}
    assert client.post("/api/jobs/import", json=body).status_code == 202
    assert wait(client)["status"] == "waiting"
    assert by_status(client, "pending")[0]["company"] == "Pasted"
    assert client.post("/api/jobs/import", json=body).status_code == 409


def test_ai_agent_searches_again_and_redrafts(client, resume, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "test")
    seen = []

    def fake(messages, tools=None, temperature=0.3):
        if tools:
            step = sum(m["role"] == "assistant" for m in messages)
            seen.append(messages[-1])
            if step < 2:
                return {"content": None, "tool_calls": [graph._call(step, "remotive", ["machine learning intern", "nlp intern"][step])]}
            return {"content": "enough"}
        return {"content": "Kubernetes letter" if "asked for this change" in messages[-1]["content"] else "First letter"}

    monkeypatch.setattr(llm, "chat", fake)
    assert start(client, resume)["status"] == "waiting"
    assert json.loads(seen[1]["content"])["matches"] > 0  # the agent saw the first search's results
    job = by_status(client, "pending")[0]
    n = len(by_status(client, "pending"))
    r = client.post(f"/api/jobs/{job['id']}/decision", json={"action": "redraft", "feedback": "shorter"}).json()
    assert r["letter"] == "Kubernetes letter" and r["warnings"] == ["Kubernetes"] and r["status"] == "pending"
    assert len(by_status(client, "pending")) == n


def test_ai_failure_falls_back(client, resume, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "bad")
    def boom(*a, **k):
        raise llm.LLMError("HTTP 401")
    monkeypatch.setattr(llm, "chat", boom)
    run = start(client, resume)
    assert run["status"] == "waiting" and any("401" in e["message"] for e in run["events"])


def test_password_and_bad_upload(client, monkeypatch):
    assert client.post("/api/resume", files={"file": ("r.pdf", b"not a pdf")}).status_code == 400
    monkeypatch.setattr(config, "APP_PASSWORD", "secret")
    assert client.get("/api/state").status_code == 401
    assert client.get("/api/state", auth=("me", "secret")).status_code == 200
