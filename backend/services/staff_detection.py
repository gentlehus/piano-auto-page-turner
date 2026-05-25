"""
Staff Detection Service

Detects staff (stave) regions from PDF page images or photo scans.

Algorithm:
1. Convert to grayscale
2. Apply fixed threshold (127) instead of Otsu — Otsu fails for music scores
   (assumes ~50% black pixels, but music scores are 99% white → Otsu creates
   full-width artifacts that make bar and staff lines indistinguishable)
3. Horizontal projection (sum pixels per row)
4. Detect peaks: bars (>=50% span) and staff lines (0.3-1.5% span)
5. Validate staff lines using 42px spacing pattern
6. Group into staves and compute bounding boxes

Supports:
- Single image (PNG/JPG)
- Multiple images (e.g. phone camera photos, one per page)
- PDF file (converted to images internally)
"""

import os
import cv2
import numpy as np
import logging
from typing import List, Dict, Optional

from services.pdf_utils import (
    ensure_images,
    detect_file_type,
    pdf_to_images,
    normalize_image,
)

logger = logging.getLogger(__name__)


class StaffDetector:
    """
    Detect staff regions using OpenCV horizontal projection.

    For each staff returns a bounding box that encloses the full 5-line system.
    """

    def __init__(self, min_staff_height: int = 15, max_staff_height: int = 600):
        """
        Args:
            min_staff_height: Minimum bounding-box height for a valid staff.
                Default 15px handles tight-packed fragmented staff lines at 150DPI.
            max_staff_height: Maximum bounding-box height.
        """
        self.min_staff_height = min_staff_height
        self.max_staff_height = max_staff_height

    # ── Public API ────────────────────────────────────────────────────────

    def detect_from_image(self, image_path: str, page: int = 1) -> List[Dict]:
        img = self._load_image(image_path)
        if img is None:
            logger.error(f"Failed to load image: {image_path}")
            return []
        return self._detect(img, page=page)

    def detect_from_pdf(
        self,
        pdf_path: str,
        dpi: int = 150,
        max_pages: int = 50,
    ) -> List[Dict]:
        import tempfile

        if not os.path.exists(pdf_path):
            logger.error(f"PDF not found: {pdf_path}")
            return []

        temp_dir = tempfile.mkdtemp(prefix="staff_pdf_")
        try:
            image_paths = pdf_to_images(pdf_path, output_dir=temp_dir, dpi=dpi)
            if not image_paths:
                logger.error("PDF produced no images")
                return []

            image_paths = image_paths[:max_pages]
            logger.info(f"PDF {pdf_path}: {len(image_paths)} pages to process")

            all_staffs = []
            for page_idx, img_path in enumerate(image_paths, start=1):
                page_staffs = self.detect_from_image(img_path, page=page_idx)
                all_staffs.extend(page_staffs)
                logger.info(f"  Page {page_idx}: {len(page_staffs)} staffs")

            return all_staffs

        finally:
            import shutil
            try:
                shutil.rmtree(temp_dir)
            except Exception:
                pass

    def detect_from_images(
        self,
        image_paths: List[str],
        start_page: int = 1,
    ) -> List[Dict]:
        if not image_paths:
            return []

        all_staffs = []
        for page_offset, img_path in enumerate(image_paths):
            page = start_page + page_offset
            page_staffs = self.detect_from_image(img_path, page=page)
            all_staffs.extend(page_staffs)

        return all_staffs

    def detect(
        self,
        source: str | List[str],
        dpi: int = 150,
        start_page: int = 1,
    ) -> List[Dict]:
        if isinstance(source, list):
            image_paths = source
        elif isinstance(source, str):
            file_type = detect_file_type(source)
            if file_type == 'pdf':
                return self.detect_from_pdf(source, dpi=dpi)
            elif file_type == 'image':
                image_paths = [source]
            elif os.path.isdir(source):
                from services.pdf_utils import images_from_dir
                image_paths = images_from_dir(source)
            else:
                logger.error(f"Unknown source type: {source}")
                return []
        else:
            logger.error(f"source must be str or list, got {type(source)}")
            return []

        return self.detect_from_images(image_paths, start_page=start_page)

    # ── Internal ──────────────────────────────────────────────────────────

    def _load_image(self, path: str) -> Optional[np.ndarray]:
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        return img

    def _detect(self, img: np.ndarray, page: int = 1) -> List[Dict]:
        height, width = img.shape

        # ── Threshold ────────────────────────────────────────────────────────
        # Fixed 127 threshold preserves actual line widths (Otsu fails because
        # music scores are 99% white → Otsu creates full-width artifacts).
        _, thresh = cv2.threshold(img, 127, 255, cv2.THRESH_BINARY_INV)

        # ── Step 1: Find all full-width dark rows (bar/staff lines) ──────────
        # At 150DPI, both bar lines AND staff lines span most of the page width
        # (staff lines ~85%, bar lines ~90%). We detect them as "bar rows".
        # Groups of 5 bars at 42px spacing = 1 staff (5 staff lines).
        bar_th = int(width * 0.50)

        def widest_run(row: int) -> tuple:
            dark = np.where(thresh[row, :] > 0)[0]
            if len(dark) == 0:
                return (0, 0, 0)
            runs = []
            s = e = dark[0]
            for x in dark[1:]:
                if x == e + 1:
                    e = x
                else:
                    runs.append((s, e))
                    s = e = x
            runs.append((s, e))
            runs.sort(key=lambda r: r[1] - r[0])
            s, e = runs[-1]
            return (s, e, e - s + 1)

        bar_rows = []
        for r in range(height):
            s, e, w = widest_run(r)
            if w >= bar_th:
                bar_rows.append(r)

        if len(bar_rows) < 5:
            return []

        # ── Step 2: Merge consecutive bars (1-3px apart = same line) ──────────
        # Staff lines are rendered ~2px thick at 150DPI → appear as 2 rows.
        merged: List[int] = []
        group = [bar_rows[0]]
        for r in bar_rows[1:]:
            if r <= group[-1] + 3:
                group.append(r)
            else:
                merged.append(group[0])  # use first row of the group
                group = [r]
        merged.append(group[0])

        # ── Step 3: Group into staves (5 bars per staff) ──────────────────────
        # 5 staves per system at 42px spacing, systems separated by 110px.
        # Pattern: bars [194,195,236,278,319,361] → staff at 194,236,278,319,361
        # (bars 194+195 are the 1px-thick first staff line).
        staves: List[List[int]] = []
        i = 0
        while i + 4 <= len(merged):
            stave = merged[i:i + 5]
            # Verify 42px spacing within stave
            spacings = np.diff(stave)
            median_sp = float(np.median(spacings)) if len(spacings) > 0 else 42.0
            if 30 <= median_sp <= 55:
                staves.append(stave)
            i += 5

        if not staves:
            return []

        # ── Step 4: Build staff structures ───────────────────────────────────
        staffs: List[Dict] = []
        staff_num = 1

        for sys_idx, stave in enumerate(staves):
            if len(stave) < 5:
                continue

            # stave = [194, 236, 278, 319, 361] for first staff.
            # These ARE the 5 staff line positions (the "bar" detection found
            # the staff lines because they're nearly full-width at 150DPI).
            # Top of staff = stave[0] (first line)
            top = stave[0]
            bottom = stave[-1]
            staff_height = bottom - top

            if (staff_height < self.min_staff_height or
                    staff_height > self.max_staff_height):
                continue

            lines_info = [{"y": y, "confidence": 1.0} for y in stave]

            staffs.append({
                "id": f"staff_{page}_{staff_num:03d}",
                "bbox": {
                    "x": 0,
                    "y": top,
                    "width": width,
                    "height": staff_height,
                },
                "lines": lines_info,
                "lineCount": len(stave),
                "page": page,
                "systemIndex": sys_idx,
                "staffInSystem": staff_num - 1,
            })
            staff_num += 1

        logger.info(f"Page {page}: detected {len(staffs)} staffs (bars={len(bar_rows)}, merged={len(merged)}, staves={len(staves)})")
        return staffs

    def _validate_staff_pattern(
        self,
        peaks: List[int],
        thresh: np.ndarray,
        img_width: int,
    ) -> List[int]:
        """
        Filter peaks to keep only those that follow the 42px staff-line spacing pattern.

        Problem: At fixed127 threshold, BOTH staff lines (0.5-1.3%) and title text
        (0.9-1.1%) pass the 0.3% span filter. Title text has irregular spacing
        (2-8px between chars) while staff lines have regular spacing (42px).

        Solution: For each group of peaks, check if they follow 40-45px spacing.
        Discard groups that don't match the staff spacing pattern.
        """
        if len(peaks) < 3:
            return peaks

        peaks = sorted(peaks)
        spacings = np.diff(peaks)
        if len(spacings) == 0:
            return peaks

        # System split at large gaps (inter-system, >= 50px)
        p80 = float(np.percentile(spacings, 80))
        system_th = max(p80 * 0.6, 50.0)

        validated = []
        current_group = [peaks[0]]

        for i in range(1, len(peaks)):
            gap = peaks[i] - peaks[i - 1]
            if gap <= system_th:
                current_group.append(peaks[i])
            else:
                # Evaluate the group: check if it follows 40-45px spacing pattern
                if self._is_staff_group(current_group, img_width):
                    validated.extend(current_group)
                current_group = [peaks[i]]

        # Last group
        if current_group and self._is_staff_group(current_group, img_width):
            validated.extend(current_group)

        return sorted(set(validated))

    def _is_staff_group(self, group: List[int], img_width: int) -> bool:
        """
        Check if a group of peaks follows the 42px staff-line spacing pattern.

        Staff lines within a staff have 40-45px gaps. Title text has 2-8px gaps.
        Bar lines (>=50% span) are already filtered before this call.
        """
        if len(group) < 3:
            return False

        spacings = np.diff(group)
        if len(spacings) == 0:
            return False

        # Staff spacing: 40-45px per line
        # Check that at least 70% of spacings are in 35-50px range
        staff_spacing_count = sum(1 for s in spacings if 35 <= s <= 50)
        if staff_spacing_count < len(spacings) * 0.7:
            return False

        # Additional check: the group should span a reasonable height
        # 5 staff lines at 42px spacing = ~168px + padding = ~200px minimum
        # Title text groups are typically much shorter (spread over ~100px)
        group_span = group[-1] - group[0] if len(group) >= 2 else 0
        typical_spacing = float(np.median(spacings)) if len(spacings) > 0 else 42.0
        expected_min = typical_spacing * 3  # at least 3 lines of spacing
        if group_span < expected_min:
            return False

        return True

    def _build_staves_from_bars(
        self,
        bars: List[int],
        img_height: int,
        img_width: int,
        page: int,
    ) -> List[Dict]:
        """
        Build staves from detected bar positions.

        Detected bars at [194, 236, 278, 319, 361, 471, ...]:
        - Groups of ~5 consecutive bars with 42px gaps = one staff (5 staff lines)
        - The bar at the END of a group (e.g. 361) is the bar line
        - The 5 staff lines of that staff are: 4 preceding bars + the bar position itself
          (i.e., 194, 236, 278, 319, 361 for the first staff)
        """
        if len(bars) < 5:
            return []

        bars = sorted(bars)
        spacings = np.diff(bars)

        # System split at large gaps (inter-system, >= 50px)
        p80 = float(np.percentile(spacings, 80)) if len(spacings) > 0 else 100.0
        system_th = max(p80 * 0.6, 50.0)

        # Group bars into staves
        staves: List[List[int]] = []
        current = [bars[0]]

        for i in range(1, len(bars)):
            gap = bars[i] - bars[i - 1]
            if gap <= system_th:
                current.append(bars[i])
            else:
                staves.append(current)
                current = [bars[i]]
        if current:
            staves.append(current)

        # Build staff structures
        staffs: List[Dict] = []
        staff_num = 1

        for stave in staves:
            if len(stave) < 4:
                continue

            # Check spacing pattern: staves have 5 lines at 42px intervals
            spacings = np.diff(stave)
            typical_spacing = float(np.median(spacings)) if len(spacings) > 0 else 42.0

            # Verify it's a valid staff: 42px spacing pattern
            if not (38 <= typical_spacing <= 48):
                continue

            # A staff has 5 lines. With N detected bars (N >= 5):
            # The last bar is the bar line; the preceding 4 are staff lines.
            # Staff lines: stave[0], stave[1], stave[2], stave[3], stave[4]
            # Bar line: stave[4]
            # But wait — the detected bars ARE the staff line positions.
            # The "bar" is the 5th bar in the group (stave[4]).
            # Staff lines = all bars in the group (they ARE the staff lines at 42px)
            # Bar line = 5th bar = stave[4], at the END of the staff.
            staff_lines = stave[:5]  # First 5 bars = 5 staff lines
            if len(staff_lines) < 5:
                continue

            # Compute bbox
            pad_factor = 0.8
            top = max(0, int(staff_lines[0] - typical_spacing * pad_factor))
            bottom = min(img_height, int(staff_lines[-1] + typical_spacing * pad_factor))
            staff_height = bottom - top

            if staff_height < self.min_staff_height or staff_height > self.max_staff_height:
                continue

            staffs.append({
                "id": f"staff_{page}_{staff_num:03d}",
                "bbox": {"x": 0, "y": top, "width": img_width, "height": staff_height},
                "lines": [{"y": y, "confidence": 1.0} for y in staff_lines],
                "lineCount": len(staff_lines),
                "page": page,
                "systemIndex": (staff_num - 1) // 2,
                "staffInSystem": (staff_num - 1) % 2,
            })
            staff_num += 1

        return staffs

    def _find_peaks(self, projection: np.ndarray, threshold: Optional[float] = None) -> List[int]:
        """
        Find local maxima in the horizontal projection.

        Staff lines = local maxima in the row-projection signal.
        With fixed127 threshold:
        - Bar lines: 85%+ of max projection (full-width)
        - Staff lines: 0.5-1.3% of max projection (partial)
        """
        if len(projection) < 3:
            return []

        max_p = float(np.max(projection)) if len(projection) > 0 else 1.0
        th = threshold if threshold is not None else max(500.0, max_p * 0.003)

        peaks = []
        for i in range(3, len(projection) - 3):
            if (projection[i] >= projection[i-1] and projection[i] >= projection[i+1] and
                projection[i] >= projection[i-2] and projection[i] >= projection[i+2]):
                if projection[i] >= th:
                    if not peaks or (i - peaks[-1]) >= 3:
                        peaks.append(i)

        # Collapse consecutive plateaus (2px-thick lines)
        if len(peaks) > 1:
            collapsed = []
            i = 0
            while i < len(peaks):
                row = peaks[i]
                j = i + 1
                while (j < len(peaks) and peaks[j] == peaks[j-1] + 1 and
                       projection[peaks[j]] == projection[row]):
                    j += 1
                mid_row = row + (j - i - 1) // 2
                collapsed.append(mid_row)
                i = j
            peaks = collapsed

        return peaks

    def _filter_peaks_by_span(
        self,
        peaks: List[int],
        thresh: np.ndarray,
        img_width: int,
        min_span_px: int,
    ) -> List[int]:
        """
        Filter peaks by checking the longest contiguous dark pixel run per row.
        """
        if len(peaks) == 0:
            return []

        filtered = []
        for row in peaks:
            dark = np.where(thresh[row, :] > 0)[0]
            if len(dark) == 0:
                continue
            s = e = dark[0]
            longest = 0
            for c in dark[1:]:
                if c == e + 1:
                    e = c
                else:
                    longest = max(longest, e - s + 1)
                    s = e = c
            longest = max(longest, e - s + 1)
            if longest >= min_span_px:
                filtered.append(row)

        return filtered

    def _group_staves(
        self,
        peaks: List[int],
        img_height: int,
        img_width: int,
        page: int = 1,
    ) -> List[Dict]:
        """
        Group detected lines into complete 5-line staves.

        Two-level algorithm:
        1. System-level: split at large inter-system gaps (>= 50px)
        2. Staff-level: group consecutive lines at small intra-staff gaps (4-8px)
        """
        if len(peaks) < 3:
            return []

        peaks = sorted(peaks)
        spacings = np.diff(peaks)
        if len(spacings) == 0:
            return []

        # System gap threshold
        p60 = float(np.percentile(spacings, 60))
        p80 = float(np.percentile(spacings, 80))
        system_th = max(p60 * 1.5, p80 * 0.6, 50.0)

        # Intra-staff threshold: 4× minimum spacing
        min_spacing = float(min(spacings))
        intra_th = max(8.0, min_spacing * 4.0)

        # System split
        systems: List[List[int]] = []
        sys_peaks = [peaks[0]]
        for i in range(1, len(peaks)):
            gap = peaks[i] - peaks[i - 1]
            if gap <= system_th:
                sys_peaks.append(peaks[i])
            else:
                systems.append(sys_peaks)
                sys_peaks = [peaks[i]]
        systems.append(sys_peaks)

        def group_peaks(seq: List[int], threshold: float) -> List[List[int]]:
            groups: List[List[int]] = []
            group = [seq[0]]
            for j in range(1, len(seq)):
                if seq[j] - seq[j - 1] <= threshold:
                    group.append(seq[j])
                else:
                    groups.append(group)
                    group = [seq[j]]
            groups.append(group)
            return groups

        all_groups: List[List[int]] = []
        for sys_p in systems:
            if len(sys_p) < 4:
                continue
            groups = group_peaks(sys_p, intra_th)
            all_groups.extend(groups)

        # Build staff bounding boxes
        staffs: List[Dict] = []
        staff_num = 1

        for group in all_groups:
            if len(group) < 3:
                continue

            gspacings = np.diff(group)
            typical_spacing = float(np.median(gspacings)) if len(gspacings) > 0 else 8.0
            pad_factor = 0.4 if typical_spacing <= 4.0 else 0.8
            top = max(0, int(group[0] - typical_spacing * pad_factor))
            bottom = min(img_height, int(group[-1] + typical_spacing * pad_factor))
            staff_height = bottom - top

            if typical_spacing <= 4.0:
                eff_min = 15
            elif typical_spacing <= 6.0:
                eff_min = 20
            else:
                eff_min = self.min_staff_height

            if staff_height < eff_min:
                continue
            if img_width > 0 and staff_height > img_width * 0.8:
                continue

            staffs.append({
                "id": f"staff_{page}_{staff_num:03d}",
                "bbox": {"x": 0, "y": top, "width": img_width, "height": staff_height},
                "lines": [{"y": y, "confidence": 1.0} for y in group],
                "lineCount": len(group),
                "page": page,
                "systemIndex": (staff_num - 1) // 2,
                "staffInSystem": (staff_num - 1) % 2,
            })
            staff_num += 1

        return staffs