"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api";
import type { DocumentItem } from "@/types/api";
import type {
  ChatAskResponse,
  ChatMessageItem,
  ChatSessionDetail,
  ChatSessionItem,
  CitationItem,
} from "@/types/chat";

interface ChatTabProps {
  accessToken: string;
  currentDocumentId: string;
  allDocuments: DocumentItem[];
  onSelectCitation: (citation: CitationItem) => void;
}

const FLAG_LABELS: Record<string, string> = {
  low_ocr_quality: "Low OCR quality on cited page",
  ambiguous_clause: "Ambiguous wording",
  jurisdiction_dependent: "Jurisdiction-dependent term",
  partial_verification: "Some unsupported claims removed",
  all_claims_dropped: "Answer withheld (unverified)",
  not_found: "Not found in document",
  llm_unconfigured: "LLM key missing",
};

function ConfidenceBadge({ score }: { score: number | null }) {
  if (score === null) return null;
  const pct = Math.round(score * 100);
  if (pct >= 75) return <Badge variant="success">Confidence {pct}%</Badge>;
  if (pct >= 45) return <Badge variant="warning">Confidence {pct}%</Badge>;
  return <Badge variant="danger">Confidence {pct}%</Badge>;
}

function renderCitedText(
  content: string,
  citations: CitationItem[],
  currentDocumentId: string,
  onSelectCitation: (c: CitationItem) => void
) {
  const parts = content.split(/(\[\d+\])/g);
  return parts.map((part, idx) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (!match) return <span key={idx}>{part}</span>;
    const num = Number(match[1]);
    const cite = citations.find((c) => c.index === num);
    if (!cite) return <span key={idx}>{part}</span>;

    if (cite.document_id !== currentDocumentId) {
      return (
        <Link
          key={idx}
          href={`/documents/${cite.document_id}`}
          title={`Open ${cite.document_name}, page ${cite.page_start}`}
          className="mx-0.5 inline-flex items-center rounded bg-primary/15 px-1.5 py-0.5 text-[11px] font-semibold text-primary hover:bg-primary/25"
        >
          [{num}]
        </Link>
      );
    }

    return (
      <button
        key={idx}
        type="button"
        onClick={() => onSelectCitation(cite)}
        title={`Jump to page ${cite.page_start}: "${cite.quote.slice(0, 80)}"`}
        className="mx-0.5 inline-flex items-center rounded bg-primary/15 px-1.5 py-0.5 text-[11px] font-semibold text-primary transition-colors hover:bg-primary/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        [{num}]
      </button>
    );
  });
}

