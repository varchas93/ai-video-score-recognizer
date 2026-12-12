from dataclasses import dataclass
import cv2
import numpy as np


@dataclass
class ROIBox:
    x: float
    y: float
    w: float
    h: float

    def to_pixel_bounds(self, frame_w: int, frame_h: int) -> tuple[int, int, int, int]:
        x1 = max(0, min(frame_w - 1, int(round(self.x * frame_w))))
        y1 = max(0, min(frame_h - 1, int(round(self.y * frame_h))))
        x2 = max(x1 + 1, min(frame_w, int(round((self.x + self.w) * frame_w))))
        y2 = max(y1 + 1, min(frame_h, int(round((self.y + self.h) * frame_h))))
        return x1, y1, x2, y2


@dataclass
class PanelDetectionResult:
    is_visible: bool
    confidence: float
    signals: dict[str, float]


def crop_roi(frame_bgr: np.ndarray, roi: ROIBox) -> np.ndarray:
    """Crop only the configured upper-left ROI from the frame."""
    h, w = frame_bgr.shape[:2]
    x1, y1, x2, y2 = roi.to_pixel_bounds(w, h)
    return frame_bgr[y1:y2, x1:x2].copy()


def preprocess_panel_roi(roi_bgr: np.ndarray) -> np.ndarray:
    """
    Upscale cropped elimination panel ROI 4x (or to min width 600px) using Lanczos
    interpolation to preserve crisp glyph edges on small broadcast fonts.
    """
    h, w = roi_bgr.shape[:2]
    if w == 0 or h == 0:
        return roi_bgr

    scale = max(4.0, 600.0 / float(w))
    return cv2.resize(
        roi_bgr,
        (int(round(w * scale)), int(round(h * scale))),
        interpolation=cv2.INTER_LANCZOS4,
    )


def find_panel_x_bounds(panel_bgr: np.ndarray) -> tuple[int, int]:
    """
    Locate the horizontal [px1, px2] bounds of the dark HUD container inside the cropped ROI,
    so the right-side elimination column is found accurately even if the ROI has extra right margin.
    """
    h, w = panel_bgr.shape[:2]
    gray = cv2.cvtColor(panel_bgr, cv2.COLOR_BGR2GRAY)
    col_dark_ratio = np.mean(gray < 115, axis=0)
    dark_cols = np.where(col_dark_ratio >= 0.35)[0]
    if len(dark_cols) >= max(20, int(w * 0.25)):
        return int(dark_cols[0]), int(dark_cols[-1]) + 1
    return 0, w


def detect_elim_panel_visual(roi_bgr: np.ndarray) -> PanelDetectionResult:
    """
    Computer-vision check (before OCR) to verify if the PUBG/BGMI upper-left
    elimination panel is actually visible in the cropped ROI.

    Combines:
    - Dark/translucent panel backdrop ratio
    - Bright foreground text/icon contrast ratio inside dark strips
    - Stacked horizontal strip band count from Sobel row-energy projection
    - Rectangular strip contour alignment
    """
    if roi_bgr is None or roi_bgr.size == 0:
        return PanelDetectionResult(is_visible=False, confidence=0.0, signals={})

    gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape

    # 1. Dark/translucent HUD panel backdrop vs bright foreground text
    dark_mask = gray < 105
    bright_mask = gray > 165
    dark_bg_ratio = float(np.mean(dark_mask))
    bright_fg_ratio = float(np.mean(bright_mask))

    # 2. Horizontal edge energy projection to detect stacked horizontal HUD rows
    sobel_y = np.abs(cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3))
    row_energy = np.mean(sobel_y, axis=1)
    energy_thresh = max(12.0, float(np.mean(row_energy) + 0.6 * np.std(row_energy)))
    active_rows = row_energy > energy_thresh

    # Count distinct horizontal band transitions (min height 2px)
    band_count = 0
    in_band = False
    run_len = 0
    for val in active_rows:
        if val:
            run_len += 1
            if not in_band and run_len >= 2:
                in_band = True
                band_count += 1
        else:
            in_band = False
            run_len = 0

    # 3. Rectangular dark container structure (morphological close on dark mask)
    dark_u8 = (dark_mask.astype(np.uint8)) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(5, w // 20), 3))
    closed = cv2.morphologyEx(dark_u8, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    wide_rects = 0
    for cnt in contours:
        _, _, cw, ch = cv2.boundingRect(cnt)
        if cw >= w * 0.30 and ch >= max(6, int(h * 0.05)):
            wide_rects += 1

    # 4. Compute composite CV visibility confidence
    bg_score = min(1.0, dark_bg_ratio / 0.40) if dark_bg_ratio >= 0.18 else 0.0
    fg_score = min(1.0, bright_fg_ratio / 0.04) if bright_fg_ratio >= 0.01 else 0.0
    band_score = min(1.0, band_count / 4.0)
    rect_score = min(1.0, wide_rects / 2.0)

    confidence = round(
        0.30 * bg_score + 0.25 * fg_score + 0.25 * band_score + 0.20 * rect_score,
        4,
    )

    is_visible = bool(
        dark_bg_ratio >= 0.18
        and bright_fg_ratio >= 0.01
        and band_count >= 2
        and wide_rects >= 1
        and confidence >= 0.42
    )

    return PanelDetectionResult(
        is_visible=is_visible,
        confidence=confidence,
        signals={
            "dark_bg_ratio": round(dark_bg_ratio, 4),
            "bright_fg_ratio": round(bright_fg_ratio, 4),
            "band_count": float(band_count),
            "wide_rects": float(wide_rects),
        },
    )
