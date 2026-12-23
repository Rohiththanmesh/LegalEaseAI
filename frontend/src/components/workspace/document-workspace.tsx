"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  CalendarClock,
  Download,
  FileText,
  Loader2,
  MessageSquare,
  RefreshCw,
  ScanText,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DisclaimerBanner } from "@/components/layout/disclaimer-banner";
import { DeadlinesTab } from "@/components/deadlines/deadlines-tab";
import { PdfViewer } from "@/components/viewer/pdf-viewer";
import { ChatTab } from "@/components/workspace/chat-tab";
import { ClauseDetailView } from "@/components/workspace/clause-detail-view";
import { ClauseOutline } from "@/components/workspace/clause-outline";
import { SummaryTab } from "@/components/workspace/summary-tab";
import { apiFetch, apiUrl } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { DocumentItem, DocumentStatusResponse } from "@/types/api";
import type { CitationItem } from "@/types/chat";
import type {
  BoundingBox,
  ClauseItem,
  DocumentPageData,
  DocumentSummaryData,
  ExtractedFieldsData,
} from "@/types/workspace";

type RightTab = "summary" | "clauses" | "chat" | "deadlines";

interface DocumentWorkspaceProps {
  accessToken: string;
  initialDocument: DocumentItem;
  allDocuments: DocumentItem[];
  initialPages: DocumentPageData[];
  initialClauses: ClauseItem[];
  viewerUrl: string;
}

const PROCESSING_STATUSES = new Set(["pending", "scanning", "parsing", "ocr", "analyzing", "indexing"]);

