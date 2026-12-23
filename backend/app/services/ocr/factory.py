from __future__ import annotations

from app.core.config import get_settings
from app.services.ocr.aws_textract import AWSTextractProvider
from app.services.ocr.azure_di import AzureDocumentIntelligenceProvider
from app.services.ocr.base import OCRProvider
from app.services.ocr.tesseract import TesseractOCRProvider


def get_ocr_provider(provider_name: str | None = None) -> OCRProvider:
    name = (provider_name or get_settings().ocr_provider).lower()
    if name == "tesseract":
        return TesseractOCRProvider()
    if name == "azure_di":
        return AzureDocumentIntelligenceProvider()
    if name == "aws_textract":
        return AWSTextractProvider()
    raise ValueError(f"Unsupported OCR provider: '{name}'")
