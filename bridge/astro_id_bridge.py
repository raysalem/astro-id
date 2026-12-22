import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse

app = FastAPI(title="astro-id Android Bridge")
# astro-id checkout that `uv run` uses (cwd); ASTRO_ID_REPO points the bridge at another checkout.
REPO = Path(os.environ.get("ASTRO_ID_REPO") or Path(__file__).resolve().parents[1])
OUTPUT_DIR = Path(tempfile.gettempdir()) / "astro_id_bridge_out"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_payload(raw_data: Any) -> dict[str, Any]:
    """Adapts varying astro-id JSON structures into the Android app's stable DTO."""
    entry = raw_data
    if isinstance(raw_data, list) and raw_data:
        entry = raw_data[0]
    elif isinstance(raw_data, dict):
        for key in ("results", "photos", "frames", "files"):
            if isinstance(raw_data.get(key), list) and raw_data[key]:
                entry = raw_data[key][0]
                break

    if not isinstance(entry, dict):
        return {"grade": None, "objects": []}

    raw_objs = (
        entry.get("objects")
        or entry.get("detections")
        or entry.get("labels")
        or entry.get("identifications")
        or []
    )
    objects = []
    if isinstance(raw_objs, list):
        for idx, item in enumerate(raw_objs):
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("label") or item.get("common_name") or item.get("id")
            if not name:
                continue
            group = item.get("group") or item.get("category") or item.get("type") or item.get("kind") or "star"
            raw_conf = item.get("confidence", item.get("score", 100))
            try:
                conf_val = float(raw_conf)
                conf = int(round(conf_val * 100)) if isinstance(raw_conf, float) and 0.0 <= conf_val < 1.0 else int(round(conf_val))
            except (TypeError, ValueError):
                conf = 100
            objects.append(
                {
                    "id": str(item.get("id") or f"obj_{idx}"),
                    "name": str(name),
                    "group": str(group),
                    "confidence": max(0, min(100, conf)),
                    "subtitle": item.get("designation") or item.get("catalog_id") or item.get("constellation"),
                }
            )

    raw_grade = entry.get("grade") or entry.get("quality") or entry.get("frame_grade")
    grade = None
    if isinstance(raw_grade, str):  # astro-id CONTRACT.md: frame grade is "A" | "B" | "C"
        q = entry.get("quality") if isinstance(entry.get("quality"), dict) else {}
        grade = {
            "verdict": {"A": "keep", "B": "review"}.get(raw_grade, "reject"),
            "focus_score": q.get("fwhm_px"),
            "trailing_px": None,
            "star_count": entry.get("stars"),
        }
    if isinstance(raw_grade, dict):
        grade = {
            "verdict": str(
                raw_grade.get("verdict")
                or raw_grade.get("suggestion")
                or raw_grade.get("decision")
                or raw_grade.get("status")
                or "review"
            ),
            "focus_score": raw_grade.get("focus_score", raw_grade.get("focus", raw_grade.get("hfd"))),
            "trailing_px": raw_grade.get("trailing_px", raw_grade.get("trailing")),
            "star_count": raw_grade.get("star_count", raw_grade.get("stars")),
        }

    return {"grade": grade, "objects": objects}


@app.get("/api/health")
def health():
    proc = subprocess.run(["uv", "run", "astro-id", "check", "--offline"], capture_output=True, text=True, cwd=REPO)
    return {
        "status": "ok" if proc.returncode == 0 else "error",
        "details": (proc.stdout or proc.stderr).strip(),
    }


@app.post("/api/solve")
async def solve_sky(
    file: UploadFile = File(...),
    site: str = Form(""),
    offset: str = Form(""),
):
    started = time.monotonic()
    job_id = uuid.uuid4().hex[:12]
    work_dir = OUTPUT_DIR / job_id
    out_dir = work_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    photo_path = work_dir / (file.filename or "photo.jpg")
    with photo_path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    # Real astro-id options (astro-id solve --help); site is "lat,lon" from the app.
    cmd = ["uv", "run", "astro-id", "solve", str(photo_path), "--overlay-dir", str(out_dir), "--json"]
    if site.strip():
        cmd.extend(["--site", site.strip()])
    if offset.strip() and offset.strip() != "+0m":
        cmd.extend(["--offset", offset.strip()])

    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)
    if proc.returncode != 0:
        return {"status": "error", "error": (proc.stderr or proc.stdout).strip()}

    annotated_candidates = list(work_dir.rglob(f"*{photo_path.stem}*_astro.jpg"))
    annotated_url = None
    if annotated_candidates:
        rel = annotated_candidates[0].relative_to(OUTPUT_DIR)
        annotated_url = f"/api/image/{rel.as_posix()}"

    parsed_raw = {}
    sidecar_candidates = list(work_dir.rglob("*.astro.json")) + list(work_dir.rglob("astro-id-results.json"))
    if proc.stdout.strip().startswith(("{", "[")):
        try:
            parsed_raw = json.loads(proc.stdout)
        except json.JSONDecodeError:
            parsed_raw = {}
    if not parsed_raw and sidecar_candidates:
        parsed_raw = json.loads(sidecar_candidates[0].read_text(encoding="utf-8"))

    normalized = _normalize_payload(parsed_raw)
    return {
        "status": "ok",
        "annotated_image_url": annotated_url,
        "solve_time_sec": round(time.monotonic() - started, 2),
        "grade": normalized["grade"],
        "objects": normalized["objects"],
    }


@app.post("/api/moon")
async def solve_moon(
    file: UploadFile = File(...),
    site: str = Form(""),
    time_utc: str = Form("", alias="time"),
):
    started = time.monotonic()
    job_id = uuid.uuid4().hex[:12]
    work_dir = OUTPUT_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)

    photo_path = work_dir / (file.filename or "moon.jpg")
    with photo_path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    cmd = ["uv", "run", "astro-id", "moon", str(photo_path), "--to", str(work_dir)]
    if time_utc.strip():
        cmd.extend(["--time", time_utc.strip()])
    if site.strip():
        cmd.extend(["--site", site.strip()])
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)
    if proc.returncode != 0:
        return {"status": "error", "error": (proc.stderr or proc.stdout).strip()}

    moon_candidates = list(work_dir.rglob(f"*{photo_path.stem}*_moon.jpg"))
    annotated_url = None
    if moon_candidates:
        rel = moon_candidates[0].relative_to(OUTPUT_DIR)
        annotated_url = f"/api/image/{rel.as_posix()}"

    return {
        "status": "ok",
        "annotated_image_url": annotated_url,
        "solve_time_sec": round(time.monotonic() - started, 2),
        "objects": [],
    }


@app.get("/api/image/{path:path}")
def get_image(path: str):
    target = (OUTPUT_DIR / path).resolve()
    if not str(target).startswith(str(OUTPUT_DIR.resolve())) or not target.exists():
        return {"error": "Not found"}
    return FileResponse(target, media_type="image/jpeg")
