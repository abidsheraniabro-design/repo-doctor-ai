import { FileSearch, Fingerprint, Gauge, ShieldCheck, Waypoints } from "lucide-react";

const steps = [
  { icon: Waypoints, label: "Fetch and unpack", hint: "Isolated workspace, no execution" },
  { icon: FileSearch, label: "Inspect repository", hint: "Files, languages, manifests" },
  { icon: ShieldCheck, label: "Run analyzers", hint: "Security, quality, dependencies, docs, tests, CI" },
  { icon: Gauge, label: "Score and redact", hint: "Transparent weights, secret-safe report" },
];

export function ScanLoading() {
  return (
    <section className="mx-auto max-w-5xl px-4 py-20 sm:px-6 lg:px-8">
      <div className="rounded-3xl border border-white/[.08] bg-white/[.02] p-6 sm:p-10">
        <div className="flex items-center gap-3">
          <span className="relative grid h-11 w-11 place-items-center rounded-xl border border-mint/25 bg-mint/[.07] text-mint">
            <Fingerprint size={21} />
            <span className="absolute inset-0 animate-ping rounded-xl border border-mint/20" />
          </span>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-100">Analyzing repository</h1>
            <p className="mt-1 text-xs text-slate-500">
              This can take 5–40 seconds. Network lookups for advisories and package versions are
              bounded and may be skipped.
            </p>
          </div>
        </div>
        <div className="mt-8 h-1.5 overflow-hidden rounded-full bg-white/[.06]" role="progressbar" aria-label="Scan in progress">
          <div className="h-full w-1/3 animate-scan rounded-full bg-gradient-to-r from-mint/20 via-mint to-mint/30" />
        </div>
        <div className="mt-7 grid gap-3 sm:grid-cols-2">
          {steps.map((step, index) => (
            <div
              key={step.label}
              className="flex items-start gap-3 rounded-xl border border-white/[.06] bg-black/10 p-4"
              style={{ opacity: 0.55 + index * 0.1 }}
            >
              <step.icon size={17} className="mt-0.5 text-mint" />
              <div>
                <div className="text-xs font-semibold text-slate-200">{step.label}</div>
                <div className="mt-0.5 text-[10px] text-slate-600">{step.hint}</div>
              </div>
            </div>
          ))}
        </div>
        <p className="mt-6 text-[10px] leading-relaxed text-slate-600">
          Repo Doctor never executes repository code or install scripts. The archive is deleted
          from the temporary workspace when analysis finishes.
        </p>
      </div>
    </section>
  );
}
