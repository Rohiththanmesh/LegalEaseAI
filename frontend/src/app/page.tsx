import Link from "next/link";
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  FileSearch,
  Lock,
  ScanText,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const STEPS = [
  {
    step: "01",
    title: "Upload digital or scanned contracts",
    description:
      "Drag and drop PDFs, scanned PDFs, DOCX, TXT, or images. LegalEaseAI detects text automatically and runs OCR with per-page confidence warnings when needed.",
    icon: UploadCloud,
  },
  {
    step: "02",
    title: "Review clauses, risks & deadlines",
    description:
      "Every clause is tagged, cross-referenced, and rewritten at an 8th-grade reading level alongside original wording, risk flags, and computed due dates.",
    icon: Sparkles,
  },
  {
    step: "03",
    title: "Ask questions backed by proof",
    description:
      "Hybrid search finds the exact clauses and our verifier checks every quote, number, date, and party name verbatim before showing inline PDF citations.",
    icon: FileSearch,
  },
];

const FEATURES = [
  {
    icon: ScanText,
    title: "Multi-Format Parsing & OCR",
    desc: "PyMuPDF, pdfplumber, python-docx, and pluggable OCR (Tesseract/OCRmyPDF default, Azure DI, AWS Textract).",
  },
  {
    icon: Sparkles,
    title: "14-Tag Clause Classification",
    desc: "Parties, Term, Payment, Termination, Renewal, Liability, Indemnity, Confidentiality, IP, Governing Law, and more.",
  },
  {
    icon: ShieldCheck,
    title: "Anti-Hallucination Verifier",
    desc: "Strict JSON claims verified verbatim against retrieved text. Unverified claims are dropped and unanswerable questions return 'not found'.",
  },
  {
    icon: CalendarClock,
    title: "Deadlines & Reminders",
    desc: "Relative date math shown step by step (e.g., 30 days after signing), calendar & list views, email alerts, and .ics export.",
  },
  {
    icon: FileSearch,
    title: "Side-by-Side PDF Workspace",
    desc: "Three-panel view with clause outline, PDF.js canvas highlights, Summary/Clauses/Chat/Deadlines tabs, and PDF summary export.",
  },
  {
    icon: Lock,
    title: "Reversible PII Redaction",
    desc: "Optionally mask emails, phones, SSN/tax IDs, cards, and account numbers before any contract text leaves to the LLM.",
  },
];

const FAQS = [
  {
    q: "Is LegalEaseAI a substitute for a lawyer?",
    a: "No. LegalEaseAI provides informational plain-language summaries and citation-backed answers only. Always consult a qualified lawyer for important legal decisions.",
  },
  {
    q: "How does LegalEaseAI prevent AI hallucinations?",
    a: "Answers are restricted strictly to retrieved contract clauses using structured JSON output. A deterministic verifier checks that every quote appears verbatim and that all numbers, dates, and party names exist in the source chunk. Unsupported claims are dropped, and if the document does not contain the answer, the app replies 'I couldn't find this in your document'.",
  },
  {
    q: "Can I upload scanned PDFs or phone photos of agreements?",
    a: "Yes. Pages without extractable digital text are automatically processed with OCR (Tesseract/OCRmyPDF by default, with pluggable Azure Document Intelligence or AWS Textract adapters). Low-confidence pages are clearly flagged.",
  },
  {
    q: "Are my documents private and encrypted?",
    a: "Yes. Files are encrypted at rest with AES-256-GCM envelope encryption (unique per-file key), strictly isolated per user account, accessed via short-lived signed URLs, and never used to train AI models. You can permanently delete any document or your entire account at any time.",
  },
  {
    q: "Which AI providers are supported?",
    a: "Gemini is configured as the default LLM and embedding provider, with OpenAI, Anthropic, and local sentence-transformers fallbacks selectable via environment variables.",
  },
];

