from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np

from app.config import settings


@dataclass
class OCRBlock:
    text: str
    confidence: float
    bbox: list[list[float]]
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    x_center: float
    y_center: float
    height: float

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "confidence": round(float(self.confidence), 4),
            "bbox": self.bbox,
            "x_center": round(float(self.x_center), 1),
            "y_center": round(float(self.y_center), 1),
        }


class OCRAdapter(ABC):
    name: str = "base"

    @abstractmethod
    def read_frame(self, frame_bgr: np.ndarray) -> list[OCRBlock]:
        """Extract text blocks with bounding boxes and confidence scores."""

    def recognize_crop(self, crop_bgr: np.ndarray) -> tuple[str, float] | None:
        """Recognize text in a tightly cropped single-field image."""
        blocks = self.read_frame(crop_bgr)
        if not blocks:
            return None
        text = " ".join(b.text for b in blocks).strip()
        conf = sum(b.confidence for b in blocks) / len(blocks)
        return text, float(conf)


class RapidOCRAdapter(OCRAdapter):
    """
    PaddleOCR PP-OCRv4 models running on ONNX Runtime.
    Provides PaddleOCR accuracy with fast CPU inference and Python 3.12 compatibility.
    """

    name = "rapidocr_ppocrv4"

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR()

    def read_frame(self, frame_bgr: np.ndarray) -> list[OCRBlock]:
        result, _ = self._engine(frame_bgr)
        if not result:
            return []

        blocks: list[OCRBlock] = []
        for item in result:
            bbox, text, conf = item[0], str(item[1]).strip(), float(item[2])
            if not text:
                continue
            xs = [float(p[0]) for p in bbox]
            ys = [float(p[1]) for p in bbox]
            x_min, x_max = min(xs), max(xs)
            y_min, y_max = min(ys), max(ys)
            blocks.append(
                OCRBlock(
                    text=text,
                    confidence=conf,
                    bbox=[[float(p[0]), float(p[1])] for p in bbox],
                    x_min=x_min,
                    y_min=y_min,
                    x_max=x_max,
                    y_max=y_max,
                    x_center=(x_min + x_max) / 2.0,
                    y_center=(y_min + y_max) / 2.0,
                    height=max(1.0, y_max - y_min),
                )
            )
        return blocks

    def recognize_crop(self, crop_bgr: np.ndarray) -> tuple[str, float] | None:
        rec_out, _ = self._engine.text_rec([crop_bgr])
        if not rec_out:
            return None
        text, conf = str(rec_out[0][0]).strip(), float(rec_out[0][1])
        if not text:
            return None
        return text, conf


class PaddleOCRAdapter(OCRAdapter):
    """Optional native PaddleOCR adapter when paddleocr + paddlepaddle are installed."""

    name = "paddleocr"

    def __init__(self) -> None:
        from paddleocr import PaddleOCR

        self._engine = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)

    def read_frame(self, frame_bgr: np.ndarray) -> list[OCRBlock]:
        result = self._engine.ocr(frame_bgr, cls=True)
        if not result or not result[0]:
            return []
        blocks: list[OCRBlock] = []
        for line in result[0]:
            bbox, (text, conf) = line[0], line[1]
            text = str(text).strip()
            if not text:
                continue
            xs = [float(p[0]) for p in bbox]
            ys = [float(p[1]) for p in bbox]
            x_min, x_max = min(xs), max(xs)
            y_min, y_max = min(ys), max(ys)
            blocks.append(
                OCRBlock(
                    text=text,
                    confidence=float(conf),
                    bbox=[[float(p[0]), float(p[1])] for p in bbox],
                    x_min=x_min,
                    y_min=y_min,
                    x_max=x_max,
                    y_max=y_max,
                    x_center=(x_min + x_max) / 2.0,
                    y_center=(y_min + y_max) / 2.0,
                    height=max(1.0, y_max - y_min),
                )
            )
        return blocks

    def recognize_crop(self, crop_bgr: np.ndarray) -> tuple[str, float] | None:
        rec_out, _ = self._engine.text_rec([crop_bgr])
        if not rec_out:
            return None
        text, conf = str(rec_out[0][0]).strip(), float(rec_out[0][1])
        if not text:
            return None
        return text, conf


_cached_adapter: OCRAdapter | None = None


def get_ocr_engine() -> OCRAdapter:
    global _cached_adapter
    if _cached_adapter is not None:
        return _cached_adapter

    pref = settings.ocr_engine.lower()
    if pref == "paddleocr":
        _cached_adapter = PaddleOCRAdapter()
        return _cached_adapter

    if pref in ("auto", "rapidocr"):
        try:
            _cached_adapter = RapidOCRAdapter()
            return _cached_adapter
        except Exception:
            if pref == "rapidocr":
                raise
            _cached_adapter = PaddleOCRAdapter()
            return _cached_adapter

    _cached_adapter = RapidOCRAdapter()
    return _cached_adapter
