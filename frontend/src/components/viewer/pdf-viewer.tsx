"use client";

import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  ZoomOut,
  AlertTriangle,
  Loader2,
  ExternalLink,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { BoundingBox } from "@/types/workspace";

interface PdfViewerProps {
  fileUrl: string;
  activePage: number;
  onPageChange: (page: number) => void;
  highlights: BoundingBox[];
  lowConfidencePages: number[];
  fallbackText?: string;
}

export function PdfViewer({
  fileUrl,
  activePage,
  onPageChange,
  highlights,
  lowConfidencePages,
  fallbackText,
}: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const highlightRef = useRef<HTMLDivElement>(null);
  const [pdfDoc, setPdfDoc] = useState<{
    numPages: number;
    getPage: (n: number) => Promise<{
      getViewport: (opts: { scale: number }) => { width: number; height: number };
      render: (opts: {
        canvasContext: CanvasRenderingContext2D;
        viewport: { width: number; height: number };
      }) => { promise: Promise<void>; cancel: () => void };
    }>;
  } | null>(null);
  const [numPages, setNumPages] = useState(0);
  const [scale, setScale] = useState(1.15);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [canvasDims, setCanvasDims] = useState({ width: 0, height: 0 });

  // Load PDF document via pdfjs-dist dynamically (browser only)
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    void (async () => {
      try {
        const pdfjsLib = await import("pdfjs-dist");
        pdfjsLib.GlobalWorkerOptions.workerSrc = `https://unpkg.com/pdfjs-dist@${pdfjsLib.version}/build/pdf.worker.min.mjs`;
        const loadingTask = pdfjsLib.getDocument({ url: fileUrl });
        const loaded = await loadingTask.promise;
        if (!cancelled) {
          setPdfDoc(loaded as unknown as typeof pdfDoc);
          setNumPages(loaded.numPages);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not render PDF preview.");
          setLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [fileUrl]);

  // Render active page to canvas
  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    const safePage = Math.max(1, Math.min(activePage, pdfDoc.numPages));
    let renderTask: { promise: Promise<void>; cancel: () => void } | null = null;
    let cancelled = false;

    void (async () => {
      try {
        const page = await pdfDoc.getPage(safePage);
        if (cancelled || !canvasRef.current) return;
        const viewport = page.getViewport({ scale });
        const canvas = canvasRef.current;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;

        canvas.width = viewport.width;
        canvas.height = viewport.height;
        setCanvasDims({ width: viewport.width, height: viewport.height });

        renderTask = page.render({ canvasContext: ctx, viewport });
        await renderTask.promise;

        // Scroll active highlight into view smoothly after rendering
        if (highlightRef.current) {
          highlightRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      } catch {
        // Ignore cancellation errors during rapid page/zoom changes
      }
    })();

    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [pdfDoc, activePage, scale, highlights]);

  const pageHighlights = highlights.filter((h) => h.page === activePage);
  const isLowConfPage = lowConfidencePages.includes(activePage);

  return (
    <div
      className="flex h-full flex-col bg-slate-100/80 dark:bg-slate-950/60"
      tabIndex={0}
      aria-label="Document PDF viewer"
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" && activePage > 1) onPageChange(activePage - 1);
        if (e.key === "ArrowRight" && numPages > 0 && activePage < numPages)
          onPageChange(activePage + 1);
      }}
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-card px-3 py-2 text-xs">
        <div className="flex items-center gap-1.5">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            disabled={activePage <= 1}
            onClick={() => onPageChange(activePage - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          </Button>
          <span className="min-w-[82px] text-center font-medium">
            Page {activePage} {numPages > 0 ? `/ ${numPages}` : ""}
          </span>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            disabled={numPages === 0 || activePage >= numPages}
            onClick={() => onPageChange(activePage + 1)}
            aria-label="Next page"
          >
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            disabled={scale <= 0.7}
            onClick={() => setScale((s) => Math.max(0.7, Number((s - 0.15).toFixed(2))))}
            aria-label="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
          <span className="w-12 text-center font-mono text-[11px]">
            {Math.round(scale * 100)}%
          </span>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            disabled={scale >= 2.0}
            onClick={() => setScale((s) => Math.min(2.0, Number((s + 0.15).toFixed(2))))}
            aria-label="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
          <a
            href={fileUrl}
            target="_blank"
            rel="noreferrer"
            className="ml-1 inline-flex h-7 items-center rounded-md border px-2 text-[11px] hover:bg-accent"
            aria-label="Open PDF in new tab"
          >
            <ExternalLink className="mr-1 h-3 w-3" aria-hidden="true" />
            Raw
          </a>
        </div>
      </div>

      {isLowConfPage && (
        <div
          role="alert"
          className="flex items-center gap-2 border-b border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-900 dark:text-amber-200"
        >
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Low OCR confidence on page {activePage}. Verify numbers and names against the scan.</span>
        </div>
      )}

      {/* Scrollable canvas area */}
      <div ref={containerRef} className="flex-1 overflow-auto p-4">
        {loading && (
          <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin text-primary" aria-hidden="true" />
            Rendering document...
          </div>
        )}

        {error && (
          <div className="mx-auto max-w-xl space-y-3 rounded-md border bg-card p-5 text-sm">
            <p className="font-medium text-amber-700 dark:text-amber-300">
              Interactive PDF preview unavailable ({error}).
            </p>
            {fallbackText ? (
              <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded border bg-muted/40 p-3 font-sans text-xs leading-relaxed">
                {fallbackText}
              </pre>
            ) : (
              <a href={fileUrl} target="_blank" rel="noreferrer" className="text-primary underline">
                Download or open the signed file directly
              </a>
            )}
          </div>
        )}

        {!loading && !error && (
          <div className="mx-auto flex justify-center">
            <div
              className="relative shadow-md ring-1 ring-border"
              style={{
                width: canvasDims.width || "auto",
                height: canvasDims.height || "auto",
              }}
            >
              <canvas ref={canvasRef} className="block bg-white" />

              {/* Normalized bounding-box highlights */}
              {pageHighlights.map((box, idx) => (
                <div
                  key={`${box.page}-${idx}-${box.y0}`}
                  ref={idx === 0 ? highlightRef : undefined}
                  title={box.label || "Selected passage"}
                  aria-label={box.label || "Highlighted passage"}
                  className="pointer-events-none absolute rounded-sm border-2 border-blue-500 bg-yellow-300/35 ring-2 ring-blue-400/40 transition-all"
                  style={{
                    left: `${box.x0 * 100}%`,
                    top: `${box.y0 * 100}%`,
                    width: `${Math.max(0.02, box.x1 - box.x0) * 100}%`,
                    height: `${Math.max(0.015, box.y1 - box.y0) * 100}%`,
                  }}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