export default function HomePage() {
  return (
    <div className="flex flex-col">
      {/* Hero */}
      <section className="border-b bg-gradient-to-b from-blue-500/5 via-background to-background">
        <div className="mx-auto grid max-w-7xl items-center gap-10 px-4 py-16 sm:px-6 lg:grid-cols-2 lg:py-24">
          <div>
            <Badge className="mb-4" variant="default">
              Grounded Contract Intelligence
            </Badge>
            <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
              Understand any contract without the guesswork.
            </h1>
            <p className="mt-4 max-w-xl text-lg text-muted-foreground">
              Upload digital or scanned legal agreements. LegalEaseAI simplifies complex clauses, tracks obligations and deadlines, and backs every answer with verified inline citations to your document.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/register">
                <Button size="lg">
                  Get started free
                  <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                </Button>
              </Link>
              <Link href="/login">
                <Button size="lg" variant="outline">
                  Sign in
                </Button>
              </Link>
            </div>
            <p className="mt-4 text-xs text-muted-foreground">
              Informational only, not legal advice. Your documents are never used for model training.
            </p>
          </div>

          {/* Illustrative preview card */}
          <Card className="border-primary/20 shadow-lg">
            <CardHeader className="border-b bg-muted/30 pb-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold">sample_saas_msa.pdf &middot; Q&amp;A Preview</span>
                <Badge variant="success">Verified 92%</Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 pt-4 text-sm">
              <div className="ml-8 rounded-lg bg-primary px-3 py-2 text-xs text-primary-foreground">
                How much notice do I need to stop auto-renewal?
              </div>
              <div className="space-y-2 rounded-lg border bg-card p-3 text-xs">
                <p className="leading-relaxed">
                  You must give written notice at least <strong>60 days</strong> before the current term ends, or the agreement automatically renews for another 12 months{" "}
                  <span className="rounded bg-primary/15 px-1.5 py-0.5 font-semibold text-primary">
                    [1]
                  </span>
                  .
                </p>
                <div className="rounded border bg-muted/40 p-2 text-[11px] italic text-muted-foreground">
                  &ldquo;This Agreement automatically renews for successive 12-month terms unless either party provides written notice at least 60 days prior to expiration.&rdquo; — Page 2, Clause 3.2
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="outline">
                    <CheckCircle2 className="mr-1 h-3 w-3 text-emerald-600" aria-hidden="true" />
                    Verbatim quote matched
                  </Badge>
                  <Badge variant="warning">Medium risk: auto-renewal</Badge>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </section>

      {/* How it works */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6" id="how-it-works">
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="text-3xl font-bold tracking-tight">How it works</h2>
          <p className="mt-2 text-muted-foreground">
            Three straightforward steps from dense legal PDF to plain-English clarity.
          </p>
        </div>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <Card key={item.step}>
                <CardHeader>
                  <div className="mb-2 flex items-center justify-between">
                    <Icon className="h-6 w-6 text-primary" aria-hidden="true" />
                    <span className="font-mono text-xs font-semibold text-muted-foreground">
                      STEP {item.step}
                    </span>
                  </div>
                  <CardTitle>{item.title}</CardTitle>
                  <CardDescription>{item.description}</CardDescription>
                </CardHeader>
              </Card>
            );
          })}
        </div>
      </section>

      {/* Features */}
      <section className="border-y bg-muted/25">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6" id="features">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-3xl font-bold tracking-tight">Built for clarity and accuracy</h2>
            <p className="mt-2 text-muted-foreground">
              Every feature is designed to keep answers anchored to your exact agreement.
            </p>
          </div>
          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => {
              const Icon = f.icon;
              return (
                <Card key={f.title}>
                  <CardHeader>
                    <Icon className="mb-2 h-5 w-5 text-primary" aria-hidden="true" />
                    <CardTitle className="text-base">{f.title}</CardTitle>
                    <CardDescription>{f.desc}</CardDescription>
                  </CardHeader>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* Security & Privacy */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6" id="security">
        <div className="grid items-center gap-8 rounded-xl border bg-card p-8 lg:grid-cols-2">
          <div>
            <Badge variant="secondary" className="mb-3">
              Security &amp; Privacy
            </Badge>
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Your contracts stay strictly yours.
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
              Legal documents carry sensitive names, amounts, and obligations. LegalEaseAI encrypts every uploaded file at rest and isolates every query, chunk, and chat session per user account.
            </p>
          </div>
          <ul className="grid gap-3 text-sm sm:grid-cols-2">
            {[
              "AES-256-GCM envelope encryption",
              "Per-user database & S3 isolation",
              "Short-lived signed preview URLs",
              "Magic-byte check + opt-in ClamAV",
              "Reversible PII redaction option",
              "Instant deletion of all derived data",
              "Zero model training on user docs",
              "Full query & verification audit logs",
            ].map((point) => (
              <li key={point} className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* FAQ */}
      <section className="border-t bg-muted/20">
        <div className="mx-auto max-w-3xl px-4 py-16 sm:px-6" id="faq">
          <h2 className="mb-8 text-center text-3xl font-bold tracking-tight">
            Frequently asked questions
          </h2>
          <div className="space-y-3">
            {FAQS.map((item) => (
              <details
                key={item.q}
                className="group rounded-lg border bg-card px-5 py-3.5 text-sm open:shadow-sm"
              >
                <summary className="cursor-pointer list-none font-semibold text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  {item.q}
                </summary>
                <p className="mt-2.5 leading-relaxed text-muted-foreground">{item.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="border-t">
        <div className="mx-auto max-w-4xl px-4 py-16 text-center sm:px-6">
          <h2 className="text-3xl font-bold tracking-tight">
            Ready to review your next agreement?
          </h2>
          <p className="mt-3 text-muted-foreground">
            Create an account and upload a PDF, scan, DOCX, or TXT contract in seconds.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <Link href="/register">
              <Button size="lg">
                Create free account
                <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t bg-card py-6 text-center text-xs text-muted-foreground">
        <div className="mx-auto max-w-7xl space-y-1 px-4 sm:px-6">
          <p className="font-medium text-foreground">LegalEaseAI</p>
          <p>
            Informational only, not legal advice. Consult a qualified lawyer for important decisions.
          </p>
        </div>
      </footer>
    </div>
  );
}
