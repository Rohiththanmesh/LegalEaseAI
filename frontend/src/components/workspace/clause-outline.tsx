"use client";

import { useMemo, useState } from "react";
import { Search, Link2, AlertTriangle } from "lucide-react";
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

export function ClauseOutline({
  clauses,
  selectedClauseId,
  onSelectClause,
}: ClauseOutlineProps) {
  const [search, setSearch] = useState("");
  const [tagFilter, setTagFilter] = useState<string>("all");
  const [riskFilter, setRiskFilter] = useState<string>("all");

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return clauses.filter((cl) => {
      if (tagFilter !== "all" && cl.tag !== tagFilter) return false;
      if (riskFilter !== "all" && cl.risk_level !== riskFilter) return false;
      if (!q) return true;
      return (
        (cl.heading || "").toLowerCase().includes(q) ||
        (cl.clause_number || "").toLowerCase().includes(q) ||
        cl.tag.toLowerCase().includes(q) ||
        cl.original_text.toLowerCase().includes(q)
      );
    });
  }, [clauses, search, tagFilter, riskFilter]);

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
            onChange={(e) => setTagFilter(e.target.value)}
            aria-label="Filter clauses by tag"
            className="h-7 rounded-md border border-input bg-background px-1.5 text-[11px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="all">All tags</option>
            {CLAUSE_TAGS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <select
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
            aria-label="Filter clauses by risk level"
            className="h-7 rounded-md border border-input bg-background px-1.5 text-[11px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="all">All risks</option>
            <option value="high">High risk</option>
            <option value="medium">Medium risk</option>
            <option value="low">Low risk</option>
          </select>
        </div>
        <p className="text-[11px] text-muted-foreground">
          {filtered.length} of {clauses.length} clause(s)
        </p>
      </div>

      <div className="flex-1 overflow-y-auto p-2" role="listbox" aria-label="Contract clause outline">
        {filtered.length === 0 ? (
          <p className="p-4 text-center text-xs text-muted-foreground">
            {clauses.length === 0 ? "No clauses segmented yet." : "No clauses match filters."}
          </p>
        ) : (
          <ul className="space-y-1">
            {filtered.map((cl) => {
              const active = cl.id === selectedClauseId;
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
                      {cl.risk_level && (
                        <span
                          className={cn("mt-1 h-2 w-2 shrink-0 rounded-full", RISK_DOT[cl.risk_level])}
                          title={`${cl.risk_level} risk`}
                          aria-label={`${cl.risk_level} risk`}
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
