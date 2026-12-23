"use client";

import { useState } from "react";
import { AlertTriangle, Columns2, FileText, Link2, Scale, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ClauseItem, RiskLevel } from "@/types/workspace";

interface ClauseDetailViewProps {
  clause: ClauseItem | null;
  onJumpToClauseId: (clauseId: string) => void;
}

const RISK_BADGE: Record<RiskLevel, "success" | "warning" | "danger"> = {
  low: "success",
  medium: "warning",
  high: "danger",
};

export function ClauseDetailView({ clause, onJumpToClauseId }: ClauseDetailViewProps) {
  const [sideBySide, setSideBySide] = useState(false);

  if (!clause) {
    return (
      <div className="flex h-48 flex-col items-center justify-center p-6 text-center text-xs text-muted-foreground">
        <FileText className="mb-2 h-6 w-6 opacity-60" aria-hidden="true" />
        Select a clause from the left outline to view its plain-language breakdown and highlight it in the PDF.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">
            {clause.clause_number ? `${clause.clause_number} — ` : ""}
            {clause.heading || clause.tag}
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <Badge variant="secondary">{clause.tag}</Badge>
            <Badge variant="outline">
              Page {clause.page_start}
              {clause.page_end > clause.page_start ? `–${clause.page_end}` : ""}
            </Badge>
            {clause.risk_level && (
              <Badge variant={RISK_BADGE[clause.risk_level]} className="capitalize">
                {clause.risk_level} risk
              </Badge>
            )}
          </div>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={() => setSideBySide((v) => !v)}
          aria-pressed={sideBySide}
          className="h-7 text-[11px]"
        >
          <Columns2 className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
          {sideBySide ? "Stacked view" : "Side by side"}
        </Button>
      </div>

      {/* Ambiguity & jurisdiction warnings */}
      {(clause.is_ambiguous || clause.is_jurisdiction_dependent) && (
        <div
          role="note"
          className="flex items-start gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-900 dark:text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="space-y-0.5">
            <p className="font-medium">
              {clause.is_ambiguous && clause.is_jurisdiction_dependent
                ? "Ambiguous & jurisdiction-dependent wording"
                : clause.is_ambiguous
                ? "Ambiguous / open-ended wording"
                : "Jurisdiction-dependent term"}
            </p>
            {clause.ambiguity_note && <p>{clause.ambiguity_note}</p>}
          </div>
        </div>
      )}

      {/* Side-by-side or stacked simplified vs original */}
      <div className={cn("grid gap-3", sideBySide ? "grid-cols-1 xl:grid-cols-2" : "grid-cols-1")}>
        <div className="space-y-3 rounded-md border bg-muted/30 p-3 text-xs">
          <p className="font-semibold text-primary">Plain-language explanation</p>
          {clause.simple_explanation ? (
            <>
              <p className="leading-relaxed text-foreground">{clause.simple_explanation}</p>
              {clause.what_this_means && (
                <div className="rounded border bg-card p-2.5">
                  <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    What this means for you
                  </p>
                  <p className="leading-relaxed">{clause.what_this_means}</p>
                </div>
              )}
              {clause.obligated_party && (
                <div className="flex items-center gap-1.5 text-muted-foreground">
                  <Users className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span>
                    <strong className="text-foreground">Who is obligated:</strong>{" "}
                    {clause.obligated_party}
                  </span>
                </div>
              )}
              {clause.risk_reason && (
                <div className="flex items-start gap-1.5 text-muted-foreground">
                  <Scale className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span>
                    <strong className="text-foreground">Risk reason:</strong> {clause.risk_reason}
                  </span>
                </div>
              )}
            </>
          ) : (
            <p className="text-muted-foreground">
              Plain-language explanation has not been generated for this clause yet. Click <strong>Re-analyze</strong> in the top toolbar to run Gemini analysis.
            </p>
          )}
        </div>

        <div className="space-y-2 rounded-md border bg-card p-3 text-xs">
          <p className="font-semibold text-muted-foreground">Original contract text</p>
          <pre className="max-h-72 overflow-y-auto whitespace-pre-wrap font-sans leading-relaxed text-foreground/90">
            {clause.original_text}
          </pre>
        </div>
      </div>

      {/* Resolved cross-references */}
      {clause.cross_refs_json.length > 0 && (
        <div className="space-y-2 rounded-md border p-3 text-xs">
          <p className="flex items-center gap-1.5 font-semibold">
            <Link2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            Cross-references in this clause
          </p>
          <div className="flex flex-wrap gap-1.5">
            {clause.cross_refs_json.map((ref, idx) =>
              ref.target_clause_id ? (
                <button
                  key={`${ref.raw_text}-${idx}`}
                  type="button"
                  onClick={() => onJumpToClauseId(ref.target_clause_id!)}
                  className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/20"
                >
                  {ref.raw_text}
                  {ref.target_page ? ` (p.${ref.target_page})` : ""}
                </button>
              ) : (
                <span
                  key={`${ref.raw_text}-${idx}`}
                  className="inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] text-muted-foreground"
                >
                  {ref.raw_text} (unresolved)
                </span>
              )
            )}
          </div>
        </div>
      )}
    </div>
  );
}