export function DocumentWorkspace({
  accessToken,
  initialDocument,
  allDocuments,
  initialPages,
  initialClauses,
  viewerUrl,
}: DocumentWorkspaceProps) {
  const [doc, setDoc] = useState<DocumentItem>(initialDocument);
  const [clauses, setClauses] = useState<ClauseItem[]>(initialClauses);
  const [selectedClause, setSelectedClause] = useState<ClauseItem | null>(
    initialClauses[0] || null
  );
  const [activePage, setActivePage] = useState(initialClauses[0]?.page_start || 1);
  const [highlights, setHighlights] = useState<BoundingBox[]>(
    initialClauses[0]?.bboxes_json || []
  );
  const [activeTab, setActiveTab] = useState<RightTab>("summary");
  const [analyzing, setAnalyzing] = useState(false);

  // Poll while document is still processing/analyzing
  useEffect(() => {
    if (!PROCESSING_STATUSES.has(doc.status)) return;
    const timer = setInterval(() => {
      void (async () => {
        try {
          const st = await apiFetch<DocumentStatusResponse>(
            `/api/v1/documents/${doc.id}/status`,
            { token: accessToken }
          );
          setDoc((prev) => ({ ...prev, ...st }));
          if (!PROCESSING_STATUSES.has(st.status)) {
            const [freshDoc, freshClauses] = await Promise.all([
              apiFetch<DocumentItem>(`/api/v1/documents/${doc.id}`, { token: accessToken }),
              apiFetch<ClauseItem[]>(`/api/v1/documents/${doc.id}/clauses`, {
                token: accessToken,
              }),
            ]);
            setDoc(freshDoc);
            setClauses(freshClauses);
            if (freshClauses.length > 0) {
              setSelectedClause((prev) => {
                if (!prev) {
                  setActivePage(freshClauses[0].page_start);
                  setHighlights(freshClauses[0].bboxes_json);
                  return freshClauses[0];
                }
                const match = freshClauses.find(
                  (c) => c.order_index === prev.order_index
                );
                return match || freshClauses[0];
              });
            }
          }
        } catch {
          // retry on next tick
        }
      })();
    }, 2500);
    return () => clearInterval(timer);
  }, [doc.id, doc.status, accessToken]);

  const handleSelectClause = (clause: ClauseItem) => {
    setSelectedClause(clause);
    setActivePage(clause.page_start);
    setHighlights(
      clause.bboxes_json.map((b) => ({
        ...b,
        label: clause.heading || clause.tag,
      }))
    );
    setActiveTab("clauses");
  };

  const handleJumpToClauseId = (clauseId: string) => {
    const target = clauses.find((c) => c.id === clauseId);
    if (target) handleSelectClause(target);
  };

  const handleSelectCitation = (citation: CitationItem) => {
    setActivePage(citation.page_start);
    if (citation.bboxes && citation.bboxes.length > 0) {
      setHighlights(
        citation.bboxes.map((b) => ({
          ...b,
          label: `[${citation.index}] ${citation.quote.slice(0, 70)}`,
        }))
      );
    } else if (citation.clause_id) {
      const cl = clauses.find((c) => c.id === citation.clause_id);
      if (cl) setHighlights(cl.bboxes_json);
    }
  };

  const handleReanalyze = async () => {
    setAnalyzing(true);
    try {
      await apiFetch(`/api/v1/documents/${doc.id}/analyze`, {
        method: "POST",
        token: accessToken,
      });
      setDoc((prev) => ({
        ...prev,
        status: "analyzing",
        status_message: "Re-running clause segmentation and plain-language analysis",
      }));
    } finally {
      setAnalyzing(false);
    }
  };

  const handleExportPdf = async () => {
    const res = await fetch(apiUrl(`/api/v1/documents/${doc.id}/export/pdf`), {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${doc.filename.replace(/\.[^.]+$/, "")}-summary.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const fallbackPageText = initialPages.find((p) => p.page_number === activePage)?.text;
  const tabs: { id: RightTab; label: string; icon: React.ReactNode }[] = [
    { id: "summary", label: "Summary", icon: <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> },
    { id: "clauses", label: "Clauses", icon: <FileText className="h-3.5 w-3.5" aria-hidden="true" /> },
    { id: "chat", label: "Chat", icon: <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" /> },
    { id: "deadlines", label: "Deadlines", icon: <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" /> },
  ];

  return (
    <div className="flex h-[calc(100vh-3.5rem)] flex-col overflow-hidden">
      {/* Workspace header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-card px-4 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <Link href="/dashboard">
            <Button variant="ghost" size="sm" className="h-8 px-2">
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span className="sr-only">Back to dashboard</span>
            </Button>
          </Link>
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold">{doc.filename}</h1>
            <p className="truncate text-[11px] text-muted-foreground">{doc.status_message}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {doc.is_scanned && doc.ocr_confidence !== null && (
            <Badge variant={doc.low_confidence_pages.length > 0 ? "warning" : "secondary"}>
              <ScanText className="mr-1 h-3 w-3" aria-hidden="true" />
              OCR {doc.ocr_confidence.toFixed(1)}%
            </Badge>
          )}
          <Button
            variant="outline"
            size="sm"
            className="h-8 text-xs"
            onClick={() => void handleExportPdf()}
          >
            <Download className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            Export PDF
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-8 text-xs"
            disabled={analyzing || PROCESSING_STATUSES.has(doc.status)}
            onClick={() => void handleReanalyze()}
          >
            {PROCESSING_STATUSES.has(doc.status) ? (
              <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            )}
            Re-analyze
          </Button>
        </div>
      </div>

      {/* Three-panel layout */}
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[260px_minmax(0,1fr)_400px] xl:grid-cols-[280px_minmax(0,1fr)_440px]">
        {/* Left Panel: Clause Outline */}
        <aside className="hidden min-h-0 lg:block" aria-label="Clause outline">
          <ClauseOutline
            clauses={clauses}
            selectedClauseId={selectedClause?.id || null}
            onSelectClause={handleSelectClause}
          />
        </aside>

        {/* Center Panel: PDF Viewer with Highlights */}
        <section className="min-h-0 border-r" aria-label="Document viewer">
          <PdfViewer
            fileUrl={viewerUrl}
            activePage={activePage}
            onPageChange={setActivePage}
            highlights={highlights}
            lowConfidencePages={doc.low_confidence_pages}
            fallbackText={fallbackPageText}
          />
        </section>

        {/* Right Panel: Summary / Clauses / Chat / Deadlines */}
        <aside className="flex min-h-0 flex-col bg-card" aria-label="Analysis panel">
          <div className="grid grid-cols-4 border-b" role="tablist" aria-label="Workspace panels">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={cn(
                  "flex items-center justify-center gap-1 border-b-2 px-2 py-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                  activeTab === tab.id
                    ? "border-primary text-primary"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                )}
              >
                {tab.icon}
                <span>{tab.label}</span>
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-4">
            <div className="mb-3">
              <DisclaimerBanner />
            </div>

            {activeTab === "summary" && (
              <SummaryTab
                summary={(doc.summary_json as DocumentSummaryData) || null}
                fields={(doc.extracted_fields_json as ExtractedFieldsData) || null}
                isAnalyzing={analyzing || PROCESSING_STATUSES.has(doc.status)}
                onReanalyze={() => void handleReanalyze()}
              />
            )}

            {activeTab === "clauses" && (
              <div className="space-y-3">
                {clauses.length > 0 && (
                  <div className="lg:hidden">
                    <label htmlFor="mobile-clause-select" className="sr-only">
                      Select a clause
                    </label>
                    <select
                      id="mobile-clause-select"
                      value={selectedClause?.id || ""}
                      onChange={(e) => handleJumpToClauseId(e.target.value)}
                      className="h-9 w-full rounded-md border border-input bg-background px-2 text-xs"
                    >
                      {clauses.map((cl) => (
                        <option key={cl.id} value={cl.id}>
                          {cl.clause_number ? `${cl.clause_number} ` : ""}
                          {cl.heading || cl.tag} (p.{cl.page_start})
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                <ClauseDetailView
                  clause={selectedClause}
                  onJumpToClauseId={handleJumpToClauseId}
                />
              </div>
            )}

            {activeTab === "chat" && (
              <ChatTab
                accessToken={accessToken}
                currentDocumentId={doc.id}
                allDocuments={allDocuments}
                onSelectCitation={handleSelectCitation}
              />
            )}

            {activeTab === "deadlines" && (
              <DeadlinesTab
                accessToken={accessToken}
                documentId={doc.id}
                onJumpToPage={(page) => setActivePage(page)}
              />
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
