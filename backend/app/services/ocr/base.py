from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class OCRSpan:
    text: str
    # Normalized coordinates [0.0, 1.0] relative to page width & height
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float
    block: int = 0
    line: int = 0
    is_heading: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "x0": round(self.x0, 5),
            "y0": round(self.y0, 5),
            "x1": round(self.x1, 5),
            "y1": round(self.y1, 5),
            "confidence": round(self.confidence, 2),
            "block": self.block,
            "line": self.line,
            "is_heading": self.is_heading,
        }


@dataclass
class OCRPageResult:
    page_number: int
    width: float
    height: float
    text: str
    confidence: float
    spans: list[OCRSpan] = field(default_factory=list)
    provider: str = "tesseract"


class OCRProvider(ABC):
    """Pluggable OCR interface supporting Tesseract, Azure DI, and AWS Textract."""

    name: str = "base"

    @abstractmethod
    def extract_image(
        self,
        image_bytes: bytes,
        page_number: int = 1,
        language: str = "eng",
    ) -> OCRPageResult:
        """Run OCR on a single rendered page image (PNG/TIFF/JPEG)."""

    def extract_pdf_page_images(
        self,
        page_images: list[tuple[int, bytes]],
        language: str = "eng",
    ) -> list[OCRPageResult]:
        return [
            self.extract_image(img_bytes, page_number=page_num, language=language)
            for page_num, img_bytes in page_images
        ]
