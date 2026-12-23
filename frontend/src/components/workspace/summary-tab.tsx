"use client";

import { AlertTriangle, Loader2, RefreshCw, ShieldAlert, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { DocumentSummaryData, ExtractedFieldsData, RiskLevel } from "@/types/workspace";

interface SummaryTabProps {
  summary: DocumentSummaryData | null;
  fields: ExtractedFieldsData | null;
  isAnalyzing?: boolean;
  onReanalyze?: () => void;
}

const RISK_VARIANT: Record<RiskLevel, "success" | "warning" | "danger"> = {
  low: "success",
  medium: "warning",
  high: "danger",
};

function FieldList({ label, items }: { label: string; items?: string[] }) {
  if (!items || items.length === 0) return null;
  return (
    <div className="space-y-1">
      <dt className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="flex flex-wrap gap-1.5">
        {items.map((item, idx) => (
          <span key={`${item}-${idx}`} className="rounded border bg-muted/50 px-2 py-0.5 text-xs">
            {item}
          </span>
        ))}
      </dd>
    </div>
  );
}

export function SummaryTab({ summary, fields, isAnalyzing, onReanalyze }: SummaryTabProps) {
  if (!summary && !fields) {
    return (
      <div className="space-y-3 rounded-md border border-dashed p-6 text-center text-xs text-muted-foreground">
        <Sparkles className="mx-auto h-5 w-5 text-primary" aria-hidden="true" />
        <p className="font-medium text-foreground">
          {isAnalyzing ? "Generating executive summary..." : "Summary not generated yet"}
        </p>
        <p>
          {isAnalyzing
            ? "Reading the contract, extracting key terms, and flagging risks. This updates automatically."
            : "Click below to run Gemini analysis and generate a plain-English summary, key risks, and extracted fields."}
        </p>
        {onReanalyze && (
          <Button
            size="sm"
            variant="outline"
            disabled={isAnalyzing}
            onClick={onReanalyze}
            className="h-8 text-xs"
          >
            {isAnalyzing ? (
              <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            )}
            {isAnalyzing ? "Analyzing..." : "Generate summary"}
          </Button>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4 text-xs">
      {summary?.executive_summary && (
        <div className="space-y-2 rounded-md border bg-card p-3.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">Plain-English Summary</h3>
            {summary.overall_risk_level && (
              <Badge variant={RISK_VARIANT[summary.overall_risk_level]} className="capitalize">
                {summary.overall_risk_level} overall risk
              </Badge>
            )}
          </div>
          <p className="leading-relaxed text-foreground/90">{summary.executive_summary}</p>
        </div>
      )}

      {summary?.key_risks && summary.key_risks.length > 0 && (
        <div className="space-y-2 rounded-md border border-amber-500/25 bg-amber-500/5 p-3.5">
          <h4 className="flex items-center gap-1.5 font-semibold text-amber-900 dark:text-amber-200">
            <ShieldAlert className="h-4 w-4" aria-hidden="true" />
            Key Risks to Watch
          </h4>
          <ul className="space-y-1.5">
            {summary.key_risks.map((risk, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" aria-hidden="true" />
                <span>{risk}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {fields && (
        <div className="space-y-3 rounded-md border bg-card p-3.5">
          <h4 className="text-sm font-semibold">Extracted Key Terms</h4>
          <dl className="space-y-3">
            {fields.document_type && (
              <div>
                <dt className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                  Document Type
                </dt>
                <dd className="mt-0.5 font-medium">{fields.document_type}</dd>
              </div>
            )}
            <FieldList label="Parties" items={fields.parties} />
            <div className="grid grid-cols-2 gap-3">
              {fields.effective_date && (
                <div>
                  <dt className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                    Effective Date
                  </dt>
                  <dd className="mt-0.5 font-medium">{fields.effective_date}</dd>
                </div>
              )}
              {fields.end_date && (
                <div>
                  <dt className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                    End Date
                  </dt>
                  <dd className="mt-0.5 font-medium">{fields.end_date}</dd>
                </div>
              )}
            </div>
            {fields.governing_law && (
              <div>
                <dt className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                  Governing Law
                </dt>
                <dd className="mt-0.5 font-medium">{fields.governing_law}</dd>
              </div>
            )}
            <FieldList label="Amounts & Fees" items={fields.amounts} />
            <FieldList label="Notice Periods" items={fields.notice_periods} />
            <FieldList label="Penalties" items={fields.penalties} />
          </dl>
        </div>
      )}
    </div>
  );
}
