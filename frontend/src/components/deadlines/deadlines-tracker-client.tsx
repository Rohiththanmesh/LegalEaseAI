"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  Bell,
  BellOff,
  Calculator,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Circle,
  Download,
  List,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DisclaimerBanner } from "@/components/layout/disclaimer-banner";
import { apiFetch, apiUrl } from "@/lib/api";
import type { DeadlineItem } from "@/types/deadlines";

interface DeadlinesTrackerClientProps {
  accessToken: string;
  initialDeadlines: DeadlineItem[];
}

export function DeadlinesTrackerClient({
  accessToken,
  initialDeadlines,
}: DeadlinesTrackerClientProps) {
  const [deadlines, setDeadlines] = useState<DeadlineItem[]>(initialDeadlines);
  const [view, setView] = useState<"list" | "calendar">("list");
  const [typeFilter, setTypeFilter] = useState("all");
  const [monthCursor, setMonthCursor] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });

  const filtered = useMemo(
    () => deadlines.filter((d) => typeFilter === "all" || d.obligation_type === typeFilter),
    [deadlines, typeFilter]
  );

  const toggle = async (id: string, body: Record<string, unknown>) => {
    const updated = await apiFetch<DeadlineItem>(`/api/v1/deadlines/${id}`, {
      method: "PATCH",
      token: accessToken,
      body: JSON.stringify(body),
    });
    setDeadlines((prev) => prev.map((d) => (d.id === id ? updated : d)));
  };

  const handleExportIcs = async () => {
    const res = await fetch(apiUrl("/api/v1/deadlines/export/ics"), {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "legalease-deadlines.ics";
    a.click();
    URL.revokeObjectURL(url);
  };

  // Calendar grid generation
  const year = monthCursor.getFullYear();
  const month = monthCursor.getMonth();
  const firstWeekday = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const monthLabel = monthCursor.toLocaleDateString("en-US", { month: "long", year: "numeric" });

  const byDate = useMemo(() => {
    const map = new Map<string, DeadlineItem[]>();
    for (const dl of filtered) {
      if (!dl.due_date) continue;
      const list = map.get(dl.due_date) || [];
      list.push(dl);
      map.set(dl.due_date, list);
    }
    return map;
  }, [filtered]);

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Deadlines &amp; Obligations</h1>
          <p className="text-sm text-muted-foreground">
            Track contract notice periods, renewals, payment schedules, and computed relative dates.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            aria-label="Filter deadlines by type"
            className="h-9 rounded-md border border-input bg-card px-2.5 text-xs"
          >
            <option value="all">All types</option>
            <option value="deadline">Deadlines</option>
            <option value="notice_period">Notice periods</option>
            <option value="renewal">Renewals</option>
            <option value="payment">Payments</option>
            <option value="recurring">Recurring</option>
            <option value="expiry">Expirations</option>
          </select>

          <div className="inline-flex rounded-md border bg-card p-0.5" role="group" aria-label="View mode">
            <Button
              variant={view === "list" ? "default" : "ghost"}
              size="sm"
              className="h-8 text-xs"
              onClick={() => setView("list")}
            >
              <List className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
              List
            </Button>
            <Button
              variant={view === "calendar" ? "default" : "ghost"}
              size="sm"
              className="h-8 text-xs"
              onClick={() => setView("calendar")}
            >
              <Calendar className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
              Calendar
            </Button>
          </div>

          <Button
            variant="outline"
            size="sm"
            className="h-9 text-xs"
            onClick={() => void handleExportIcs()}
            disabled={!deadlines.some((d) => Boolean(d.due_date))}
          >
            <Download className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            Export .ics
          </Button>
        </div>
      </div>

      <DisclaimerBanner />

      {view === "list" ? (
        <Card>
          <CardHeader>
            <CardTitle>All Tracked Items ({filtered.length})</CardTitle>
            <CardDescription>
              Email reminders are sent automatically ahead of each enabled due date.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {filtered.length === 0 ? (
              <p className="py-10 text-center text-sm text-muted-foreground">
                No deadlines tracked yet. Upload a contract to extract dates and obligations automatically.
              </p>
            ) : (
              <ul className="divide-y">
                {filtered.map((dl) => (
                  <li key={dl.id} className="flex flex-col gap-2 py-3.5 sm:flex-row sm:items-start sm:justify-between">
                    <div className="flex items-start gap-2.5">
                      <button
                        type="button"
                        onClick={() => void toggle(dl.id, { is_completed: !dl.is_completed })}
                        aria-label={dl.is_completed ? "Mark incomplete" : "Mark complete"}
                        className="mt-0.5 text-primary"
                      >
                        {dl.is_completed ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                        ) : (
                          <Circle className="h-4 w-4" aria-hidden="true" />
                        )}
                      </button>
                      <div className="space-y-1">
                        <p className={`text-sm font-medium ${dl.is_completed ? "line-through opacity-60" : ""}`}>
                          {dl.title}
                        </p>
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                          <Link
                            href={`/documents/${dl.document_id}`}
                            className="text-primary hover:underline"
                          >
                            {dl.document_name || "View contract"}
                          </Link>
                          <Badge variant="secondary" className="capitalize">
                            {dl.obligation_type.replace("_", " ")}
                          </Badge>
                          {dl.due_date ? (
                            <Badge variant="default">{dl.due_date}</Badge>
                          ) : (
                            <Badge variant="warning">Needs anchor date</Badge>
                          )}
                        </div>
                        {dl.calculation_explanation && (
                          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                            <Calculator className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                            {dl.calculation_explanation}
                          </p>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => void toggle(dl.id, { reminder_enabled: !dl.reminder_enabled })}
                      aria-label={dl.reminder_enabled ? "Disable reminder" : "Enable reminder"}
                      className="inline-flex items-center gap-1 self-start rounded-md border px-2.5 py-1 text-xs hover:bg-accent"
                    >
                      {dl.reminder_enabled ? (
                        <>
                          <Bell className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          Reminder on
                        </>
                      ) : (
                        <>
                          <BellOff className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
                          Muted
                        </>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">{monthLabel}</CardTitle>
            <div className="flex items-center gap-1">
              <Button
                variant="outline"
                size="icon"
                className="h-8 w-8"
                onClick={() => setMonthCursor(new Date(year, month - 1, 1))}
                aria-label="Previous month"
              >
                <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              </Button>
              <Button
                variant="outline"
                size="icon"
                className="h-8 w-8"
                onClick={() => setMonthCursor(new Date(year, month + 1, 1))}
                aria-label="Next month"
              >
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-7 gap-px rounded-md border bg-border text-xs">
              {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
                <div key={d} className="bg-muted px-2 py-1.5 text-center font-medium text-muted-foreground">
                  {d}
                </div>
              ))}
              {Array.from({ length: firstWeekday }).map((_, i) => (
                <div key={`pad-${i}`} className="min-h-[84px] bg-card/50 p-1.5" />
              ))}
              {Array.from({ length: daysInMonth }).map((_, idx) => {
                const day = idx + 1;
                const iso = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
                const dayItems = byDate.get(iso) || [];
                return (
                  <div key={iso} className="min-h-[84px] bg-card p-1.5">
                    <div className="mb-1 text-[11px] font-medium text-muted-foreground">{day}</div>
                    <div className="space-y-1">
                      {dayItems.map((it) => (
                        <Link
                          key={it.id}
                          href={`/documents/${it.document_id}`}
                          className="block truncate rounded bg-primary/15 px-1.5 py-0.5 text-[10px] font-medium text-primary hover:bg-primary/25"
                          title={it.title}
                        >
                          {it.title}
                        </Link>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
