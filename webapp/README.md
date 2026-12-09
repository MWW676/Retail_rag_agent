# Retail RAG workbench API (no front end yet)

A read-only JSON API over the real pipeline, run logs and evaluation code. It adds no metric logic:
`webapp/api/` calls `src/` (including `src/evaluation/`) and reshapes the results. The first front end
was removed on 2026-12-07 and will be redesigned.

```bash
pip install -r webapp/requirements.txt
uvicorn webapp.api.main:app --port 8000        # interactive docs at http://localhost:8000/docs
```

Endpoints: `/api/kb/*`, `/api/index/*`, `/api/search/{ask,replay}`, `/api/runs*`, `/api/configs*`,
`/api/prompts*`, `/api/experiments/chunk-sweep`, `/api/labels/summary`, `/api/judge/status`.
`RAG_CHROMA_PATH` can point the API at a copy of `data/chroma` if SQLite cannot lock the original folder.