export function ChatTab({
  accessToken,
  currentDocumentId,
  allDocuments,
  onSelectCitation,
}: ChatTabProps) {
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([currentDocumentId]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedMsgId, setExpandedMsgId] = useState<string | null>(null);

  // Load most recent chat session referencing this document
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const sessions = await apiFetch<ChatSessionItem[]>(
          `/api/v1/chat/sessions?document_id=${currentDocumentId}`,
          { token: accessToken }
        );
        if (cancelled || sessions.length === 0) return;
        const latest = await apiFetch<ChatSessionDetail>(
          `/api/v1/chat/sessions/${sessions[0].id}`,
          { token: accessToken }
        );
        if (!cancelled) {
          setSessionId(latest.id);
          setMessages(latest.messages);
          if (latest.document_ids_json.length > 0) {
            setSelectedDocIds(latest.document_ids_json);
          }
        }
      } catch {
        // silent initial empty state
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [accessToken, currentDocumentId]);

  const toggleDocScope = (docId: string) => {
    setSelectedDocIds((prev) => {
      if (prev.includes(docId)) {
        return prev.length > 1 ? prev.filter((id) => id !== docId) : prev;
      }
      return [...prev, docId];
    });
  };

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;
    setLoading(true);
    setError(null);
    setQuestion("");

    try {
      const res = await apiFetch<ChatAskResponse>("/api/v1/chat/ask", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          question: trimmed,
          document_ids: selectedDocIds,
          session_id: sessionId,
        }),
      });
      setSessionId(res.session_id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to answer question.");
      setQuestion(trimmed);
    } finally {
      setLoading(false);
    }
  };

  const suggestedPrompts = [
    "What is the termination notice period?",
    "What fees or penalties are mentioned?",
    "Who owns the intellectual property?",
    "Does this contract auto-renew?",
  ];

  const otherDocs = allDocuments.filter((d) => d.id !== currentDocumentId && d.status === "ready");

  return (
    <div className="flex h-full min-h-[420px] flex-col gap-3 text-xs">
      {/* Multi-doc scope selector */}
      {otherDocs.length > 0 && (
        <div className="rounded-md border bg-muted/30 p-2.5">
          <p className="mb-1.5 text-[11px] font-medium text-muted-foreground">
            Search scope ({selectedDocIds.length} document{selectedDocIds.length > 1 ? "s" : ""})
          </p>
          <div className="flex flex-wrap gap-1.5">
            {otherDocs.map((d) => {
              const checked = selectedDocIds.includes(d.id);
              return (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => toggleDocScope(d.id)}
                  className={`rounded-full border px-2 py-0.5 text-[10px] transition-colors ${
                    checked
                      ? "border-primary bg-primary/15 text-primary"
                      : "border-border text-muted-foreground hover:bg-accent"
                  }`}
                >
                  {checked ? "✓ " : "+ "}
                  {d.filename.slice(0, 24)}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Messages area */}
      <div className="flex-1 space-y-3 overflow-y-auto pr-1">
        {messages.length === 0 ? (
          <div className="space-y-3 rounded-md border border-dashed p-4 text-center">
            <Sparkles className="mx-auto h-5 w-5 text-primary" aria-hidden="true" />
            <p className="font-medium text-foreground">Ask grounded questions about this contract</p>
            <p className="text-[11px] text-muted-foreground">
              Every factual claim is verified verbatim against your source text and linked to its exact page highlight.
            </p>
            <div className="flex flex-wrap justify-center gap-1.5 pt-1">
              {suggestedPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => setQuestion(prompt)}
                  className="rounded-full border bg-card px-2.5 py-1 text-[11px] hover:border-primary/50 hover:bg-accent"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            if (msg.role === "user") {
              return (
                <div
                  key={msg.id}
                  className="ml-6 rounded-lg bg-primary px-3 py-2 text-primary-foreground"
                >
                  {msg.content}
                </div>
              );
            }

            const dropped = msg.structured_response_json?.dropped_claims || [];
            const expanded = expandedMsgId === msg.id;

            return (
              <div key={msg.id} className="space-y-2 rounded-lg border bg-card p-3">
                <p className="leading-relaxed text-foreground">
                  {renderCitedText(msg.content, msg.citations_json, currentDocumentId, onSelectCitation)}
                </p>

                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  {!msg.not_found && <ConfidenceBadge score={msg.confidence} />}
                  {msg.citations_json.length > 0 && (
                    <Badge variant="outline">
                      <CheckCircle2 className="mr-1 h-3 w-3 text-emerald-600" aria-hidden="true" />
                      {msg.citations_json.length} verified citation
                      {msg.citations_json.length > 1 ? "s" : ""}
                    </Badge>
                  )}
                  {msg.flags_json.map((flag) => (
                    <Badge key={flag} variant="warning">
                      <AlertTriangle className="mr-1 h-3 w-3" aria-hidden="true" />
                      {FLAG_LABELS[flag] || flag}
                    </Badge>
                  ))}
                </div>

                {(msg.citations_json.length > 0 || dropped.length > 0) && (
                  <button
                    type="button"
                    onClick={() => setExpandedMsgId(expanded ? null : msg.id)}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    {expanded ? "Hide" : "Show"} sources &amp; verification
                    {expanded ? (
                      <ChevronUp className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-3 w-3" aria-hidden="true" />
                    )}
                  </button>
                )}

                {expanded && (
                  <div className="space-y-2 rounded border bg-muted/30 p-2.5 text-[11px]">
                    {msg.citations_json.map((c) => (
                      <button
                        key={c.chunk_id + c.index}
                        type="button"
                        onClick={() => onSelectCitation(c)}
                        className="block w-full rounded border bg-card p-2 text-left hover:border-primary/50"
                      >
                        <div className="flex items-center justify-between font-medium">
                          <span className="text-primary">
                            [{c.index}] {c.document_name} &middot; p.{c.page_start}
                          </span>
                          <span className="text-emerald-600">Verbatim match</span>
                        </div>
                        <p className="mt-1 italic text-muted-foreground">&ldquo;{c.quote}&rdquo;</p>
                      </button>
                    ))}

                    {dropped.length > 0 && (
                      <div className="rounded border border-amber-500/30 bg-amber-500/10 p-2">
                        <p className="font-medium text-amber-900 dark:text-amber-200">
                          Removed unsupported claim(s):
                        </p>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-amber-900/90 dark:text-amber-200/90">
                          {dropped.map((d, i) => (
                            <li key={i}>
                              <span>{d.text}</span>
                              <span className="block text-[10px] opacity-80">
                                Reason: {d.issues.join(" ")}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}

                <p className="border-t pt-1.5 text-[10px] text-muted-foreground">
                  {msg.structured_response_json?.disclaimer ||
                    "Informational only, not legal advice. Consult a qualified lawyer for important decisions."}
                </p>
              </div>
            );
          })
        )}

        {loading && (
          <div className="flex items-center gap-2 rounded-md border bg-card p-3 text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-primary" aria-hidden="true" />
            Searching clauses and verifying citations...
          </div>
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-red-500/30 bg-red-500/10 p-2 text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Input form */}
      <form onSubmit={(e) => void handleAsk(e)} className="flex items-center gap-2 border-t pt-2.5">
        <Input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question about this contract..."
          aria-label="Ask a question about this contract"
          className="h-9 text-xs"
          disabled={loading}
        />
        <Button type="submit" size="icon" className="h-9 w-9 shrink-0" disabled={loading || !question.trim()} aria-label="Send question">
          <Send className="h-4 w-4" aria-hidden="true" />
        </Button>
      </form>
    </div>
  );
}
