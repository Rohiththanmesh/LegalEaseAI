from __future__ import annotations

import io

import boto3
from PIL import Image

from app.core.config import get_settings
from app.services.ocr.base import OCRPageResult, OCRProvider, OCRSpan


class AWSTextractProvider(OCRProvider):
    """AWS Textract detect_document_text adapter."""

    name = "aws_textract"

    def __init__(self) -> None:
        settings = get_settings()
        kwargs: dict[str, str] = {"region_name": settings.aws_textract_region}
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            kwargs["aws_access_key_id"] = settings.aws_access_key_id
            kwargs["aws_secret_access_key"] = settings.aws_secret_access_key
        self._client = boto3.client("textract", **kwargs)

    def extract_image(
        self,
        image_bytes: bytes,
        page_number: int = 1,
        language: str = "eng",
    ) -> OCRPageResult:
        with Image.open(io.BytesIO(image_bytes)) as img:
            width, height = float(img.width), float(img.height)

        response = self._client.detect_document_text(Document={"Bytes": image_bytes})
        spans: list[OCRSpan] = []
        lines_text: list[str] = []
        confidences: list[float] = []

        line_idx = 0
        for block in response.get("Blocks", []):
            if block.get("BlockType") != "LINE":
                continue
            text = (block.get("Text") or "").strip()
            if not text:
                continue
            conf = float(block.get("Confidence", 0.0))
            bbox = (block.get("Geometry") or {}).get("BoundingBox") or {}
            left = float(bbox.get("Left", 0.0))
            top = float(bbox.get("Top", 0.0))
            w = float(bbox.get("Width", 0.0))
            h = float(bbox.get("Height", 0.0))
            spans.append(
                OCRSpan(
                    text=text,
                    x0=max(0.0, left),
                    y0=max(0.0, top),
                    x1=min(1.0, left + w),
                    y1=min(1.0, top + h),
                    confidence=conf,
                    block=0,
                    line=line_idx,
                )
            )
            lines_text.append(text)
            confidences.append(conf)
            line_idx += 1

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
