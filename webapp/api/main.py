"""Web API entry point (like main.py and scripts/: it calls src/, src/ never imports it).

Run from the repo root:  uvicorn webapp.api.main:app --reload --port 8000
If webapp/web/dist exists (npm run build) the same server also serves the front end at /.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from webapp.api import deps
from webapp.api import routes_config, routes_evaluation, routes_experiments, routes_index, routes_kb, routes_library, routes_live, routes_runs, routes_search, routes_workbench

app = FastAPI(title="Retail RAG workbench API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
for module in (routes_kb, routes_index, routes_search, routes_live, routes_runs, routes_config, routes_experiments, routes_workbench, routes_evaluation, routes_library):
    app.include_router(module.router)


@app.get("/api/status")
def status():
    return {"live_available": deps.live_available(), "n_golden": len(deps.golden_items()),
            "chroma_path": str(deps.vector_store.collection_path), "has_runs_log": deps.RUNS_LOG.exists()}


DIST = deps.ROOT / "webapp" / "web" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        target = DIST / path
        return FileResponse(target if path and target.is_file() else DIST / "index.html")
