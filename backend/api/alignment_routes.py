"""
Alignment API Routes

REST endpoints for alignment project persistence.
Staff detection: /api/staffs/detect (staff_routes.py)
"""

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import List, Optional
import logging
import os
import tempfile
import shutil

from services.alignment_service import AlignmentService
from services.staff_detection import StaffDetector
import aiofiles

logger = logging.getLogger(__name__)

router = APIRouter(tags=["alignment"])

# Initialize service
alignment_service = AlignmentService()
staff_detector = StaffDetector()


# ── Staff Detection Models ────────────────────────────────────────────────

class StaffDetectionRequest(BaseModel):
    """Detect staff regions from an already-uploaded score file."""
    scoreId: str
    page: int = 1  # 0 = all pages (PDF only)


class StaffDetectionImagesRequest(BaseModel):
    """Align a list of image paths already on disk as a score."""
    imagePaths: List[str]
    startPage: int = 1


# ── Alignment Models ───────────────────────────────────────────────────────

class AlignmentSaveRequest(BaseModel):
    scoreId: str
    pdfUrl: str
    midiUrl: str
    staffs: List[dict]
    alignments: List[dict]


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/alignment/save")
async def save_alignment(request: AlignmentSaveRequest):
    """Save alignment project (staffs + MIDI alignment data)."""
    try:
        project = {
            "scoreId": request.scoreId,
            "pdfUrl": request.pdfUrl,
            "midiUrl": request.midiUrl,
            "staffs": request.staffs,
            "alignments": request.alignments,
            "metadata": {
                "version": "0.1.0",
                "createdAt": "",
                "updatedAt": "",
            }
        }
        success = alignment_service.save(project)
        if success:
            return {"success": True, "message": "Alignment saved"}
        raise HTTPException(status_code=500, detail="Failed to save alignment")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Save alignment failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/alignment/{score_id}")
async def load_alignment(score_id: str):
    """Load alignment project by score ID."""
    project = alignment_service.load(score_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Alignment not found")
    return project


@router.delete("/alignment/{score_id}")
async def delete_alignment(score_id: str):
    """Delete alignment project."""
    success = alignment_service.delete(score_id)
    if success:
        return {"success": True, "message": "Alignment deleted"}
    return {"success": False, "message": "Alignment not found"}


# ── Staff Detection Endpoints ──────────────────────────────────────────────

def _scores_dir() -> str:
    """Get data/scores directory, falling back to backend/data/scores."""
    base = os.environ.get("DATA_DIR")
    if base:
        return os.path.join(base, "scores")
    return os.path.join(os.getcwd(), "data", "scores")


@router.post("/staff-detection")
async def detect_staffs(request: StaffDetectionRequest):
    """
    Detect staff regions from an already-uploaded score file.

    Looks for score.{pdf,png,jpg,jpeg,webp} inside data/scores/{scoreId}/.
    Set page=0 to detect on all pages (PDF only).
    """
    score_dir = os.path.join(_scores_dir(), request.scoreId)
    if not os.path.exists(score_dir):
        raise HTTPException(status_code=404, detail=f"Score '{request.scoreId}' not found")

    # Find score file
    score_file = None
    for fname in ["score.pdf", "score.png", "score.jpg", "score.jpeg", "score.webp"]:
        candidate = os.path.join(score_dir, fname)
        if os.path.exists(candidate):
            score_file = candidate
            break

    if score_file is None:
        raise HTTPException(status_code=404, detail=f"No score file found for '{request.scoreId}'")

    from services.pdf_utils import detect_file_type
    file_type = detect_file_type(score_file)
    logger.info(f"Staff detection: scoreId={request.scoreId}, type={file_type}, page={request.page}")

    try:
        if file_type == "pdf":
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
            "totalStaffs": len(clean_staffs),
        }

    except Exception as e:
        logger.error(f"Staff detection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/staff-detection/images")
async def detect_staffs_from_images(files: List[UploadFile] = File(...)):
    """
    Detect staff regions from multiple uploaded image files (e.g. phone photos).

    Each uploaded file becomes one page in sequence order.
    Supports PNG, JPG, WebP, BMP. Max 50 images per request.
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


@router.post("/staff-detection/images-path")
async def detect_staffs_from_image_paths(request: StaffDetectionImagesRequest):
    """
    Detect staffs from image paths already saved on disk.

    Body: {"imagePaths": ["/abs/path/img1.png", ...], "startPage": 1}
    """
    missing = [p for p in request.imagePaths if not os.path.exists(p)]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing files: {missing[:3]}")

    all_staffs = staff_detector.detect_from_images(request.imagePaths, start_page=request.startPage)

    clean_staffs = [
        {"id": s["id"], "page": s["page"], "bbox": s["bbox"]}
        for s in all_staffs
    ]

    return {
        "success": True,
        "staffs": clean_staffs,
        "pageCount": len(request.imagePaths),
        "totalStaffs": len(clean_staffs),
    }