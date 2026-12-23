from __future__ import annotations

import io
import logging
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps
from pytesseract import Output

from app.services.ocr.base import OCRPageResult, OCRProvider, OCRSpan

logger = logging.getLogger(__name__)


def _preprocess_image(img: Image.Image) -> Image.Image:
    """Convert to grayscale and auto-contrast to improve OCR accuracy on scans."""
    gray = ImageOps.grayscale(img)
    return ImageOps.autocontrast(gray)


class TesseractOCRProvider(OCRProvider):
    """Default local OCR using pytesseract (+ optional OCRmyPDF searchable PDF pass)."""

    name = "tesseract"

    def extract_image(
        self,
        image_bytes: bytes,
        page_number: int = 1,
        language: str = "eng",
    ) -> OCRPageResult:
        with Image.open(io.BytesIO(image_bytes)) as raw_img:
            width, height = float(raw_img.width), float(raw_img.height)
            prepared = _preprocess_image(raw_img)
            try:
                data = pytesseract.image_to_data(
                    prepared,
                    lang=language,
                    output_type=Output.DICT,
                    config="--oem 3 --psm 3",
                )
            except pytesseract.TesseractNotFoundError as exc:
                raise RuntimeError(
                    "Tesseract OCR is not installed locally. Install Tesseract (e.g. via "
                    "`winget install UB-Mannheim.TesseractOCR`) or run with Docker for scanned PDFs/images."
                ) from exc

        words_by_line: dict[tuple[int, int, int], list[dict[str, float | str]]] = defaultdict(list)
        confidences: list[float] = []

        total_items = len(data.get("text", []))
        for i in range(total_items):
            word = (data["text"][i] or "").strip()
            if not word:
                continue
            try:
                conf = float(data["conf"][i])
            except (TypeError, ValueError):
                conf = -1.0
            if conf >= 0:
                confidences.append(conf)

            key = (
                int(data["block_num"][i]),
                int(data["par_num"][i]),
                int(data["line_num"][i]),
            )
            left = float(data["left"][i])
            top = float(data["top"][i])
            w = float(data["width"][i])
            h = float(data["height"][i])
            words_by_line[key].append(
                {
                    "text": word,
                    "x0": max(0.0, left / width) if width else 0.0,
                    "y0": max(0.0, top / height) if height else 0.0,
                    "x1": min(1.0, (left + w) / width) if width else 0.0,
                    "y1": min(1.0, (top + h) / height) if height else 0.0,
                    "conf": max(0.0, conf),
                }
            )

        spans: list[OCRSpan] = []
        lines_text: list[str] = []
        for (block_num, _par_num, line_num), items in sorted(words_by_line.items()):
            line_text = " ".join(str(it["text"]) for it in items)
            if not line_text:
                continue
            line_conf = sum(float(it["conf"]) for it in items) / len(items)
            x0 = min(float(it["x0"]) for it in items)
            y0 = min(float(it["y0"]) for it in items)
            x1 = max(float(it["x1"]) for it in items)
            y1 = max(float(it["y1"]) for it in items)
            spans.append(
                OCRSpan(
                    text=line_text,
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    confidence=line_conf,
                    block=block_num,
                    line=line_num,
                )
            )
            lines_text.append(line_text)

        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRPageResult(
            page_number=page_number,
            width=width,
            height=height,
            text="\n".join(lines_text),
            confidence=round(avg_conf, 2),
            spans=spans,
            provider=self.name,
        )

    def make_searchable_pdf(self, pdf_bytes: bytes, language: str = "eng") -> bytes:
        """Run OCRmyPDF to embed a selectable text layer inside a scanned PDF."""
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "input.pdf"
            dst = Path(tmpdir) / "output.pdf"
            src.write_bytes(pdf_bytes)
            cmd = [
                "ocrmypdf",
                "--skip-text",
                "--deskew",
                "--rotate-pages",
                "--language",
                language,
                "--quiet",
                str(src),
                str(dst),
            ]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=180)
                if dst.exists() and dst.stat().st_size > 0:
                    return dst.read_bytes()
            except Exception as exc:
                logger.warning("OCRmyPDF pass failed; keeping original PDF bytes: %s", exc)
        return pdf_bytes
