from __future__ import annotations

from app.core.config import get_settings
from app.services.ocr.base import OCRProvider


def get_ocr_provider(provider_name: str | None = None) -> OCRProvider:
    name = (provider_name or get_settings().ocr_provider).lower()
    if name == "tesseract":
        from app.services.ocr.tesseract import TesseractOCRProvider

        return TesseractOCRProvider()
    if name == "azure_di":
        from app.services.ocr.azure_di import AzureDocumentIntelligenceProvider

        return AzureDocumentIntelligenceProvider()
    if name == "aws_textract":
        from app.services.ocr.aws_textract import AWSTextractProvider

        return AWSTextractProvider()
    raise ValueError(f"Unsupported OCR provider: '{name}'")
