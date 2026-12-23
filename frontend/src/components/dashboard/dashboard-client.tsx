"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  FileText,
  Trash2,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  ExternalLink,
  MessageSquare,
  ScanText,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DisclaimerBanner } from "@/components/layout/disclaimer-banner";
import { DocumentUploader } from "@/components/upload/document-uploader";
import { apiFetch } from "@/lib/api";
import { formatBytes, formatDate } from "@/lib/utils";
import type { DocumentItem, DocumentStatusResponse } from "@/types/api";
import type { ChatSessionItem } from "@/types/chat";
import type { DeadlineItem } from "@/types/deadlines";

const PROCESSING_STATUSES = new Set(["pending", "scanning", "parsing", "ocr", "analyzing", "indexing"]);

function StatusBadge({ status }: { status: DocumentItem["status"] }) {
  if (status === "ready") {
    return (
      <Badge variant="success">
        <CheckCircle2 className="mr-1 h-3 w-3" aria-hidden="true" />
        Ready
      </Badge>
    );
  }
  if (status === "failed") {
    return (
      <Badge variant="danger">
        <AlertTriangle className="mr-1 h-3 w-3" aria-hidden="true" />
        Failed
      </Badge>
    );
  }
  return (
    <Badge variant="default">
      <Loader2 className="mr-1 h-3 w-3 animate-spin" aria-hidden="true" />
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </Badge>
  );
}

interface DashboardClientProps {
  accessToken: string;
  initialDocuments: DocumentItem[];
  recentChats?: ChatSessionItem[];
  upcomingDeadlines?: DeadlineItem[];
  userName: string;
}

