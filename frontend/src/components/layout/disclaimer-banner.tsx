import { Info } from "lucide-react";

export function DisclaimerBanner() {
  return (
    <div
      role="note"
      aria-label="Legal disclaimer"
      className="flex items-center gap-2 rounded-md border border-blue-500/20 bg-blue-500/5 px-3 py-2 text-xs text-slate-700 dark:text-slate-300"
    >
      <Info className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
      <span>
        Informational only, not legal advice. Consult a qualified lawyer for important decisions.
      </span>
    </div>
  );
}
