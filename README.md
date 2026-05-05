# ai-recruiter

Production-ready AI recruiting agent. Evaluates applicants against a structured rubric for a given role, runs head-to-head tournaments to break ties, audits for bias, and produces a hiring brief with evidence-cited justifications and tailored interview questions.

Designed as the foundation of a vertical SaaS — multi-tenant by `org_id` from day one, pluggable scorers, role templates, ATS adapter stubs, FastAPI + Typer CLI, SQLite-default storage with a one-line swap to Postgres.

## Why this design

Most "AI screen this resume" tools are a single LLM call against a job description. That's fast to ship and slow to trust: scores drift across runs, the model cites quotes that aren't in the resume, and it can't explain why candidate A beats candidate B when both score 8/10.

This project replaces the single LLM call with a deterministic, auditable funnel:

```mermaid
flowchart LR
    A[Resumes<br/>PDF / DOCX / TXT / JSON] --> B[Ingest<br/>+ LLM fallback parsing]
    B --> C[Hard Filter<br/>cheap, deterministic]
    C --> D[Rubric Scoring<br/>LLM + evidence validation]
    D --> E[Pairwise Tournament<br/>Swiss + Bradley-Terry]
    E --> F[Bias Audit<br/>redacted re-scoring]
    F --> G[Report<br/>Markdown + HTML + interview kit]
    D -.->|deterministic override| D
    G --> H[Decision]
    G --> I[Webhook: candidate.evaluated]
    G --> J[Webhook: decision.made]
```

Each stage is isolated, replayable, and instrumented:

1. **Ingest** — `pypdf` + `python-docx` + LinkedIn JSON. Cheap heuristic parsing first; an optional Haiku LLM pass cleans messy text.
2. **Hard filter** — must-have skills, years of experience, location, visa. **No tokens spent on disqualified candidates.**
3. **Rubric scoring** — one structured Sonnet call per surviving candidate. Scores every criterion in one shot. Every claim must cite a verbatim resume quote — quotes that aren't substring-matches of the source are rejected and retried once.
4. **Pairwise tournament** — Swiss-style head-to-heads on the top-K, ranked via Bradley-Terry MLE. See [`docs/adr/0001-pairwise-tournament-ranking.md`](docs/adr/0001-pairwise-tournament-ranking.md).
5. **Bias audit** — re-scores everyone with names / schools / pronouns redacted. Compares ranks via Kendall τ. Flags candidates whose rank shifts ≥3 positions or score shifts ≥1.5 points.
6. **Report** — markdown + HTML brief with evidence panels, side-by-side comparisons, and per-finalist interview kits targeting their weakest rubric areas.

## Quickstart

```bash
# clone, install, run the demo offline (no API key required):
make install
LLM_MODE=stub make demo

# the demo writes:
#   out/report.md   — Markdown hiring brief
#   out/report.html — same, plus styled HTML

# run with real Anthropic API:
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env
echo "LLM_MODE=anthropic" >> .env
make demo

# explore via FastAPI:
make api
# → curl http://127.0.0.1:8000/health
# → curl -X POST http://127.0.0.1:8000/evaluations -H 'X-Org-Id: demo' -H 'content-type: application/json' \
#       -d '{"role_yaml_path":"data/sample/roles/senior_backend.yaml","applicants_path":"data/sample/resumes"}'

# tests + lint:
make test
make lint
```

CLI:

```bash
recruit evaluate \
  --role data/sample/roles/senior_backend.yaml \
  --applicants data/sample/resumes \
  --out ./out
```

## Project layout

```
src/ai_recruiter/
├── agents/        Planner, evaluator, ranker. Where the LLM "decides" things.
├── pipelines/     Stages: ingest, hard_filter, rubric_score, tournament, bias_check, report.
├── parsers/       PDF, DOCX, TXT, LinkedIn JSON. + LLM fallback for messy formats.
├── scoring/       Pluggable BaseScorer registry. skill_match is the included deterministic example.
├── models/        Pydantic schemas — the contract between stages.
├── llm/           Async Anthropic wrapper. Structured outputs, content-hash cache, cost tracking, stub mode.
├── storage/       SQLAlchemy 2.x async + Alembic. Multi-tenant by org_id.
├── api/           FastAPI: POST /evaluations, GET /evaluations/{id}, GET /candidates/{id}/report.
├── cli/           Typer + rich progress bar.
├── ats/           Greenhouse / Lever / Workable adapter stubs.
├── webhooks/      Domain-event emitter (best-effort POST; persists to DB).
├── feedback/      Online re-ranker — recruiter labels nudge rubric weights.
└── reports/       Markdown + HTML rendering, interview-kit generator.
prompts/           Versioned Jinja2 prompt templates (rubric, pairwise, redaction, ...).
data/sample/       2 role YAMLs + 10 synthetic resumes (8 TXT, 2 PDF).
docs/adr/          Architecture decision records.
tests/             pytest. 30 tests, ~81% coverage on core directories.
```

