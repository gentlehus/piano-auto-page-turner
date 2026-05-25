"""
PDF and Image Utilities for Score Processing.

Handles:
- PDF → list of images (one per page)
- Directory of image files → sorted list of images
- Image validation and format normalization
- Camera photo processing (deskew, crop hints)
"""

import os
import subprocess
import logging
from pathlib import Path
from typing import List, Optional, Tuple
import uuid

logger = logging.getLogger(__name__)

# ── External tool availability ──────────────────────────────────────────

def _has_pdftoppm() -> bool:
    return subprocess.call(['which', 'pdftoppm'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0

def _has_convert() -> bool:
    return subprocess.call(['which', 'convert'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0

def _has_pymupdf() -> bool:
    try:
        import fitz
        return True
    except ImportError:
        return False


# ── Core conversion ────────────────────────────────────────────────────

def pdf_to_images(
    pdf_path: str,
    output_dir: Optional[str] = None,
    dpi: int = 150,
    prefix: str = "page",
) -> List[str]:
    """
    Convert PDF to list of PNG images (one per page).

    Tries in order:
      1. pdftoppm  (fast, reliable)
      2. ImageMagick convert
      3. PyMuPDF   (pure Python fallback)

    Args:
        pdf_path:   Path to input PDF
        output_dir: Directory for output images. If None, uses /tmp with UUID
        dpi:        Render resolution (default 150 DPI - good for OCR/staff detection)
        prefix:     Filename prefix for output pages

    Returns:
        List of absolute paths to rendered PNG images, one per page, sorted by page number.

    Raises:
        RuntimeError: If no conversion tool is available
    """
    if output_dir is None:
        output_dir = f"/tmp/pdf_render_{uuid.uuid4().hex[:8]}"
    os.makedirs(output_dir, exist_ok=True)

    pdf_path = os.path.abspath(pdf_path)

    # Try pdftoppm (preferred)
    if _has_pdftoppm():
        logger.info(f"Using pdftoppm for PDF→images at {dpi} DPI")
        out_pattern = os.path.join(output_dir, f"{prefix}")
        result = subprocess.run(
            ['pdftoppm', '-r', str(dpi), '-png', '-f', '1',
             '-l', '1000',  # max 1000 pages
             pdf_path, out_pattern],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            images = sorted(Path(output_dir).glob(f"{prefix}-*.png"))
            paths = [str(p) for p in images]
            logger.info(f"pdftoppm produced {len(paths)} pages")
            return paths
        else:
            logger.warning(f"pdftoppm failed: {result.stderr}")

    # Try ImageMagick
    if _has_convert():
        logger.info(f"Using ImageMagick convert for PDF→images at {dpi} DPI")
        result = subprocess.run(
            ['convert', '-density', str(dpi),
             f'{pdf_path}[0-999]',  # up to 1000 pages
             '-quality', '90',
             os.path.join(output_dir, f'{prefix}_%03d.png')],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            images = sorted(Path(output_dir).glob(f"{prefix}_*.png"))
            paths = [str(p) for p in images]
            logger.info(f"ImageMagick produced {len(paths)} pages")
            return paths
        else:
            logger.warning(f"ImageMagick convert failed: {result.stderr}")

    # Try PyMuPDF (pure Python, no external deps)
    if _has_pymupdf():
        logger.info(f"Using PyMuPDF for PDF→images at {dpi} DPI")
        import fitz
        doc = fitz.open(pdf_path)
        paths = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            # Zoom factor: DPI/72
            mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
            pix = page.get_pixmap(matrix=mat)
            out_path = os.path.join(output_dir, f"{prefix}_{page_num+1:03d}.png")
            pix.save(out_path)
            paths.append(out_path)
        doc.close()
        logger.info(f"PyMuPDF produced {len(paths)} pages")
        return paths

    raise RuntimeError(
        "No PDF rendering tool available. Install pdftoppm (poppler-utils) "
        "or ImageMagick, or pip install PyMuPDF"
    )


def images_from_dir(dir_path: str, extensions: Tuple[str, ...] = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')) -> List[str]:
    """
    Collect image files from a directory, sorted naturally by filename.

    Handles camera photo inputs where images may have arbitrary names
    (e.g. IMG_001.jpg, photo_2024.png).

    Args:
        dir_path:   Directory containing images
        extensions: Acceptable image file extensions

    Returns:
        Sorted list of absolute paths to image files
    """
    dir_path = os.path.abspath(dir_path)
    paths = []
    for ext in extensions:
        paths.extend(Path(dir_path).glob(f"*{ext}"))
        paths.extend(Path(dir_path).glob(f"*{ext.upper()}"))

    # Natural sort (IMG_2.jpg, IMG_10.jpg instead of IMG_10.jpg, IMG_2.jpg)
    def natural_key(p: Path):
        import re
        return [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', str(p))]

    paths.sort(key=natural_key)
    return [str(p) for p in paths]


def normalize_image(image_path: str, output_path: Optional[str] = None, max_width: int = 3000) -> str:
    """
    Normalize an image for consistent processing:
    - Convert to PNG
    - Cap resolution to max_width (preserving aspect ratio)
    - Auto-rotate based on EXIF orientation (for camera photos)

    Args:
        image_path:  Input image path
        output_path: Output path. If None, overwrites input.
        max_width:   Maximum width in pixels

    Returns:
        Path to normalized image
    """
    if output_path is None:
        output_path = image_path

    from PIL import Image
    import PIL.ImageOps

    img = Image.open(image_path)

    # EXIF orientation fix (camera photos)
    try:
        img = PIL.ImageOps.exif_transpose(img)
    except Exception:
        pass

    # Resize if too large
    if img.width > max_width:
        ratio = max_width / img.width
        new_height = int(img.height * ratio)
        img = img.resize((max_width, new_height), Image.LANCZOS)

    # Ensure RGB (some PDFs produce RGBA)
    if img.mode not in ('L', 'RGB'):
        img = img.convert('RGB')

    img.save(output_path, 'PNG', quality=85)
    logger.debug(f"Normalized {image_path} → {output_path} ({img.width}x{img.height})")
    return output_path


def detect_file_type(path: str) -> str:
    """
    Detect whether a file is PDF, image, or unknown.

    Returns: 'pdf' | 'image' | 'unknown'
    """
    path = path.lower()
    if path.endswith('.pdf'):
        return 'pdf'
    img_exts = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif')
    if any(path.endswith(e) for e in img_exts):
        return 'image'
    return 'unknown'


def ensure_images(
    source: str | List[str],
    temp_dir: Optional[str] = None,
    normalize: bool = True,
) -> List[str]:
    """
    Universal entry point: convert source(s) to a sorted list of image paths.

    Accepts:
      - Path to a PDF file
      - Path to a directory containing images
      - List of image file paths (from multi-file upload)

    Args:
        source:     PDF path, directory path, or list of image paths
        temp_dir:   Working directory for intermediate files
        normalize:  Whether to normalize images (deskew, resize)

    Returns:
        List of absolute image paths, sorted by page order
    """
    if temp_dir is None:
        temp_dir = f"/tmp/score_images_{uuid.uuid4().hex[:8]}"
    os.makedirs(temp_dir, exist_ok=True)

    # Single PDF
    if isinstance(source, str) and detect_file_type(source) == 'pdf':
        logger.info(f"Source is PDF: {source}")
        return pdf_to_images(source, output_dir=temp_dir, dpi=150)

    # Directory of images
    if isinstance(source, str) and os.path.isdir(source):
        logger.info(f"Source is directory: {source}")
        paths = images_from_dir(source)
        if normalize:
            normalized = []
            for p in paths:
                out = os.path.join(temp_dir, f"norm_{os.path.basename(p)}")
                normalized.append(normalize_image(p, out))
            return normalized
        return paths

    # List of image paths (multi-file upload)
    if isinstance(source, list):
        logger.info(f"Source is list of {len(source)} images")
        paths = []
        for i, p in enumerate(source):
            ext = os.path.splitext(p)[1].lower() or '.png'
            out = os.path.join(temp_dir, f"upload_{i:03d}{ext}")
            if normalize:
                normalize_image(p, out)
            else:
                import shutil
                shutil.copy(p, out)
            paths.append(out)
        return paths

    # Single image
    if isinstance(source, str) and detect_file_type(source) == 'image':
        out = os.path.join(temp_dir, f"single_{os.path.basename(source)}")
        if normalize:
            normalize_image(source, out)
        else:
            import shutil
            shutil.copy(source, out)
        return [out]

    raise ValueError(f"Cannot determine source type: {source!r}")