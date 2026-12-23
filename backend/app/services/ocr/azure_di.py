from __future__ import annotations

from app.core.config import get_settings
from app.services.ocr.base import OCRPageResult, OCRProvider, OCRSpan


class AzureDocumentIntelligenceProvider(OCRProvider):
    """Azure AI Document Intelligence (prebuilt-read) adapter."""

    name = "azure_di"

    def __init__(self, endpoint: str | None = None, key: str | None = None) -> None:
        settings = get_settings()
        self.endpoint = endpoint or settings.azure_di_endpoint
        self.key = key or settings.azure_di_key
        if not self.endpoint or not self.key:
            raise ValueError(
                "AZURE_DI_ENDPOINT and AZURE_DI_KEY must be set when OCR_PROVIDER=azure_di."
            )

    def extract_image(
        self,
        image_bytes: bytes,
        page_number: int = 1,
        language: str = "eng",
    ) -> OCRPageResult:
        try:
            from azure.ai.documentintelligence import DocumentIntelligenceClient
            from azure.core.credentials import AzureKeyCredential
        except ImportError as exc:
            raise RuntimeError(
                "Install optional extra 'legalease-backend[cloud-ocr]' to use Azure Document Intelligence."
            ) from exc

        client = DocumentIntelligenceClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.key),
        )
        poller = client.begin_analyze_document("prebuilt-read", body=image_bytes)
        result = poller.result()

        page = result.pages[0] if result.pages else None
        width = float(page.width or 1.0) if page else 1.0
        height = float(page.height or 1.0) if page else 1.0

        spans: list[OCRSpan] = []
        lines_text: list[str] = []
        confidences: list[float] = []

        if page and page.lines:
            for idx, line in enumerate(page.lines):
                poly = line.polygon or []
                xs = poly[0::2]
                ys = poly[1::2]
                x0 = max(0.0, min(xs) / width) if xs else 0.0
                x1 = min(1.0, max(xs) / width) if xs else 1.0
                y0 = max(0.0, min(ys) / height) if ys else 0.0
                y1 = min(1.0, max(ys) / height) if ys else 1.0
                spans.append(
                    OCRSpan(
                        text=line.content,
                        x0=x0,
                        y0=y0,
                        x1=x1,
                        y1=y1,
                        confidence=95.0,
                        block=0,
                        line=idx,
                    )
                )
                lines_text.append(line.content)

        if page and page.words:
            for word in page.words:
                if word.confidence is not None:
                    confidences.append(float(word.confidence) * 100.0)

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