## Key design decisions

### Structured outputs via `output_config.format`
Every LLM call uses Anthropic's JSON-schema mode (`output_config.format = {type: "json_schema", schema: ...}`). The schema is derived from a Pydantic model and stripped of constraints the API rejects (`minLength`, `maximum`, etc.) — Pydantic still enforces them client-side. See `src/ai_recruiter/llm/structured.py`.

### Evidence-citation enforcement
`Evidence.quote` fields must be verbatim substrings of the source resume (whitespace-normalized). The client walks the response, validates every quote, and retries once on miss with feedback. Kills the most common hallucination class.

### Two-layer caching
- **Anthropic prompt caching** (`cache_control: ephemeral`) on the stable system prompt — saves ~90% of input cost on repeated calls.
- **Local content-hash KV** in SQLite — re-running the demo costs $0.

### Stub mode
`LLM_MODE=stub` returns deterministic canned responses. The demo, tests, and CI all run offline. Stub handlers live in `src/ai_recruiter/llm/stub.py`, registered by prompt version.

### Models
- Sonnet 4.6 (`claude-sonnet-4-6`) — rubric scoring + pairwise judging.
- Haiku 4.5 (`claude-haiku-4-5`) — parsing fallback + redaction.
- Opus 4.7 (`claude-opus-4-7`) — premium tier, behind a config flag.

## How to extend

### Add a custom scorer
```python
# src/your_package/scorers.py
from ai_recruiter.scoring import BaseScorer, register_scorer
from ai_recruiter.models import Applicant, CriterionScore, Role, RubricCriterion

class CultureFitScorer(BaseScorer):
    name = "culture_fit"

    def score(self, applicant, role, criterion):
        # ... your logic, deterministic or otherwise
        return CriterionScore(criterion=criterion.name, score=..., rationale="...", evidence=[...])

register_scorer(CultureFitScorer())
```
Reference `culture_fit` from any role's `rubric[].scorer` field. The pipeline's LLM pass will be overridden for that one criterion.

### Add a role template
Drop a YAML in `data/sample/roles/` (or your tenant's role directory). See `senior_backend.yaml` for the schema — rubric, hard filter, nice-to-have skills, weights.

### Add a new prompt version
Bump `prompts/<name>.v1.j2` → `<name>.v2.j2`. Update the call site to pass the new `prompt_version`. The cache key includes the version, so old cached responses don't collide. Each call is logged with the prompt version, so you can audit what produced what.

### Wire up a real ATS source
`src/ai_recruiter/ats/{greenhouse,lever,workable}.py` are interface stubs (`raise NotImplementedError`). Drop the real HTTP client + auth into one — typically a day per vendor — and the rest of the pipeline picks it up unchanged.

### Swap to Postgres
Set `DATABASE_URL=postgresql+asyncpg://...`. The SQLAlchemy code is dialect-neutral; Alembic handles the migration (`make migrate`).

## Vertical-SaaS roadmap (next 5 features to build)

1. **Real auth + multi-tenant isolation** — JWT with per-tenant signing, row-level security, audit log of who accessed which candidate. Takes the `X-Org-Id` header trust model from "good for a demo" to "good for security review."
2. **Recruiter dashboard (web UI)** — React app reading from the FastAPI surface. Side-by-side candidate comparison, drag-to-reorder finalists, one-click feedback labels feeding the re-ranker.
3. **ATS sync** — Real Greenhouse + Lever adapters with two-way sync (pull applicants, push interview-kit notes back). Webhook-driven so new applications evaluate within seconds of submission.
4. **Cohort calibration** — Run the rubric on the team's *current* hires (the people we've kept and promoted) to pin the 7-vs-8 boundary in score space. Removes "what does an 8/10 mean for our team?" ambiguity.
5. **Conversational sourcing** — Reverse the pipeline: given a strong rubric profile, find candidates on LinkedIn / GitHub / public CVs that match it. Ties to `signals` (OSS contributions, publications, talks) which is currently the rubric's weakest deterministic dimension.

## Architecture decision records

- [`0001-pairwise-tournament-ranking.md`](docs/adr/0001-pairwise-tournament-ranking.md) — Why Swiss-style + Bradley-Terry instead of full round-robin or absolute scoring alone.

## License

Proprietary. Built on the Anthropic Python SDK; design follows current Anthropic best practices for structured outputs, prompt caching, and cost tracking.
