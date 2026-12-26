# Internship Hunter Agent

An AI agent that finds internships, scores each one against your resume, drafts a cover letter, and then **stops and waits for your approval**. It never sends anything by itself.

![Dashboard showing scored sample jobs](docs/dashboard.png)

*The screenshot uses the built-in sample jobs and a made-up resume.*

## How it works

```mermaid
flowchart LR
    R[Resume] --> A[Agent plans searches]
    A <-->|tool calls| T[search_jobs]
    T --- S[(Remotive, Jobicy, Arbeitnow)]
    A --> F[Filter and score]
    P[Job you paste] --> F
    F --> D[Draft letters]
    D --> H{{Paused: you decide}}
    H -->|rewrite| D
    H -->|approve or reject| E[(SQLite)]
```

1. **Agent:** the LLM calls the `search_jobs` tool, reads the results, and decides whether to search again (up to 4 rounds).
2. **Filter:** removes unpaid roles, senior roles, jobs not open to India, and jobs already seen.
3. **Score:** gives 0 to 100 points with a full breakdown.
4. **Draft:** writes a letter using only the resume, then flags any skill the resume does not mention.
5. **Review:** LangGraph `interrupt()` pauses the workflow. The state is saved in SQLite, so it survives a restart.

| Score part | Points | How it is measured |
|---|---|---|
| Skills | 45 | Share of the job's listed skills found in the resume |
| Role | 20 | Target role words in the title (full) or description (half) |
| Resume similarity | 20 | TF-IDF cosine similarity |
| Location | 15 | Open to India, needs checking, or not |

## Run it

You need Python 3.12 or 3.13.

```bash
git clone https://github.com/sathwikguntakala/internship-hunter-agent.git
cd internship-hunter-agent
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Mac or Linux
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000, upload your resume, tick **Use sample jobs**, and press **Find internships**. Untick it for live jobs.

### Turn on AI planning and letters

Without a key, the app uses a fixed search plan and template letters. To use an LLM:

1. Copy `.env.example` to `.env`.
2. Get a key from https://console.groq.com/keys and set `LLM_API_KEY`.
3. Restart the app.

Any OpenAI-compatible API works: change `LLM_BASE_URL` and `LLM_MODEL`. Your resume text is sent to the provider you choose.

### Docker

```bash
docker build -t internship-hunter .
docker run -p 127.0.0.1:8000:8000 --env-file .env internship-hunter
```

Data inside the container is lost when it is removed, unless you mount a volume and point `DB_PATH` and `CHECKPOINT_PATH` to it.

**Set `APP_PASSWORD` before putting the app online.** The app is built for one user, and it stores your resume.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The 28 tests cover scoring, filters, source parsing, the agent loop, AI failure, approval, and resuming after a restart. They do not use the network.

## Design choices

- **Fixed scoring rules instead of an LLM:** the same job always gets the same score, and each point can be explained.
- **No scraping:** it uses public job APIs, credits the source, and links to the original post. Results are cached for 6 hours to respect rate limits. For other sites, paste the post into **Add a job**.
- **Job posts are untrusted:** the prompt treats them as data, and the page never renders them as HTML.
- **Precision from real use:** the dashboard shows what share of the jobs you decided on were approved.

## Limits

- These boards list mostly full-time remote jobs, so live internship results can be few.
- Skills come from a fixed list in `app/skills.py`. Add yours there.
- Pay and location checks read the post's wording and can be wrong. Check the post before applying.
- The letter check finds unsupported skills, not every possible false claim. Read each letter.

## Author

Made by **Sathwik Guntakala**. [GitHub](https://github.com/sathwikguntakala) · [LinkedIn](https://www.linkedin.com/in/sathwik-guntakala-226213411) · [Portfolio](https://sathwik-guntakala.netlify.app/)
