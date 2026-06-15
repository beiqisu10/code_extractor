#!/usr/bin/env python
"""
Image code extraction web app.

The home page lives in templates/index.html. The upload API runs OCR from a
temporary file and returns the extracted code without storing uploaded images.
"""

import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

app = FastAPI(title="Image Code Extractor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MAX_FILE_SIZE = 16 * 1024 * 1024

_ocr_engine: Any | None = None


def get_ocr_engine() -> Any:
    """Lazy-load PaddleOCR so the app can start before the first upload."""
    global _ocr_engine

    if _ocr_engine is None:
        os.environ.setdefault("FLAGS_use_mkldnn", "0")
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise RuntimeError("PaddleOCR is not installed. Please install project dependencies first.") from exc

        print("Initializing PaddleOCR...")
        _ocr_engine = PaddleOCR(
            lang="ch",
            enable_mkldnn=False,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
        print("PaddleOCR initialized.")

    return _ocr_engine


def clean_extracted_text(text_lines: list[str]) -> str:
    """Clean OCR text by removing common line numbers and UI noise."""
    cleaned_lines = []

    for line in text_lines:
        cleaned_line = re.sub(r"^\s*\d+\.?\s*", "", line)

        skip_patterns = [
            r"^COMMAND$",
            r"^OUTLINE$",
            r"^TIMELINE$",
            r"^EXPLORER$",
            r"^HELP$",
            r"^Gut$",
            r"^MAGIC$",
            r"^```",
            r"^---$",
        ]
        if any(re.match(pattern, cleaned_line.strip(), re.IGNORECASE) for pattern in skip_patterns):
            continue

        cleaned_line = re.sub(r"^MAGIC\s+", "", cleaned_line)
        cleaned_line = re.sub(r"^[\w\-]+>?\s+", "", cleaned_line)

        if cleaned_line.strip():
            cleaned_lines.append(cleaned_line.rstrip())

    result_lines = []
    prev_empty = False
    for line in cleaned_lines:
        is_empty = len(line.strip()) == 0
        if not (is_empty and prev_empty):
            result_lines.append(line)
        prev_empty = is_empty

    return "\n".join(result_lines)


def extract_lines_from_ocr_result(result: Any) -> list[str]:
    """Handle common PaddleOCR 2.x/3.x response shapes."""
    if not result:
        return []

    if isinstance(result, dict):
        rec_texts = result.get("rec_texts")
        if isinstance(rec_texts, list):
            return [str(text) for text in rec_texts if str(text).strip()]
        return []

    if isinstance(result, list):
        lines: list[str] = []
        for item in result:
            if isinstance(item, dict):
                lines.extend(extract_lines_from_ocr_result(item))
            elif (
                isinstance(item, list)
                and len(item) >= 2
                and isinstance(item[1], (tuple, list))
                and item[1]
            ):
                lines.append(str(item[1][0]))
            elif isinstance(item, list):
                lines.extend(extract_lines_from_ocr_result(item))
        return [line for line in lines if line.strip()]

    return []


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.post("/upload")
async def upload_image(file: UploadFile = File(...)):
    filename = file.filename or "upload"
    file_ext = Path(filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file_ext}")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File is too large. Maximum size is 16 MB.")

    temp_path = Path(tempfile.gettempdir()) / f"{uuid.uuid4().hex}{file_ext}"
    temp_path.write_bytes(content)

    try:
        print(f"Running OCR for: {filename}")
        ocr = get_ocr_engine()
        result = ocr.ocr(str(temp_path))
        extracted_lines = extract_lines_from_ocr_result(result)
        extracted_code = clean_extracted_text(extracted_lines)
    except Exception as exc:
        print(f"OCR failed: {exc}")
        raise HTTPException(status_code=500, detail=f"OCR failed: {exc}") from exc
    finally:
        temp_path.unlink(missing_ok=True)

    return {
        "success": True,
        "code": extracted_code,
        "line_count": len(extracted_code.splitlines()),
        "filename": filename,
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "engine": "PaddleOCR"}


if __name__ == "__main__":
    import uvicorn

    print("Starting Image Code Extractor...")
    print("Open in your browser: http://127.0.0.1:8000")
    print("API docs: http://127.0.0.1:8000/docs")

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )
