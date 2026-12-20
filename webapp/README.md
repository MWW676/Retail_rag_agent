# Retail RAG workbench

A read-only JSON API (`webapp/api/`) over the real pipeline, run logs and evaluation code, plus a React front end
(`webapp/web/`) that is built page by page. The API adds no metric logic: it calls `src/` (including
`src/evaluation/`) and reshapes the results.

## Run

Development (API with auto-reload, front end with hot reload; open http://localhost:5173, Ctrl+C stops both):

```bash
pip install -r webapp/requirements.txt
bash webapp/dev.sh
```

It is the same as running the two processes yourself in two terminals:

```bash
uvicorn webapp.api.main:app --port 8000        # API; interactive docs at http://localhost:8000/docs
cd webapp/web && npm install && npm run dev    # front end at http://localhost:5173 (proxies /api to :8000)
```

Single process (no hot reload): `cd webapp/web && npm run build`, then `uvicorn webapp.api.main:app --port 8000` and open
http://localhost:8000. The API serves `webapp/web/dist` at `/` when it exists.

## Pages

| Page | State |
|---|---|
| Ask (home + result) | built. Replays a saved run, no model call: answer, run trace, checks with evidence, retrieved chunks |
| Knowledge base, Retrieval, Generation, Prompts, Dashboard, Experiments | planned, shown dimmed in the nav |

The Ask page replays run `ad3401cb` (config in `webapp/web/src/config.js`). It needs `data/runs/runs.jsonl`, which is
git-ignored, so a fresh clone cannot replay until a snapshot is added (see `webapp/snapshots/` for the pattern).
`webapp/mockup/home.html` is the static design reference for this page.

Endpoints: `/api/kb/*`, `/api/index/*`, `/api/search/{ask,replay}`, `/api/runs*`, `/api/configs*`,
`/api/prompts*`, `/api/experiments/chunk-sweep`, `/api/labels/summary`, `/api/judge/status`.
`RAG_CHROMA_PATH` can point the API at a copy of `data/chroma` if SQLite cannot lock the original folder.
