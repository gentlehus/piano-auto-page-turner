"""
Staff Detection API Routes

Endpoints for detecting staff (stave) regions from:
- PDF scores
- Image files (scans, photos)
- Multi-page camera photo sequences
"""

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import List
import os
import aiofiles
import logging
import tempfile
import shutil

from services.staff_detection import StaffDetector
from services.pdf_utils import detect_file_type

logger = logging.getLogger(__name__)

router = APIRouter(tags=["staff-detection"])

staff_detector = StaffDetector()


# ── Helpers ─────────────────────────────────────────────────────────────────

def scores_dir() -> str:
    """Get the data/scores directory using DATA_DIR env var."""
    base = os.environ.get("DATA_DIR")
    if base:
        return os.path.join(base, "scores")
    # Fallback to backend/data/scores relative to cwd
    return os.path.join(os.getcwd(), "data", "scores")


# ── Request Models ───────────────────────────────────────────────────────────

class ScoreDetectionRequest(BaseModel):
    scoreId: str
    page: int = 1  # 0 = all pages


class MixedDetectionRequest(BaseModel):
    imagePaths: List[str]
    startPage: int = 1


# ── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/staffs/detect")
async def detect_from_score(request: ScoreDetectionRequest):
    """
    Detect staff regions from an already-uploaded score.

    The score must have been uploaded via POST /api/scores/upload.
    Set page=0 to detect on all pages of a PDF.
    """
    score_dir = os.path.join(scores_dir(), request.scoreId)
    if not os.path.exists(score_dir):
        raise HTTPException(status_code=404, detail=f"Score '{request.scoreId}' not found")

    # Find the score file
    score_file = None
    for fname in ["score.pdf", "score.png", "score.jpg", "score.jpeg", "score.webp"]:
        candidate = os.path.join(score_dir, fname)
        if os.path.exists(candidate):
            score_file = candidate
            break

    if score_file is None:
        raise HTTPException(status_code=404, detail=f"No score file found for '{request.scoreId}'")

    file_type = detect_file_type(score_file)
    logger.info(f"Staff detection: scoreId={request.scoreId}, type={file_type}, page={request.page}")

    try:
        if file_type == 'pdf':
            all_staffs = staff_detector.detect_from_pdf(score_file)
        else:
            all_staffs = staff_detector.detect_from_image(score_file, page=request.page or 1)

        clean_staffs = [
            {"id": s["id"], "page": s["page"], "bbox": s["bbox"]}
            for s in all_staffs
        ]

        return {
            "success": True,
            "staffs": clean_staffs,
            "scoreId": request.scoreId,
            "fileType": file_type,
        }

    except Exception as e:
        logger.error(f"Staff detection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/staffs/detect/images")
async def detect_from_uploaded_images(files: List[UploadFile] = File(...)):
    """
    Detect staffs from multiple uploaded image files (phone camera photos).

    Each uploaded file becomes one page in sequence order.
    Supports PNG, JPG, WebP, BMP. Max 50 images per request.

    Use this when you photographed each page of the score separately.
    """
    if len(files) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 images per request")

    temp_dir = tempfile.mkdtemp(prefix="staff_upload_")
    try:
        image_paths = []
        for i, f in enumerate(files):
            ext = os.path.splitext(f.filename or ".png")[1].lower() or ".png"
            out_path = os.path.join(temp_dir, f"img_{i:03d}{ext}")
            content = await f.read()
            async with aiofiles.open(out_path, "wb") as out:
                await out.write(content)
            image_paths.append(out_path)

        all_staffs = staff_detector.detect_from_images(image_paths, start_page=1)

        clean_staffs = [
            {"id": s["id"], "page": s["page"], "bbox": s["bbox"]}
            for s in all_staffs
        ]

        return {
            "success": True,
            "staffs": clean_staffs,
            "pageCount": len(files),
            "totalStaffs": len(clean_staffs),
        }

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@router.post("/staffs/detect/mixed")
async def detect_from_image_paths(request: MixedDetectionRequest):
    """
    Detect staffs from image paths already saved on disk.

    Body: {"imagePaths": ["/abs/path/img1.png", ...], "startPage": 1}
    """
    image_paths = request.imagePaths
    missing = [p for p in image_paths if not os.path.exists(p)]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing files: {missing[:3]}")

    all_staffs = staff_detector.detect_from_images(image_paths, start_page=request.startPage)

    clean_staffs = [
        {"id": s["id"], "page": s["page"], "bbox": s["bbox"]}
        for s in all_staffs
    ]

    return {
        "success": True,
        "staffs": clean_staffs,
        "pageCount": len(image_paths),
        "totalStaffs": len(clean_staffs),
    }