"""Serve the sorting line: the belt picture, what was seen on it and the planned arm motions."""

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .taco import ROOT

app = FastAPI(title="RecycleSort")


@app.get("/api/recording/{name}")
def recording(name: str) -> FileResponse:
    files = {"belt.json", "belt.jpg", "cycles.json"}
    return FileResponse(ROOT / "recordings" / (name if name in files else "missing"))


if (ROOT / "web" / "dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "web" / "dist", html=True), name="web")
