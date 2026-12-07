import {
  ArrowRight,
  Braces,
  CheckCircle2,
  FileArchive,
  GitBranch,
  Github,
  KeyRound,
  Loader2,
  LockKeyhole,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  Workflow,
} from "lucide-react";
import { useRef, useState, type DragEvent, type FormEvent } from "react";
import type { AppConfig, RecentScan } from "../types";

const coverItems = [
  {
    icon: ShieldCheck,
    title: "Security",
    body: "Committed credentials, dangerous execution patterns, unsafe deserialization and TLS mistakes — with secret values redacted.",
    tone: "#fb7185",
  },
  {
    icon: Braces,
    title: "Code quality",
    body: "Python AST complexity, oversized functions, mutable defaults, unused imports, debug statements and duplicated blocks.",
    tone: "#60a5fa",
  },
  {
    icon: Workflow,
    title: "Dependencies & CI",
    body: "OSV advisories, outdated packages, unused packages, workflow gaps, Dependabot and container hygiene.",
    tone: "#38bdf8",
  },
  {
    icon: Sparkles,
    title: "Docs & tests",
    body: "README structure, install and usage commands, license, test ratio, coverage config and whether CI runs the tests.",
    tone: "#5eead4",
  },
];

export function Landing({
  config,
  busy,
  error,
  recent,
  onScanUrl,
  onScanUpload,
  onOpenRecent,
  onDismissError,
}: {
  config: AppConfig | null;
  busy: boolean;
  error: string;
  recent: RecentScan[];
  onScanUrl: (url: string, branch: string) => Promise<void>;
  onScanUpload: (file: File) => Promise<void>;
  onOpenRecent: (id: string) => void;
  onDismissError: () => void;
}) {
  const [mode, setMode] = useState<"url" | "upload">("url");
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [showBranch, setShowBranch] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const limitMb = config?.limits.max_upload_mb ?? 50;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setLocalError("");
    if (mode === "url") {
      const value = url.trim();
      if (!value) {
        setLocalError("Paste a public GitHub repository URL.");
        return;
      }
      if (!/^(https?:\/\/)?(www\.)?github\.com\/[^/\s]+\/[^/\s]+/i.test(value)) {
        setLocalError("Use a public URL like github.com/owner/repository.");
        return;
      }
      await onScanUrl(value, branch.trim());
      return;
    }
    if (!file) {
      setLocalError("Choose a .zip archive first.");
      return;
    }
    if (!file.name.toLowerCase().endsWith(".zip")) {
      setLocalError("Only .zip archives are supported.");
      return;
    }
    if (file.size > limitMb * 1024 * 1024) {
      setLocalError(`That archive is larger than the ${limitMb} MB limit.`);
      return;
    }
    await onScanUpload(file);
  }

  function pickFile(next: File | null) {
    setLocalError("");
    setFile(next);
  }

  function onDrop(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault();
    setDragging(false);
    const next = event.dataTransfer.files?.[0] ?? null;
    if (next) pickFile(next);
  }

  const shownError = localError || error;

  return (
    <>
      <section className="relative mx-auto max-w-7xl px-4 pb-10 pt-14 sm:px-6 sm:pt-20 lg:px-8">
        <div className="grid items-center gap-12 lg:grid-cols-[1.08fr_.92fr]">
          <div className="animate-rise">
            <div className="inline-flex items-center gap-2 rounded-full border border-mint/20 bg-mint/[.06] px-3 py-1 text-[11px] font-medium text-mint">
              <span className="relative flex h-1.5 w-1.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-mint opacity-60" />
                <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-mint" />
              </span>
              Real static analysis · zero code execution
            </div>
            <h1 className="mt-6 max-w-3xl text-[clamp(2.4rem,6vw,4.65rem)] font-extrabold leading-[.98] tracking-[-.055em] text-slate-50">
              Find what is{" "}
              <span className="bg-gradient-to-r from-mint via-emerald-300 to-lime bg-clip-text text-transparent">
                actually wrong
              </span>{" "}
              with your repository.
            </h1>
            <p className="mt-6 max-w-xl text-base leading-relaxed text-slate-400 sm:text-lg">
              Repo Doctor AI inspects a public GitHub repository or a ZIP upload, then scores
              security, quality, dependencies, documentation, tests and CI. Every number comes
              from a real check — never a demo score.
            </p>
            <div className="mt-8 flex flex-wrap gap-x-6 gap-y-3 text-xs text-slate-500">
              <span className="inline-flex items-center gap-2">
                <CheckCircle2 size={14} className="text-mint" /> Actionable findings
              </span>
              <span className="inline-flex items-center gap-2">
                <CheckCircle2 size={14} className="text-mint" /> Secrets redacted
              </span>
              <span className="inline-flex items-center gap-2">
                <CheckCircle2 size={14} className="text-mint" /> Works without an AI key
              </span>
            </div>
          </div>

          <div className="relative animate-rise [animation-delay:80ms]" id="scan">
            <div className="pointer-events-none absolute -inset-6 rounded-[2rem] bg-mint/[.035] blur-2xl" />
            <form
              onSubmit={submit}
              className="relative rounded-3xl border border-white/[.09] bg-[#0a101d]/90 p-5 shadow-card backdrop-blur sm:p-6"
            >
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold tracking-tight text-slate-100">Scan a repository</h2>
                  <p className="mt-1 text-[11px] text-slate-500">
                    Public GitHub URL or a ZIP you own.
                  </p>
                </div>
                <span className="rounded-lg border border-white/[.07] bg-white/[.03] px-2 py-1 text-[10px] uppercase tracking-[.12em] text-slate-500">
                  {limitMb} MB max
                </span>
              </div>

              <div className="mt-5 grid grid-cols-2 gap-1 rounded-xl border border-white/[.06] bg-black/20 p-1" role="tablist" aria-label="Repository source">
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === "url"}
                  onClick={() => setMode("url")}
                  className={`flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                    mode === "url" ? "bg-white/[.08] text-slate-100 shadow-sm" : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  <Github size={14} /> GitHub URL
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === "upload"}
                  onClick={() => setMode("upload")}
                  className={`flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                    mode === "upload" ? "bg-white/[.08] text-slate-100 shadow-sm" : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  <FileArchive size={14} /> ZIP upload
                </button>
              </div>

              {mode === "url" ? (
                <div className="mt-4 space-y-3">
                  <label className="sr-only" htmlFor="repo-url">GitHub repository URL</label>
                  <div className="relative">
                    <Github size={17} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-600" />
                    <input
                      id="repo-url"
                      value={url}
                      onChange={(event) => {
                        setUrl(event.target.value);
                        setLocalError("");
                      }}
                      placeholder="github.com/owner/repository"
                      autoComplete="url"
                      spellCheck={false}
                      className="input pl-10"
                      disabled={busy}
                    />
                  </div>
                  {showBranch ? (
                    <div className="relative animate-rise">
                      <GitBranch size={16} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-600" />
                      <input
                        value={branch}
                        onChange={(event) => {
                          setBranch(event.target.value);
                          setLocalError("");
                        }}
                        placeholder="Branch (default branch if empty)"
                        spellCheck={false}
                        className="input pl-10"
                        disabled={busy}
                        aria-label="Branch"
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="inline-flex items-center gap-1.5 text-[11px] text-slate-500 transition hover:text-slate-300"
                      onClick={() => setShowBranch(true)}
                    >
                      <GitBranch size={12} /> Analyze a specific branch
                    </button>
                  )}
                </div>
              ) : (
                <div className="mt-4">
                  <input
                    ref={inputRef}
                    type="file"
                    accept=".zip,application/zip"
                    className="sr-only"
                    onChange={(event) => pickFile(event.target.files?.[0] ?? null)}
                    aria-label="Repository ZIP archive"
                  />
                  <button
                    type="button"
                    onClick={() => inputRef.current?.click()}
                    onDragOver={(event) => {
                      event.preventDefault();
                      setDragging(true);
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={onDrop}
                    className={`flex w-full flex-col items-center justify-center rounded-2xl border border-dashed px-4 py-9 text-center transition ${
                      dragging
                        ? "border-mint/60 bg-mint/[.06]"
                        : file
                          ? "border-mint/25 bg-mint/[.03]"
                          : "border-white/[.12] bg-white/[.02] hover:border-white/25 hover:bg-white/[.035]"
                    }`}
                  >
                    {file ? (
                      <>
                        <FileArchive size={26} className="text-mint" />
                        <span className="mt-3 max-w-full truncate text-xs font-medium text-slate-200">{file.name}</span>
                        <span className="mt-1 text-[10px] text-slate-500">
                          {(file.size / 1024 / 1024).toFixed(2)} MB · click to replace
                        </span>
                      </>
                    ) : (
                      <>
                        <UploadCloud size={27} className="text-slate-500" />
                        <span className="mt-3 text-xs font-medium text-slate-300">Drop a .zip here or browse</span>
                        <span className="mt-1 text-[10px] text-slate-600">
                          node_modules, build output and .git are skipped
                        </span>
                      </>
                    )}
                  </button>
                </div>
              )}

              {shownError && (
                <div className="mt-4 flex items-start justify-between gap-3 rounded-xl border border-coral/25 bg-coral/[.07] px-3 py-2.5 text-xs text-rose-200" role="alert">
                  <span>{shownError}</span>
                  <button
                    type="button"
                    onClick={() => {
                      setLocalError("");
                      onDismissError();
                    }}
                    className="text-rose-300/70 hover:text-rose-200"
                    aria-label="Dismiss error"
                  >
                    ×
                  </button>
                </div>
              )}

              <button type="submit" className="btn-primary mt-5 w-full py-3 text-sm" disabled={busy}>
                {busy ? <Loader2 size={16} className="animate-spin" /> : <ScanSearch size={16} />}
                {busy ? "Scanning repository…" : "Run health scan"}
                {!busy && <ArrowRight size={15} className="ml-auto" />}
              </button>

              <p className="mt-3 flex items-start gap-2 text-[10px] leading-relaxed text-slate-600">
                <LockKeyhole size={12} className="mt-0.5 shrink-0" />
                Archives are unpacked into an isolated temporary workspace and deleted after the
                scan. Code is analyzed, never executed. Package names and versions may be sent to
                OSV, PyPI and npm.
              </p>
            </form>
          </div>
        </div>
      </section>

      {recent.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-white/[.06] bg-white/[.02] px-4 py-3">
            <span className="mr-1 text-[10px] uppercase tracking-[.16em] text-slate-600">Recent scans</span>
            {recent.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onOpenRecent(item.id)}
                className="inline-flex items-center gap-2 rounded-lg border border-white/[.07] px-2.5 py-1.5 text-[11px] text-slate-400 transition hover:border-white/20 hover:text-slate-200"
              >
                <span className="font-semibold text-slate-200">{item.name}</span>
                <span className="tabular-nums" style={{ color: item.overall >= 80 ? "#a3e635" : item.overall >= 60 ? "#fbbf24" : "#fb7185" }}>
                  {item.overall}
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      <section id="how-it-works" className="mx-auto max-w-7xl scroll-mt-24 px-4 py-20 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-mint">What gets checked</p>
          <h2 className="mt-3 text-3xl font-extrabold tracking-[-.04em] text-slate-100 sm:text-4xl">
            Seven analyzers. One honest score.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-slate-500">
            Each category is scored from detected facts, then weighted into the overall health
            score. The report always shows the weight, the evidence and whether a finding is
            confirmed or potential.
          </p>
        </div>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {coverItems.map((item, index) => (
            <article
              key={item.title}
              className="animate-rise rounded-2xl border border-white/[.07] bg-white/[.02] p-5 transition hover:border-white/[.14] hover:bg-white/[.035]"
              style={{ animationDelay: `${index * 60}ms` }}
            >
              <span
                className="grid h-10 w-10 place-items-center rounded-xl border"
                style={{ color: item.tone, borderColor: `${item.tone}33`, background: `${item.tone}0d` }}
              >
                <item.icon size={19} strokeWidth={1.7} />
              </span>
              <h3 className="mt-4 text-sm font-bold text-slate-200">{item.title}</h3>
              <p className="mt-2 text-xs leading-relaxed text-slate-500">{item.body}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="trust" className="mx-auto max-w-7xl scroll-mt-24 px-4 pb-6 sm:px-6 lg:px-8">
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="rounded-2xl border border-white/[.07] bg-gradient-to-br from-mint/[.08] to-transparent p-6 lg:col-span-1">
            <ShieldCheck size={22} className="text-mint" />
            <h2 className="mt-4 text-lg font-bold tracking-tight text-slate-100">Trust is a feature.</h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-400">
              No repository code runs. Untrusted archives are limited, path-checked and removed.
              Credential-shaped values are replaced with a fingerprint before a report is stored.
            </p>
          </div>
          <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-6">
            <KeyRound size={22} className="text-sky" />
            <h2 className="mt-4 text-lg font-bold tracking-tight text-slate-100">AI is optional.</h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              Static rules produce safe fix drafts without any key. If a provider is configured,
              redacted snippets are sent only after the person running the scan gives explicit consent.
            </p>
          </div>
          <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-6">
            <Github size={22} className="text-slate-300" />
            <h2 className="mt-4 text-lg font-bold tracking-tight text-slate-100">Writes need permission.</h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              Issue drafts are always available. Creating one requires a server-side token, writes
              enabled on the server, and a confirmed action in the UI. Pull requests stay drafts.
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
