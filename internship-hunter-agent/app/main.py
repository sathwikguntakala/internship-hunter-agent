"""FastAPI app: JSON API plus the dashboard."""
import base64
import csv
import io
import logging
import secrets
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from . import config, db, graph, llm
from .resume import build_profile, read_resume
from .sources import make_job

log = logging.getLogger("hunter")
STATIC = Path(__file__).parent / "static"
start_lock = threading.Lock()   # one run at a time
review_lock = threading.Lock()  # one decision at a time


@asynccontextmanager
async def lifespan(app):
    db.init()
    app.state.graph = graph.build()
    yield


app = FastAPI(title="Internship Hunter Agent", lifespan=lifespan)


@app.middleware("http")
async def password(request: Request, call_next):
    if config.APP_PASSWORD and request.url.path != "/health":
        try:
            sent = base64.b64decode(request.headers.get("authorization", "")[6:]).decode().split(":", 1)[1]
        except (ValueError, IndexError):
            sent = ""
        if not secrets.compare_digest(sent.encode(), config.APP_PASSWORD.encode()):
            return Response("Password required", 401, {"WWW-Authenticate": 'Basic realm="Internship Hunter"'})
    return await call_next(request)


class Prefs(BaseModel):
    roles: list[str] = Field(default=["machine learning", "data science", "python developer", "AI"],
                             min_length=1, max_length=8)
    internships_only: bool = True
    paid_only: bool = True
    min_score: int = Field(45, ge=0, le=100)
    max_drafts: int = Field(5, ge=1, le=15)
    demo: bool = False


class ImportJob(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field("", max_length=200)
    url: str = Field("", max_length=1000)
    location: str = Field("", max_length=200)
    description: str = Field(min_length=30, max_length=20000)


class Decision(BaseModel):
    action: Literal["approve", "reject", "redraft"]
    letter: str = Field("", max_length=10000)
    feedback: str = Field("", max_length=500)


def start_run(state):
    resume = db.get_setting("resume")
    if not resume:
        raise HTTPException(400, "Add your resume first.")
    with start_lock:
        if db.any_running():
            raise HTTPException(409, "A run is already in progress.")
        run_id = uuid.uuid4().hex[:12]
        db.create_run(run_id)
    if not state.get("imported"):
        db.clear_samples()
    payload = {"run_id": run_id, "resume": resume, "profile": build_profile(resume), **state}

    def work():
        try:
            graph.execute(app.state.graph, run_id, payload)
        except Exception as exc:
            log.exception("Run failed")
            db.set_run(run_id, "failed", f"{type(exc).__name__}: {str(exc)[:200]}")

    threading.Thread(target=work, daemon=True).start()
    return {"run_id": run_id}


def saved_prefs():
    return Prefs(**(db.get_setting("prefs") or {}))


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/state")
def state():
    jobs = db.list_jobs()
    count = lambda *names: sum(j["status"] in names for j in jobs)
    approved, rejected = count("approved", "applied"), count("rejected")
    resume = db.get_setting("resume")
    return {"profile": build_profile(resume) if resume else None, "prefs": saved_prefs(), "jobs": jobs,
            "run": db.get_run(), "ai": config.LLM_MODEL if llm.enabled() else None,
            "stats": {"found": len(jobs), "pending": count("pending"), "approved": approved,
                      "applied": count("applied"),
                      # Of the jobs you decided on, how many did you want? This is the shortlist's precision.
                      "precision": round(100 * approved / (approved + rejected)) if approved + rejected else None}}


@app.post("/api/resume")
async def upload_resume(file: UploadFile):
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        raise HTTPException(413, "The file is larger than 5 MB.")
    try:
        text = read_resume(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    db.set_setting("resume", text)
    return build_profile(text)


@app.post("/api/runs", status_code=202)
def run(prefs: Prefs):
    prefs.roles = [r.strip() for r in prefs.roles if r.strip()]
    if not prefs.roles:
        raise HTTPException(400, "Add at least one role.")
    result = start_run({"prefs": prefs.model_dump()})
    db.set_setting("prefs", prefs.model_dump())
    return result


@app.post("/api/jobs/import", status_code=202)
def import_job(body: ImportJob):
    job = make_job("Added by you", body.title, body.company, body.url, body.description, body.location)
    if job["id"] in db.handled_ids():
        raise HTTPException(409, "This job is already in your list.")
    return start_run({"prefs": saved_prefs().model_dump(), "imported": True, "found": {job["id"]: job}})


@app.post("/api/jobs/{job_id}/decision")
def decision(job_id: str, body: Decision):
    if body.action == "redraft" and not llm.enabled():
        raise HTTPException(400, "Rewriting needs an LLM_API_KEY. You can still edit the letter yourself.")
    with review_lock:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(404, "Job not found.")
        if job["status"] != "pending":
            raise HTTPException(409, "This job is not waiting for a decision.")
        graph.decide(app.state.graph, job["run_id"], {"job_id": job_id, **body.model_dump()})
    return db.get_job(job_id)


@app.post("/api/jobs/{job_id}/applied")
def applied(job_id: str):
    job = db.get_job(job_id)
    if not job or job["status"] != "approved":
        raise HTTPException(409, "Only an approved job can be marked as applied.")
    db.update_job(job_id, status="applied")
    return db.get_job(job_id)


@app.get("/api/export.csv")
def export():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Title", "Company", "Score", "Status", "Pay", "Location", "Source", "Link"])
    # A leading quote stops spreadsheet apps running text from a job post as a formula.
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" and v else v
    for j in db.list_jobs():
        writer.writerow([safe(v) for v in (j["title"], j["company"], j["score"], j["status"], j["pay"],
                                          j["location"], j["source"], j["url"])])
    return Response("\ufeff" + out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=internships.csv"})