export function DashboardClient({
  accessToken,
  initialDocuments,
  recentChats = [],
  upcomingDeadlines = [],
  userName,
}: DashboardClientProps) {
  const [documents, setDocuments] = useState<DocumentItem[]>(initialDocuments);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const handleUploaded = useCallback((newDocs: DocumentItem[]) => {
    setDocuments((prev) => [...newDocs, ...prev]);
  }, []);

  // Poll lightweight status endpoint while any document is still processing
  useEffect(() => {
    const active = documents.filter((d) => PROCESSING_STATUSES.has(d.status));
    if (active.length === 0) return;

    const timer = setInterval(() => {
      void (async () => {
        const updates = await Promise.allSettled(
          active.map((doc) =>
            apiFetch<DocumentStatusResponse>(`/api/v1/documents/${doc.id}/status`, {
              token: accessToken,
            })
          )
        );
        setDocuments((prev) =>
          prev.map((doc) => {
            const idx = active.findIndex((a) => a.id === doc.id);
            if (idx === -1) return doc;
            const res = updates[idx];
            if (res.status !== "fulfilled") return doc;
            return { ...doc, ...res.value };
          })
        );
      })();
    }, 2500);

    return () => clearInterval(timer);
  }, [documents, accessToken]);

  const handleDelete = async (doc: DocumentItem) => {
    if (!window.confirm(`Permanently delete "${doc.filename}" and all derived data?`)) return;
    setBusyId(doc.id);
    setError(null);
    try {
      await apiFetch(`/api/v1/documents/${doc.id}`, {
        method: "DELETE",
        token: accessToken,
      });
      setDocuments((prev) => prev.filter((d) => d.id !== doc.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete document.");
    } finally {
      setBusyId(null);
    }
  };

  const handleReprocess = async (doc: DocumentItem) => {
    setBusyId(doc.id);
    setError(null);
    try {
      const updated = await apiFetch<DocumentStatusResponse>(
        `/api/v1/documents/${doc.id}/reprocess`,
        { method: "POST", token: accessToken }
      );
      setDocuments((prev) => prev.map((d) => (d.id === doc.id ? { ...d, ...updated } : d)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reprocess document.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Welcome back{userName ? `, ${userName}` : ""}. Upload contracts to parse, run OCR, and prepare for analysis.
          </p>
        </div>
      </div>

      <DisclaimerBanner />

      <DocumentUploader accessToken={accessToken} onUploaded={handleUploaded} />

      {error && (
        <div role="alert" className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Your Documents</CardTitle>
          <CardDescription>
            Files are encrypted at rest (AES-256-GCM) and isolated per account.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {documents.length === 0 ? (
            <div className="rounded-lg border border-dashed py-12 text-center">
              <FileText className="mx-auto mb-2 h-8 w-8 text-muted-foreground" aria-hidden="true" />
              <p className="text-sm font-medium">No documents uploaded yet</p>
              <p className="mt-1 text-xs text-muted-foreground">
                Drop a contract PDF, scanned PDF, DOCX, TXT, or image above to get started.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase tracking-wider text-muted-foreground">
                    <th className="py-2.5 pr-4 font-medium">Document</th>
                    <th className="py-2.5 pr-4 font-medium">Status</th>
                    <th className="py-2.5 pr-4 font-medium">OCR / Pages</th>
                    <th className="py-2.5 pr-4 font-medium">Uploaded</th>
                    <th className="py-2.5 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {documents.map((doc) => (
                    <tr key={doc.id} className="align-top">
                      <td className="py-3 pr-4">
                        <Link
                          href={`/documents/${doc.id}`}
                          className="font-medium text-foreground hover:text-primary hover:underline"
                        >
                          {doc.filename}
                        </Link>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          {doc.file_ext.toUpperCase()} &middot; {formatBytes(doc.file_size_bytes)}
                        </p>
                        {doc.status_message && (
                          <p className="mt-0.5 text-xs text-muted-foreground">{doc.status_message}</p>
                        )}
                        {doc.low_confidence_pages.length > 0 && (
                          <p className="mt-1 flex items-center gap-1 text-xs text-amber-700 dark:text-amber-300">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            Low OCR confidence on page(s): {doc.low_confidence_pages.join(", ")}
                          </p>
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={doc.status} />
                      </td>
                      <td className="py-3 pr-4 text-xs text-muted-foreground">
                        <div>{doc.page_count > 0 ? `${doc.page_count} page(s)` : "—"}</div>
                        {doc.is_scanned && doc.ocr_confidence !== null && (
                          <div className="mt-1 inline-flex items-center gap-1">
                            <ScanText className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                            <span>OCR {doc.ocr_confidence.toFixed(1)}%</span>
                          </div>
                        )}
                      </td>
                      <td className="py-3 pr-4 text-xs text-muted-foreground">
                        {formatDate(doc.created_at)}
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Link href={`/documents/${doc.id}`}>
                            <Button variant="ghost" size="sm" aria-label={`Open ${doc.filename}`}>
                              <ExternalLink className="h-4 w-4" aria-hidden="true" />
                            </Button>
                          </Link>
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={busyId === doc.id}
                            onClick={() => void handleReprocess(doc)}
                            aria-label={`Reprocess ${doc.filename}`}
                          >
                            <RefreshCw className="h-4 w-4" aria-hidden="true" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={busyId === doc.id}
                            onClick={() => void handleDelete(doc)}
                            aria-label={`Delete ${doc.filename}`}
                          >
                            <Trash2 className="h-4 w-4 text-destructive" aria-hidden="true" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <CalendarClock className="h-4 w-4 text-primary" aria-hidden="true" />
                Upcoming Deadlines
              </CardTitle>
              <CardDescription>Computed dates and notice windows.</CardDescription>
            </div>
            <Link href="/deadlines">
              <Button variant="ghost" size="sm" className="text-xs">
                View all
              </Button>
            </Link>
          </CardHeader>
          <CardContent>
            {upcomingDeadlines.length === 0 ? (
              <p className="text-xs text-muted-foreground">No upcoming deadlines yet.</p>
            ) : (
              <ul className="divide-y">
                {upcomingDeadlines.slice(0, 5).map((dl) => (
                  <li key={dl.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                    <Link
                      href={`/documents/${dl.document_id}`}
                      className="truncate font-medium hover:text-primary hover:underline"
                    >
                      {dl.title}
                    </Link>
                    <Badge variant="default" className="shrink-0">
                      {dl.due_date}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <MessageSquare className="h-4 w-4 text-primary" aria-hidden="true" />
              Recent Chats
            </CardTitle>
            <CardDescription>Resume a grounded Q&amp;A conversation.</CardDescription>
          </CardHeader>
          <CardContent>
            {recentChats.length === 0 ? (
              <p className="text-xs text-muted-foreground">No conversations yet.</p>
            ) : (
              <ul className="divide-y">
                {recentChats.slice(0, 5).map((chat) => {
                  const targetDoc = chat.document_ids_json[0];
                  return (
                    <li key={chat.id} className="flex items-center justify-between py-2.5 text-sm">
                      <Link
                        href={targetDoc ? `/documents/${targetDoc}` : "/dashboard"}
                        className="truncate font-medium hover:text-primary hover:underline"
                      >
                        {chat.title}
                      </Link>
                      <span className="ml-4 shrink-0 text-xs text-muted-foreground">
                        {formatDate(chat.updated_at)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
