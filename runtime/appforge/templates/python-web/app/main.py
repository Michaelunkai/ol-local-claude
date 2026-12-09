"""__APP_NAME__: FastAPI app. Page at /, JSON API at /api/items, health at /health.

Add a feature: 1) store.py function  2) pydantic model if it takes input  3) route here
4) a test in tests/test_api.py  5) a DEMANDS.md line that names the visible text.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator

from . import store

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.init_db()
    yield


app = FastAPI(title="__APP_NAME__", version="1.0.0", lifespan=lifespan)


class ItemIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=1000)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value


class ItemOut(BaseModel):
    id: int
    title: str
    note: str
    created_at: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app": app.title}


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "index.html", {"items": store.list_items(), "app_title": app.title})


@app.get("/api/items", response_model=list[ItemOut])
def list_items() -> list[dict]:
    return store.list_items()


@app.post("/api/items", response_model=ItemOut, status_code=201)
def add_item(body: ItemIn) -> dict:
    return store.add_item(body.title, body.note.strip())


@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: int) -> Response:
    if not store.delete_item(item_id):
        raise HTTPException(status_code=404, detail=f"item {item_id} not found")
    return Response(status_code=204)
