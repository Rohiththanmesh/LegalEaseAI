"use client";

import { useMemo, useState } from "react";
import { Search, Link2, AlertTriangle, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { CLAUSE_TAGS, type ClauseItem, type RiskLevel } from "@/types/workspace";

interface ClauseOutlineProps {
  clauses: ClauseItem[];
  selectedClauseId: string | null;
  onSelectClause: (clause: ClauseItem) => void;
}

const RISK_DOT: Record<RiskLevel, string> = {
  low: "bg-emerald-500",
  medium: "bg-amber-500",
  high: "bg-red-500",
};

function normalizeRisk(risk: RiskLevel | string | null | undefined): RiskLevel | "unrated" {
  const val = (risk || "").toString().trim().toLowerCase();
  if (val === "high" || val === "medium" || val === "low") return val;
  return "unrated";
}

export function ClauseOutline({
  clauses,
  selectedClauseId,
  onSelectClause,
}: ClauseOutlineProps) {
  const [search, setSearch] = useState("");
  const [tagFilter, setTagFilter] = useState<string>("all");
  const [riskFilter, setRiskFilter] = useState<string>("all");

  const riskCounts = useMemo(() => {
    const counts = { high: 0, medium: 0, low: 0, unrated: 0 };
    for (const cl of clauses) {
      counts[normalizeRisk(cl.risk_level)] += 1;
    }
    return counts;
  }, [clauses]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return clauses.filter((cl) => {
      if (tagFilter !== "all" && cl.tag !== tagFilter) return false;
      if (riskFilter !== "all" && normalizeRisk(cl.risk_level) !== riskFilter) return false;
      if (!q) return true;
      return (
        (cl.heading || "").toLowerCase().includes(q) ||
        (cl.clause_number || "").toLowerCase().includes(q) ||
        cl.tag.toLowerCase().includes(q) ||
        cl.original_text.toLowerCase().includes(q) ||
        (cl.simple_explanation || "").toLowerCase().includes(q)
      );
    });
  }, [clauses, search, tagFilter, riskFilter]);

  const hasActiveFilters = search.trim() !== "" || tagFilter !== "all" || riskFilter !== "all";

  const clearFilters = () => {
    setSearch("");
    setTagFilter("all");
    setRiskFilter("all");
  };

  const applyRiskFilter = (nextRisk: string) => {
    setRiskFilter(nextRisk);
    const q = search.trim().toLowerCase();
    const matches = clauses.filter((cl) => {
      if (tagFilter !== "all" && cl.tag !== tagFilter) return false;
      if (nextRisk !== "all" && normalizeRisk(cl.risk_level) !== nextRisk) return false;
      if (!q) return true;
      return (
        (cl.heading || "").toLowerCase().includes(q) ||
        (cl.clause_number || "").toLowerCase().includes(q) ||
        cl.tag.toLowerCase().includes(q) ||
        cl.original_text.toLowerCase().includes(q) ||
        (cl.simple_explanation || "").toLowerCase().includes(q)
      );
    });
    if (matches.length > 0 && !matches.some((m) => m.id === selectedClauseId)) {
      onSelectClause(matches[0]);
    }
  };

  const applyTagFilter = (nextTag: string) => {
    setTagFilter(nextTag);
    const q = search.trim().toLowerCase();
    const matches = clauses.filter((cl) => {
      if (nextTag !== "all" && cl.tag !== nextTag) return false;
      if (riskFilter !== "all" && normalizeRisk(cl.risk_level) !== riskFilter) return false;
      if (!q) return true;
      return (
        (cl.heading || "").toLowerCase().includes(q) ||
        (cl.clause_number || "").toLowerCase().includes(q) ||
        cl.tag.toLowerCase().includes(q) ||
        cl.original_text.toLowerCase().includes(q) ||
        (cl.simple_explanation || "").toLowerCase().includes(q)
      );
    });
    if (matches.length > 0 && !matches.some((m) => m.id === selectedClauseId)) {
      onSelectClause(matches[0]);
    }
  };

  return (
    <div className="flex h-full flex-col border-r bg-card">
      <div className="space-y-2 border-b p-3">
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search clauses..."
            aria-label="Search clauses"
            className="h-8 pl-8 text-xs"
          />
        </div>
        <div className="grid grid-cols-2 gap-1.5">
          <select
            value={tagFilter}
            onChange={(e) => applyTagFilter(e.target.value)}
            aria-label="Filter clauses by tag"
            className="h-7 rounded-md border border-input bg-card px-1.5 text-[11px] text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="all" className="bg-card text-foreground">
              All tags
            </option>
            {CLAUSE_TAGS.map((t) => (
              <option key={t} value={t} className="bg-card text-foreground">
                {t}
              </option>
            ))}
          </select>
          <select
            value={riskFilter}
            onChange={(e) => applyRiskFilter(e.target.value)}
            aria-label="Filter clauses by risk level"
            className="h-7 rounded-md border border-input bg-card px-1.5 text-[11px] text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="all" className="bg-card text-foreground">
              All risks ({clauses.length})
            </option>
            <option value="high" className="bg-card text-foreground">
              High risk ({riskCounts.high})
            </option>
            <option value="medium" className="bg-card text-foreground">
              Medium risk ({riskCounts.medium})
            </option>
            <option value="low" className="bg-card text-foreground">
              Low risk ({riskCounts.low})
            </option>
            {riskCounts.unrated > 0 && (
              <option value="unrated" className="bg-card text-foreground">
                Unrated ({riskCounts.unrated})
              </option>
            )}
          </select>
        </div>

        {/* Quick risk filter pills */}
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Quick risk filters">
          {(["all", "high", "medium", "low"] as const).map((level) => {
            const count = level === "all" ? clauses.length : riskCounts[level];
            const active = riskFilter === level;
            return (
              <button
                key={level}
                type="button"
                onClick={() => applyRiskFilter(level)}
                aria-pressed={active}
                className={cn(
                  "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium transition-colors",
                  active
                    ? level === "high"
                      ? "border-red-500 bg-red-500/15 text-red-700 dark:text-red-300"
                      : level === "medium"
                      ? "border-amber-500 bg-amber-500/15 text-amber-800 dark:text-amber-300"
                      : level === "low"
                      ? "border-emerald-500 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                      : "border-primary bg-primary/15 text-primary"
                    : "border-border text-muted-foreground hover:bg-accent"
                )}
              >
                {level !== "all" && (
                  <span className={cn("h-1.5 w-1.5 rounded-full", RISK_DOT[level])} aria-hidden="true" />
                )}
                <span className="capitalize">{level}</span>
                <span>({count})</span>
              </button>
            );
          })}
        </div>

        <div className="flex items-center justify-between text-[11px] text-muted-foreground">
          <span>
            {filtered.length} of {clauses.length} clause(s)
          </span>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="inline-flex items-center gap-0.5 font-medium text-primary hover:underline"
            >
              <X className="h-3 w-3" aria-hidden="true" />
              Clear
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2" role="listbox" aria-label="Contract clause outline">
        {filtered.length === 0 ? (
          <div className="space-y-2 p-4 text-center text-xs text-muted-foreground">
            <p>
              {clauses.length === 0
                ? "No clauses segmented yet."
                : riskFilter === "high" && riskCounts.high === 0
                ? "No high-risk clauses were flagged in this document."
                : "No clauses match your current filters."}
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={clearFilters}
                className="font-medium text-primary hover:underline"
              >
                Reset filters
              </button>
            )}
          </div>
        ) : (
          <ul className="space-y-1">
            {filtered.map((cl) => {
              const active = cl.id === selectedClauseId;
              const normRisk = normalizeRisk(cl.risk_level);
              return (
                <li key={cl.id}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={active}
                    onClick={() => onSelectClause(cl)}
                    className={cn(
                      "w-full rounded-md border px-2.5 py-2 text-left text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      active
                        ? "border-primary bg-primary/10 text-foreground"
                        : "border-transparent hover:bg-accent"
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="line-clamp-2 font-medium">
                        {cl.clause_number ? `${cl.clause_number} ` : ""}
                        {cl.heading || cl.tag}
                      </span>
                      {normRisk !== "unrated" && (
                        <span
                          className={cn("mt-1 h-2 w-2 shrink-0 rounded-full", RISK_DOT[normRisk])}
                          title={`${normRisk} risk`}
                          aria-label={`${normRisk} risk`}
                        />
                      )}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-muted-foreground">
                      <span className="rounded bg-muted px-1.5 py-0.5">{cl.tag}</span>
                      <span>p.{cl.page_start}</span>
                      {cl.cross_refs_json.length > 0 && (
                        <span className="inline-flex items-center gap-0.5 text-primary">
                          <Link2 className="h-2.5 w-2.5" aria-hidden="true" />
                          {cl.cross_refs_json.length}
                        </span>
                      )}
                      {(cl.is_ambiguous || cl.is_jurisdiction_dependent) && (
                        <AlertTriangle className="h-3 w-3 text-amber-500" aria-hidden="true" />
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
