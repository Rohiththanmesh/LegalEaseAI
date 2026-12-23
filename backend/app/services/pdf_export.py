from __future__ import annotations

import html
from datetime import UTC, datetime

from app.db.models import Clause, Deadline, Document
from app.services.qa.prompts import LEGAL_DISCLAIMER


def render_document_summary_pdf(
    doc: Document,
    clauses: list[Clause],
    deadlines: list[Deadline],
) -> bytes:
    """Generate a downloadable PDF summary report with terms, risks, deadlines, and citations."""
    summary = doc.summary_json or {}
    fields = doc.extracted_fields_json or {}
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    def esc(val: object) -> str:
        return html.escape(str(val or ""))

    key_risks_html = "".join(f"<li>{esc(r)}</li>" for r in summary.get("key_risks", []))
    ocr_note = ""
    if doc.is_scanned:
        conf_str = f"{doc.ocr_confidence:.1f}%" if doc.ocr_confidence is not None else "N/A"
        low_str = (
            f" — Low confidence on page(s): {', '.join(str(p) for p in doc.low_confidence_pages)}"
            if doc.low_confidence_pages
            else ""
        )
        ocr_note = f"<p class='meta'><strong>OCR:</strong> {esc(doc.ocr_provider_used)} ({esc(conf_str)}){esc(low_str)}</p>"

    fields_rows = []
    for label, key in [
        ("Document Type", "document_type"),
        ("Parties", "parties"),
        ("Effective Date", "effective_date"),
        ("End Date", "end_date"),
        ("Amounts / Fees", "amounts"),
        ("Notice Periods", "notice_periods"),
        ("Penalties", "penalties"),
        ("Governing Law", "governing_law"),
    ]:
        val = fields.get(key)
        if not val:
            continue
        rendered = ", ".join(str(x) for x in val) if isinstance(val, list) else str(val)
        fields_rows.append(f"<tr><th>{esc(label)}</th><td>{esc(rendered)}</td></tr>")

    clauses_html = []
    for cl in clauses:
        risk_cls = (cl.risk_level.value if cl.risk_level else "neutral")
        flags = []
        if cl.is_ambiguous:
            flags.append("Ambiguous wording")
        if cl.is_jurisdiction_dependent:
            flags.append("Jurisdiction-dependent")
        flags_html = f"<p class='flag'>{esc(' · '.join(flags))}</p>" if flags else ""
        explanation = cl.simple_explanation or "(No AI simplification run yet.)"
        clauses_html.append(
            f"""
            <div class="clause-card">
              <div class="clause-head">
                <strong>{esc(f"{cl.clause_number} " if cl.clause_number else "")}{esc(cl.heading or cl.tag.value)}</strong>
                <span class="badge {esc(risk_cls)}">{esc(cl.tag.value)} &middot; p.{cl.page_start}</span>
              </div>
              <p>{esc(explanation)}</p>
              {f"<p class='sub'><strong>What this means:</strong> {esc(cl.what_this_means)}</p>" if cl.what_this_means else ""}
              {f"<p class='sub'><strong>Obligated:</strong> {esc(cl.obligated_party)}</p>" if cl.obligated_party else ""}
              {f"<p class='sub'><strong>Risk ({esc(risk_cls)}):</strong> {esc(cl.risk_reason)}</p>" if cl.risk_reason else ""}
              {flags_html}
            </div>
            """
        )

    deadlines_rows = []
    for dl in deadlines:
        due_str = dl.due_date.isoformat() if dl.due_date else "TBD"
        deadlines_rows.append(
            f"""
            <tr>
              <td>{esc(dl.title)}</td>
              <td>{esc(due_str)}</td>
              <td>{esc(dl.calculation_explanation or dl.relative_expression or "—")}</td>
              <td>p.{esc(dl.source_page or "—")}</td>
            </tr>
            """
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{esc(doc.filename)} — LegalEaseAI Summary</title>
<style>
  @page {{
    size: letter;
    margin: 0.65in 0.6in 0.8in 0.6in;
    @bottom-center {{
      content: "{esc(LEGAL_DISCLAIMER)}";
      font-size: 7.5pt;
      color: #64748b;
    }}
  }}
  body {{ font-family: Helvetica, Arial, sans-serif; color: #0f172a; font-size: 9.5pt; line-height: 1.45; }}
  h1 {{ font-size: 16pt; margin: 0 0 4px 0; color: #1d4ed8; }}
  h2 {{ font-size: 12pt; margin: 18px 0 8px 0; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }}
  .meta {{ font-size: 8.5pt; color: #475569; margin: 2px 0; }}
  .disclaimer {{ background: #eff6ff; border: 1px solid #bfdbfe; padding: 8px 10px; border-radius: 4px; font-size: 8.5pt; margin: 12px 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 6px 8px; text-align: left; vertical-align: top; font-size: 8.5pt; }}
  th {{ background: #f8fafc; width: 28%; color: #334155; }}
  .clause-card {{ border: 1px solid #e2e8f0; border-radius: 5px; padding: 9px 11px; margin-bottom: 8px; page-break-inside: avoid; }}
  .clause-head {{ display: flex; justify-content: space-between; margin-bottom: 4px; font-size: 9.5pt; }}
  .badge {{ font-size: 7.5pt; padding: 2px 6px; border-radius: 10px; background: #e2e8f0; color: #1e293b; }}
  .badge.high {{ background: #fee2e2; color: #991b1b; }}
  .badge.medium {{ background: #fef3c7; color: #92400e; }}
  .badge.low {{ background: #dcfce7; color: #166534; }}
  .sub {{ font-size: 8.5pt; color: #334155; margin: 3px 0 0 0; }}
  .flag {{ font-size: 8pt; color: #92400e; margin: 3px 0 0 0; font-style: italic; }}
</style>
</head>
<body>
  <h1>LegalEaseAI — Contract Summary</h1>
  <p class="meta"><strong>Document:</strong> {esc(doc.filename)} &middot; <strong>Pages:</strong> {doc.page_count} &middot; <strong>Generated:</strong> {esc(generated_at)}</p>
  {ocr_note}
  <div class="disclaimer"><strong>Notice:</strong> {esc(LEGAL_DISCLAIMER)}</div>

  <h2>Executive Summary</h2>
  <p>{esc(summary.get("executive_summary") or "Executive summary not yet generated.")}</p>
  {f"<p><strong>Overall Risk:</strong> {esc(str(summary.get('overall_risk_level')).upper())}</p>" if summary.get("overall_risk_level") else ""}
  {f"<h3>Key Risks</h3><ul>{key_risks_html}</ul>" if key_risks_html else ""}

  {f"<h2>Extracted Key Terms</h2><table>{''.join(fields_rows)}</table>" if fields_rows else ""}

  <h2>Deadlines &amp; Obligations</h2>
  {f"<table><tr><th>Item</th><th>Due Date</th><th>Calculation / Expression</th><th>Page</th></tr>{''.join(deadlines_rows)}</table>" if deadlines_rows else "<p class='meta'>No deadlines extracted.</p>"}

  <h2>Clause Breakdown &amp; Citations</h2>
  {"".join(clauses_html) if clauses_html else "<p class='meta'>No clauses segmented.</p>"}
</body>
</html>"""
    try:
        from weasyprint import HTML  # type: ignore[import-untyped]

        return HTML(string=html_doc).write_pdf()
    except Exception:
        # Pure-Python ReportLab (Vercel) or PyMuPDF fallback when GTK/Pango libs are absent
        from app.services.parsing.pdf_preview import (
            _render_with_pymupdf,
            _render_with_reportlab,
        )

        blocks: list[tuple[str, bool]] = [
            (f"Document: {doc.filename} | Pages: {doc.page_count} | Generated: {generated_at}", False),
            (f"Notice: {LEGAL_DISCLAIMER}", False),
            ("Executive Summary", True),
            (str(summary.get("executive_summary") or "Executive summary not yet generated."), False),
        ]
        if summary.get("key_risks"):
            blocks.append(("Key Risks", True))
            for r in summary["key_risks"]:
                blocks.append((f"- {r}", False))
        if fields:
            blocks.append(("Extracted Key Terms", True))
            for label, key in [
                ("Document Type", "document_type"),
                ("Parties", "parties"),
                ("Effective Date", "effective_date"),
                ("End Date", "end_date"),
                ("Amounts / Fees", "amounts"),
                ("Notice Periods", "notice_periods"),
                ("Penalties", "penalties"),
                ("Governing Law", "governing_law"),
            ]:
                val = fields.get(key)
                if not val:
                    continue
                rendered = ", ".join(str(x) for x in val) if isinstance(val, list) else str(val)
                blocks.append((f"{label}: {rendered}", False))
        if deadlines:
            blocks.append(("Deadlines & Obligations", True))
            for dl in deadlines:
                due_str = dl.due_date.isoformat() if dl.due_date else "TBD"
                blocks.append((f"- {dl.title} | Due: {due_str} | {dl.calculation_explanation or ''}", False))
        if clauses:
            blocks.append(("Clause Breakdown", True))
            for cl in clauses:
                label = f"{cl.clause_number + ' ' if cl.clause_number else ''}{cl.heading or cl.tag.value} ({cl.tag.value}, p.{cl.page_start})"
                blocks.append((label, True))
                blocks.append((cl.simple_explanation or cl.original_text[:400], False))
        title = f"LegalEaseAI Summary - {doc.filename}"
        return _render_with_reportlab(title, blocks) or _render_with_pymupdf(title, blocks) or b""
