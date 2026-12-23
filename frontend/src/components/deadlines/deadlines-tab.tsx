"use client";

import { useEffect, useState } from "react";
import {
  Bell,
  BellOff,
  Calculator,
  CheckCircle2,
  Circle,
  Download,
  FileText,
  Loader2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch, apiUrl } from "@/lib/api";
import type { DeadlineItem } from "@/types/deadlines";

interface DeadlinesTabProps {
  accessToken: string;
  documentId: string;
  onJumpToPage: (page: number) => void;
}

export function DeadlinesTab({ accessToken, documentId, onJumpToPage }: DeadlinesTabProps) {
  const [deadlines, setDeadlines] = useState<DeadlineItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [anchorInputs, setAnchorInputs] = useState<Record<string, string>>({});

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const data = await apiFetch<DeadlineItem[]>(
          `/api/v1/deadlines?document_id=${documentId}`,
          { token: accessToken }
        );
        if (!cancelled) setDeadlines(data);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load deadlines.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [accessToken, documentId]);

  const updateDeadline = async (id: string, body: Record<string, unknown>) => {
    try {
      const updated = await apiFetch<DeadlineItem>(`/api/v1/deadlines/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify(body),
      });
      setDeadlines((prev) => prev.map((d) => (d.id === id ? updated : d)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    }
  };

  const handleDownloadIcs = async () => {
    const res = await fetch(apiUrl(`/api/v1/deadlines/export/ics?document_id=${documentId}`), {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "contract-deadlines.ics";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="flex h-32 items-center justify-center gap-2 text-xs text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin text-primary" aria-hidden="true" />
        Loading deadlines...
      </div>
    );
  }

  return (
    <div className="space-y-3 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-semibold">{deadlines.length} obligation(s)</span>
        <Button
          variant="outline"
          size="sm"
          className="h-7 text-[11px]"
          onClick={() => void handleDownloadIcs()}
          disabled={!deadlines.some((d) => Boolean(d.due_date))}
        >
          <Download className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
          Export .ics
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded border border-red-500/30 bg-red-500/10 p-2 text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      {deadlines.length === 0 ? (
        <div className="rounded-md border border-dashed p-5 text-center text-muted-foreground">
          No deadlines or recurring obligations were extracted from this document yet.
        </div>
      ) : (
        <ul className="space-y-2.5">
          {deadlines.map((dl) => (
            <li
              key={dl.id}
              className={`space-y-2 rounded-md border p-3 ${dl.is_completed ? "opacity-60" : "bg-card"}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <button
                    type="button"
                    aria-label={dl.is_completed ? "Mark incomplete" : "Mark complete"}
                    onClick={() => void updateDeadline(dl.id, { is_completed: !dl.is_completed })}
                    className="mt-0.5 text-primary"
                  >
                    {dl.is_completed ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                    ) : (
                      <Circle className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                  <div>
                    <p className={`font-medium ${dl.is_completed ? "line-through" : ""}`}>{dl.title}</p>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      <Badge variant="secondary" className="capitalize">
                        {dl.obligation_type.replace("_", " ")}
                      </Badge>
                      {dl.due_date ? (
                        <Badge variant="default">{dl.due_date}</Badge>
                      ) : (
                        <Badge variant="warning">Anchor date needed</Badge>
                      )}
                      {dl.recurrence_rule && <Badge variant="outline">{dl.recurrence_rule}</Badge>}
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  aria-label={dl.reminder_enabled ? "Disable email reminder" : "Enable email reminder"}
                  onClick={() =>
                    void updateDeadline(dl.id, { reminder_enabled: !dl.reminder_enabled })
                  }
                  className="text-muted-foreground hover:text-primary"
                >
                  {dl.reminder_enabled ? (
                    <Bell className="h-4 w-4 text-primary" aria-hidden="true" />
                  ) : (
                    <BellOff className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>

              {dl.calculation_explanation && (
                <p className="flex items-start gap-1.5 rounded bg-muted/50 px-2 py-1.5 text-[11px] text-muted-foreground">
                  <Calculator className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span>{dl.calculation_explanation}</span>
                </p>
              )}

              {!dl.due_date && dl.relative_expression && (
                <div className="flex items-center gap-1.5">
                  <Input
                    type="date"
                    aria-label={`Set ${dl.anchor_event || "anchor date"} for ${dl.title}`}
                    value={anchorInputs[dl.id] || ""}
                    onChange={(e) =>
                      setAnchorInputs((prev) => ({ ...prev, [dl.id]: e.target.value }))
                    }
                    className="h-7 text-[11px]"
                  />
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 text-[11px]"
                    disabled={!anchorInputs[dl.id]}
                    onClick={() =>
                      void updateDeadline(dl.id, { anchor_date: anchorInputs[dl.id] })
                    }
                  >
                    Calculate
                  </Button>
                </div>
              )}

              {dl.source_quote && (
                <p className="italic text-[11px] text-muted-foreground">
                  &ldquo;{dl.source_quote.slice(0, 180)}&rdquo;
                </p>
              )}

              {dl.source_page && (
                <button
                  type="button"
                  onClick={() => onJumpToPage(dl.source_page!)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                >
                  <FileText className="h-3 w-3" aria-hidden="true" />
                  View on page {dl.source_page}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
