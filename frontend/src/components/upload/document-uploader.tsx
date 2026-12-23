"use client";

import { useCallback, useRef, useState } from "react";
import { UploadCloud, FileText, AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { apiFetch } from "@/lib/api";
import { cn, formatBytes } from "@/lib/utils";
import type { DocumentItem, MultiUploadResponse, UploadResultItem } from "@/types/api";

const ACCEPTED_EXTENSIONS = ".pdf,.docx,.txt,.png,.jpg,.jpeg,.tif,.tiff";
const MAX_SIZE_BYTES = 25 * 1024 * 1024;

interface DocumentUploaderProps {
  accessToken: string;
  onUploaded: (docs: DocumentItem[]) => void;
}

export function DocumentUploader({ accessToken, onUploaded }: DocumentUploaderProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [results, setResults] = useState<UploadResultItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const handleFiles = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList || fileList.length === 0) return;
      setError(null);
      setResults([]);

      const files = Array.from(fileList);
      const oversized = files.find((f) => f.size > MAX_SIZE_BYTES);
      if (oversized) {
        setError(`"${oversized.name}" exceeds the 25 MB upload limit (${formatBytes(oversized.size)}).`);
        return;
      }

      const formData = new FormData();
      files.forEach((f) => formData.append("files", f));

      setUploading(true);
      try {
        const res = await apiFetch<MultiUploadResponse>("/api/v1/documents/upload", {
          method: "POST",
          token: accessToken,
          body: formData,
        });
        setResults(res.results);
        const created = res.results
          .filter((r): r is UploadResultItem & { document: DocumentItem } => Boolean(r.success && r.document))
          .map((r) => r.document);
        if (created.length > 0) {
          onUploaded(created);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Upload failed.");
      } finally {
        setUploading(false);
        if (inputRef.current) inputRef.current.value = "";
      }
    },
    [accessToken, onUploaded]
  );

  return (
    <Card className="p-5">
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload legal documents by clicking or dragging files here"
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void handleFiles(e.dataTransfer.files);
        }}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          dragging
            ? "border-primary bg-primary/5"
            : "border-border hover:border-primary/50 hover:bg-muted/40"
        )}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS}
          className="hidden"
          onChange={(e) => void handleFiles(e.target.files)}
        />
        {uploading ? (
          <Loader2 className="mb-3 h-9 w-9 animate-spin text-primary" aria-hidden="true" />
        ) : (
          <UploadCloud className="mb-3 h-9 w-9 text-primary" aria-hidden="true" />
        )}
        <p className="text-sm font-medium text-foreground">
          {uploading ? "Encrypting & uploading documents..." : "Drag & drop contracts here, or click to browse"}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          PDF (digital & scanned), DOCX, TXT, PNG, JPG, TIFF &middot; Up to 25 MB per file &middot; Multiple files supported
        </p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-4"
          disabled={uploading}
          onClick={(e) => {
            e.stopPropagation();
            inputRef.current?.click();
          }}
        >
          <FileText className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
          Choose files
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-3 flex items-center gap-2 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {results.length > 0 && (
        <ul className="mt-3 space-y-1.5" aria-label="Upload results">
          {results.map((item, idx) => (
            <li
              key={`${item.filename}-${idx}`}
              className="flex items-center gap-2 rounded-md border px-3 py-2 text-xs"
            >
              {item.success && item.document?.status !== "failed" ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
              ) : (
                <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
              )}
              <span className="truncate font-medium">{item.filename}</span>
              <span className="ml-auto text-muted-foreground">
                {item.success
                  ? item.document?.status === "ready"
                    ? "Ready"
                    : item.document?.status === "failed"
                      ? item.document.error_detail || "Processing failed"
                      : "Queued for OCR / parsing"
                  : item.error}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
