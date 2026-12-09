"""Configs and prompt templates. Saving never overwrites an existing config file."""
import re

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from webapp.api import deps
from src.core.config import AppConfig

router = APIRouter(prefix="/api", tags=["config"])


class ConfigBody(BaseModel):
    config: dict


class SaveBody(ConfigBody):
    name: str


@router.get("/configs")
def list_configs():
    out = []
    for p in sorted(deps.CONFIGS.glob("*.yaml")):
        text = p.read_text(encoding="utf-8")
        try:
            data = yaml.safe_load(text) or {}
            AppConfig(**data)
            ok, err = True, None
        except Exception as e:
            data, ok, err = {}, False, str(e)
        out.append({"name": p.stem, "valid": ok, "error": err, "config": data, "yaml": text})
    return {"configs": out}


@router.post("/configs/validate")
def validate(body: ConfigBody):
    try:
        cfg = AppConfig(**body.config)
        return {"valid": True, "config": cfg.model_dump()}
    except ValidationError as e:
        return {"valid": False, "errors": [{"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in e.errors()]}


@router.post("/configs/save")
def save(body: SaveBody):
    if not re.fullmatch(r"[a-z0-9_\-]{1,40}", body.name):
        raise HTTPException(400, "Name must be 1-40 chars of a-z, 0-9, _ or -.")
    path = deps.CONFIGS / f"{body.name}.yaml"
    if path.exists():
        raise HTTPException(409, f"{path.name} already exists; choose a new name.")
    try:
        cfg = AppConfig(**body.config)
    except ValidationError as e:
        raise HTTPException(422, str(e))
    path.write_text(yaml.safe_dump(cfg.model_dump(), sort_keys=False), encoding="utf-8")
    return {"saved": str(path.relative_to(deps.ROOT))}


@router.get("/prompts")
def prompts():
    versions = sorted(p.stem.removeprefix("system_") for p in deps.PROMPTS.glob("system_v*.md"))
    return {"versions": versions}


@router.get("/prompts/{version}")
def prompt(version: str):
    if not re.fullmatch(r"v\d+", version):
        raise HTTPException(400, "Bad version.")
    s, u = deps.PROMPTS / f"system_{version}.md", deps.PROMPTS / f"user_{version}.md"
    if not s.exists():
        raise HTTPException(404, "No such prompt version.")
    return {"version": version, "system": s.read_text(encoding="utf-8"),
            "user": u.read_text(encoding="utf-8") if u.exists() else ""}
