import {
  ArrowUpRight,
  BookOpen,
  Check,
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  FileText,
  GitBranch,
  Github,
  Info,
  KeyRound,
  Lightbulb,
  ListFilter,
  Loader2,
  RefreshCw,
  Rocket,
  Search,
  Share2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Wand2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  createGitHubIssue,
  fetchBadge,
  fetchExplanation,
  fetchFixes,
  fetchGitHubDraft,
  fetchPullRequestDraft,
  reportDownloadUrl,
  badgeUrl,
} from "../api";
import type {
  AIFix,
  AppConfig,
  BadgeInfo,
  FixResponse,
  GitHubDraft,
  Issue,
  ScanReport,
  Severity,
} from "../types";
import { SEVERITIES, severityRank } from "../types";
import {
  CategoryCard,
  CodeBlock,
  ConfidencePill,
  CopyButton,
  EmptyState,
  Metric,
  RadarPanel,
  ScoreGauge,
  SeverityPill,
  Spinner,
  scoreColor,
  severityTone,
} from "./ui";

type Tab = "overview" | "findings" | "readme" | "fixes" | "share";

const tabs: { key: Tab; label: string; icon: typeof ClipboardList }[] = [
  { key: "overview", label: "Overview", icon: ClipboardList },
  { key: "findings", label: "Findings", icon: ShieldAlert },
  { key: "readme", label: "README", icon: BookOpen },
  { key: "fixes", label: "Fixes", icon: Wand2 },
  { key: "share", label: "Share & GitHub", icon: Share2 },
];

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function duration(ms: number): string {
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

function sourceLabel(report: ScanReport): string {
  if (report.repo.url) return "GitHub";
  if (report.repo.source === "upload") return "ZIP upload";
  return "Local folder";
}

function countBySeverity(issues: Issue[]): Record<Severity, number> {
  const counts: Record<Severity, number> = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
  for (const issue of issues) counts[issue.severity] += 1;
  return counts;
}

function downloadText(name: string, text: string, type = "text/plain;charset=utf-8"): void {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function combinedPatch(fixes: AIFix[]): string {
  return fixes
    .map((fix) => fix.patch.trim())
    .filter((patch) => patch.startsWith("diff --git") || patch.startsWith("---"))
    .join("\n\n")
    .concat("\n");
}

export function ReportView({
  report,
  config,
  onNewScan,
  onRefresh,
}: {
  report: ScanReport;
  config: AppConfig | null;
  onNewScan: () => void;
  onRefresh: () => void;
}) {
  const [tab, setTab] = useState<Tab>("overview");
  const [selected, setSelected] = useState<Issue | null>(null);
  const counts = useMemo(() => countBySeverity(report.issues), [report.issues]);
  const isGitHub = Boolean(report.repo.url && /github\.com/i.test(report.repo.url));
  const hasErrors = Object.keys(report.analysis_flags?.errors ?? {}).length > 0;

  useEffect(() => {
    setTab("overview");
    setSelected(null);
  }, [report.id]);

  return (
    <>
      <section className="mx-auto max-w-7xl px-4 pt-7 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[11px] text-slate-600">
          <button type="button" onClick={onNewScan} className="inline-flex items-center gap-1.5 text-slate-400 hover:text-slate-200">
            <Search size={12} /> All scans
          </button>
          <span className="text-slate-700">/</span>
          <span>{sourceLabel(report)}</span>
          <span className="text-slate-700">/</span>
          <span className="text-slate-400">{report.repo.full_name}</span>
          <button
            type="button"
            onClick={onRefresh}
            className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-white/[.07] px-2.5 py-1.5 text-slate-400 transition hover:border-white/20 hover:text-slate-200"
          >
            <RefreshCw size={12} /> Refresh report
          </button>
        </div>

        <div className="mt-4 overflow-hidden rounded-3xl border border-white/[.08] bg-[#0a101d]/80 shadow-card">
          <div className="relative grid gap-7 p-5 sm:p-7 lg:grid-cols-[230px_1fr] lg:items-center lg:p-8">
            <div className="pointer-events-none absolute -left-24 -top-32 h-72 w-72 rounded-full bg-mint/[.06] blur-3xl" />
            <div className="relative flex justify-center lg:justify-start">
              <ScoreGauge score={report.overall} grade={report.grade} label="Repository health" />
            </div>
            <div className="relative min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-white/[.08] bg-white/[.03] px-2.5 py-1 text-[10px] font-medium text-slate-400">
                  <FileText size={11} /> {sourceLabel(report)}
                </span>
                {report.repo.branch && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-white/[.08] bg-white/[.03] px-2.5 py-1 text-[10px] font-medium text-slate-400">
                    <GitBranch size={11} /> {report.repo.branch}
                  </span>
                )}
                {report.metrics.offline && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-amber/20 bg-amber/[.06] px-2.5 py-1 text-[10px] font-medium text-amber">
                    Offline mode
                  </span>
                )}
                {hasErrors && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-amber/20 bg-amber/[.06] px-2.5 py-1 text-[10px] font-medium text-amber">
                    Partial report
                  </span>
                )}
              </div>
              <h1 className="mt-3 break-words text-2xl font-extrabold tracking-[-.035em] text-slate-50 sm:text-3xl">
                {report.repo.full_name}
              </h1>
              {report.repo.description && (
                <p className="mt-1 max-w-3xl text-sm text-slate-400">{report.repo.description}</p>
              )}
              <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                <span style={{ color: scoreColor(report.overall) }} className="font-semibold">
                  {report.verdict}
                </span>
                <span className="text-slate-700">·</span>
                <span>{formatDate(report.created_at)}</span>
                {report.repo.url && (
                  <>
                    <span className="text-slate-700">·</span>
                    <a href={report.repo.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-mint hover:text-emerald-300">
                      View repository <ExternalLink size={10} />
                    </a>
                  </>
                )}
              </p>

              <div className="mt-6 grid grid-cols-2 gap-x-5 gap-y-4 border-t border-white/[.06] pt-5 sm:grid-cols-4 lg:grid-cols-6">
                <Metric label="Files" value={report.metrics.files_scanned.toLocaleString()} />
                <Metric label="Source" value={report.metrics.source_files.toLocaleString()} />
                <Metric label="Lines" value={report.metrics.total_lines.toLocaleString()} />
                <Metric label="Findings" value={report.issues.length.toLocaleString()} hint={`${counts.critical} critical`} />
                <Metric label="Packages" value={report.metrics.packages.toLocaleString()} hint={`${report.metrics.vulnerabilities} advisories`} />
                <Metric label="Duration" value={duration(report.metrics.duration_ms)} hint={`${report.metrics.frameworks.slice(0, 2).join(", ") || "static scan"}`} />
              </div>
            </div>
          </div>

          <div className="flex gap-1 overflow-x-auto border-t border-white/[.06] px-3 py-2 sm:px-5" role="tablist" aria-label="Report sections">
            {tabs.map((item) => {
              const active = tab === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setTab(item.key)}
                  className={`inline-flex shrink-0 items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold transition ${
                    active
                      ? "bg-white/[.07] text-slate-100"
                      : "text-slate-500 hover:bg-white/[.03] hover:text-slate-300"
                  }`}
                >
                  <item.icon size={14} className={active ? "text-mint" : ""} />
                  {item.label}
                  {item.key === "findings" && (
                    <span className="rounded-full bg-white/[.07] px-1.5 py-0.5 text-[9px] tabular-nums text-slate-400">
                      {report.issues.length}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {tab === "overview" && (
          <Overview report={report} onOpenIssue={setSelected} onShowFindings={() => setTab("findings")} />
        )}
        {tab === "findings" && <Findings report={report} onOpenIssue={setSelected} />}
        {tab === "readme" && <ReadmePanel report={report} />}
        {tab === "fixes" && <FixesPanel report={report} config={config} />}
        {tab === "share" && <SharePanel report={report} config={config} isGitHub={isGitHub} />}
      </section>

      {selected && (
        <IssueDrawer
          report={report}
          issue={selected}
          onClose={() => setSelected(null)}
        />
      )}
    </>
  );
}

function Overview({
  report,
  onOpenIssue,
  onShowFindings,
}: {
  report: ScanReport;
  onOpenIssue: (issue: Issue) => void;
  onShowFindings: () => void;
}) {
  const priorities = useMemo(
    () => [...report.issues]
      .filter((issue) => issue.severity !== "info")
      .sort((a, b) => severityRank[a.severity] - severityRank[b.severity])
      .slice(0, 5),
    [report.issues],
  );
  const languages = Object.entries(report.metrics.languages).slice(0, 5);
  const errorEntries = Object.entries(report.analysis_flags?.errors ?? {});

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
      <div className="space-y-5">
        <div className="grid gap-5 xl:grid-cols-[1fr_1.2fr]">
          <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-4">
            <div className="flex items-center justify-between px-1">
              <h2 className="text-sm font-bold text-slate-200">Score shape</h2>
              <span className="text-[10px] uppercase tracking-wider text-slate-600">weighted</span>
            </div>
            <RadarPanel categories={report.categories} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {report.categories.map((category) => (
              <CategoryCard key={category.key} category={category} compact />
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-white/[.07] bg-white/[.02]">
          <div className="flex items-center justify-between border-b border-white/[.06] px-5 py-3.5">
            <h2 className="text-sm font-bold text-slate-200">Top priorities</h2>
            <button type="button" onClick={onShowFindings} className="inline-flex items-center gap-1 text-[11px] text-mint hover:text-emerald-300">
              All findings <ArrowUpRight size={12} />
            </button>
          </div>
          {priorities.length === 0 ? (
            <div className="p-5">
              <EmptyState icon={<CheckCircle2 size={20} />} title="No priority findings">
                The enabled analyzers did not detect a high-severity issue. Review the full findings
                tab for low-priority notes and confirmations.
              </EmptyState>
            </div>
          ) : (
            <div className="divide-y divide-white/[.05]">
              {priorities.map((issue) => (
                <button
                  key={issue.id}
                  type="button"
                  onClick={() => onOpenIssue(issue)}
                  className="group flex w-full items-start gap-3 px-5 py-3.5 text-left transition hover:bg-white/[.025]"
                >
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${severityTone[issue.severity].bar}`} />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold text-slate-200 group-hover:text-white">{issue.title}</span>
                      <SeverityPill severity={issue.severity} />
                    </span>
                    {issue.file && (
                      <span className="mt-0.5 block truncate font-mono text-[10px] text-slate-600">
                        {issue.file}{issue.line ? `:${issue.line}` : ""}
                      </span>
                    )}
                  </span>
                  <ArrowUpRight size={13} className="mt-1 shrink-0 text-slate-700 group-hover:text-slate-400" />
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
          <h2 className="text-sm font-bold text-slate-200">How this score works</h2>
          <p className="mt-2 text-xs leading-relaxed text-slate-500">
            Each category is scored from its own checks, then combined with fixed weights. Security
            has the largest weight because leaked credentials and exploitable patterns matter most.
            A failed analyzer is reported as partial rather than silently ignored.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {report.categories.map((category) => (
              <span key={category.key} className="rounded-lg border border-white/[.07] px-2 py-1 text-[10px] text-slate-500">
                {category.label} <strong className="text-slate-300">{category.weight}%</strong>
              </span>
            ))}
          </div>
        </div>
      </div>

      <aside className="space-y-5">
        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
          <h2 className="text-sm font-bold text-slate-200">Scan facts</h2>
          <dl className="mt-3 space-y-2.5 text-xs">
            <Fact label="Report ID" value={<span className="font-mono text-[10px]">{report.id}</span>} />
            <Fact label="Scanner" value={report.scanner_version} />
            <Fact label="Source" value={sourceLabel(report)} />
            <Fact label="Test files" value={report.metrics.test_files.toLocaleString()} />
            <Fact label="Functions" value={report.metrics.functions.toLocaleString()} />
            <Fact label="Duplicated lines" value={report.metrics.duplicated_lines.toLocaleString()} />
            <Fact label="Bandit" value={report.analysis_flags?.bandit ? "available" : "not installed"} />
          </dl>
          {languages.length > 0 && (
            <>
              <h3 className="mt-5 text-[10px] uppercase tracking-[.14em] text-slate-600">Languages</h3>
              <div className="mt-2 space-y-2">
                {languages.map(([language, lines]) => {
                  const total = languages.reduce((sum, [, value]) => sum + value, 0) || 1;
                  return (
                    <div key={language}>
                      <div className="flex justify-between text-[10px] text-slate-500">
                        <span>{language}</span><span>{Math.round((lines / total) * 100)}%</span>
                      </div>
                      <div className="mt-1 h-1 overflow-hidden rounded-full bg-white/[.05]">
                        <div className="h-full rounded-full bg-slate-500/60" style={{ width: `${Math.max(4, (lines / total) * 100)}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
          {report.metrics.frameworks.length > 0 && (
            <>
              <h3 className="mt-5 text-[10px] uppercase tracking-[.14em] text-slate-600">Detected stack</h3>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {report.metrics.frameworks.map((framework) => (
                  <span key={framework} className="rounded-md border border-white/[.07] bg-white/[.02] px-2 py-1 text-[10px] text-slate-400">
                    {framework}
                  </span>
                ))}
              </div>
            </>
          )}
        </div>

        <div className="rounded-2xl border border-sky/15 bg-sky/[.03] p-5">
          <Info size={18} className="text-sky" />
          <h2 className="mt-3 text-sm font-bold text-slate-200">Read it as guidance</h2>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-500">
            Static analysis can produce false positives. “Confirmed” means a concrete pattern was
            located; “potential” means verify it. Rotate any real credential first, then edit code.
          </p>
          {errorEntries.length > 0 && (
            <div className="mt-3 rounded-lg border border-amber/20 bg-amber/[.04] p-3 text-[10px] text-amber">
              Partial report: {errorEntries.map(([name]) => name).join(", ")} did not complete.
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-slate-600">{label}</dt>
      <dd className="truncate text-right text-slate-400">{value}</dd>
    </div>
  );
}

function Findings({ report, onOpenIssue }: { report: ScanReport; onOpenIssue: (issue: Issue) => void }) {
  const [severity, setSeverity] = useState<Severity | "all">("all");
  const [category, setCategory] = useState("all");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(30);
  const counts = useMemo(() => countBySeverity(report.issues), [report.issues]);
  const categories = useMemo(
    () => Array.from(new Set(report.issues.map((issue) => issue.category))).sort(),
    [report.issues],
  );
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return report.issues.filter((issue) => {
      if (severity !== "all" && issue.severity !== severity) return false;
      if (category !== "all" && issue.category !== category) return false;
      if (!needle) return true;
      return [issue.title, issue.description, issue.file, issue.evidence, ...issue.tags]
        .join(" ")
        .toLowerCase()
        .includes(needle);
    });
  }, [report.issues, severity, category, query]);

  return (
    <div>
      <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-4">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSeverity("all")}
            className={`rounded-full border px-3 py-1.5 text-[11px] font-semibold transition ${
              severity === "all" ? "border-mint/40 bg-mint/[.08] text-mint" : "border-white/[.08] text-slate-500 hover:text-slate-300"
            }`}
          >
            All {report.issues.length}
          </button>
          {SEVERITIES.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setSeverity(item)}
              className={`rounded-full border px-3 py-1.5 text-[11px] font-semibold capitalize transition ${
                severity === item
                  ? severityTone[item].chip
                  : "border-white/[.08] text-slate-500 hover:text-slate-300"
              }`}
            >
              {item} {counts[item]}
            </button>
          ))}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-600" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search findings"
                className="input h-9 w-48 pl-9 text-xs"
                aria-label="Search findings"
              />
            </div>
            <label className="sr-only" htmlFor="category-filter">Filter by category</label>
            <select
              id="category-filter"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
              className="select h-9 text-xs"
            >
              <option value="all">All categories</option>
              {categories.map((item) => (
                <option key={item} value={item}>{item}</option>
              ))}
            </select>
          </div>
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between px-1 text-[11px] text-slate-600">
        <span className="inline-flex items-center gap-1.5"><ListFilter size={12} /> {filtered.length} matching finding(s)</span>
        <span>{filtered.length < report.issues.length ? `of ${report.issues.length} total` : "highest severity first"}</span>
      </div>

      {filtered.length === 0 ? (
        <div className="mt-4">
          <EmptyState icon={<Search size={20} />} title="No findings match">
            Clear the filters or search for a different term. Missing findings do not prove that the
            code is safe — static analysis is one signal.
          </EmptyState>
        </div>
      ) : (
        <div className="mt-3 space-y-2.5">
          {filtered.slice(0, limit).map((issue) => (
            <button
              key={issue.id}
              type="button"
              onClick={() => onOpenIssue(issue)}
              className="group relative flex w-full items-start gap-3 overflow-hidden rounded-2xl border border-white/[.07] bg-white/[.02] p-4 text-left transition hover:border-white/[.15] hover:bg-white/[.035] sm:gap-4 sm:p-5"
            >
              <span className={`absolute inset-y-0 left-0 w-[3px] ${severityTone[issue.severity].bar}`} />
              <span className="min-w-0 flex-1 pl-1">
                <span className="flex flex-wrap items-center gap-2">
                  <SeverityPill severity={issue.severity} />
                  <ConfidencePill confidence={issue.confidence} />
                  <span className="text-[10px] capitalize text-slate-600">{issue.category}</span>
                </span>
                <span className="mt-2 block text-sm font-semibold text-slate-200 group-hover:text-white">{issue.title}</span>
                <span className="mt-1 line-clamp-2 block text-xs leading-relaxed text-slate-500">{issue.description}</span>
                {issue.file && (
                  <span className="mt-2 block truncate font-mono text-[10px] text-slate-600">
                    {issue.file}{issue.line ? `:${issue.line}` : ""}
                  </span>
                )}
              </span>
              <ArrowUpRight size={14} className="mt-1 shrink-0 text-slate-700 group-hover:text-slate-400" />
            </button>
          ))}
          {filtered.length > limit && (
            <button type="button" className="btn-secondary w-full" onClick={() => setLimit((value) => value + 30)}>
              Show {Math.min(30, filtered.length - limit)} more
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function IssueDrawer({ report, issue, onClose }: { report: ScanReport; issue: Issue; onClose: () => void }) {
  const [explanation, setExplanation] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);

  async function explain() {
    setLoading(true);
    setError("");
    try {
      const result = await fetchExplanation(report.id, issue.id);
      setExplanation(result.explanation);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load an explanation.");
    } finally {
      setLoading(false);
    }
  }

  const command = typeof issue.meta.command === "string" ? issue.meta.command : "";

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-labelledby="issue-title">
      <button type="button" aria-label="Close finding" className="absolute inset-0 bg-black/65 backdrop-blur-sm" onClick={onClose} />
      <aside className="relative h-full w-full max-w-xl overflow-y-auto border-l border-white/[.09] bg-[#080d17] shadow-2xl animate-slide-in">
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-white/[.07] bg-[#080d17]/95 px-5 py-3 backdrop-blur">
          <span className="text-[10px] uppercase tracking-[.16em] text-slate-600">Finding detail</span>
          <button type="button" className="btn-ghost" onClick={onClose}><X size={15} /> Close</button>
        </div>
        <div className="p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityPill severity={issue.severity} />
            <ConfidencePill confidence={issue.confidence} />
            <span className="rounded-full border border-white/[.07] px-2 py-0.5 text-[10px] capitalize text-slate-500">{issue.category}</span>
          </div>
          <h2 id="issue-title" className="mt-4 text-xl font-bold tracking-tight text-slate-100">{issue.title}</h2>
          {issue.file && (
            <p className="mt-2 break-all font-mono text-[11px] text-slate-500">
              {issue.file}{issue.line ? `:${issue.line}` : ""}
            </p>
          )}
          <p className="mt-5 text-sm leading-relaxed text-slate-300">{issue.description}</p>

          {issue.evidence && (
            <div className="mt-5 rounded-xl border border-white/[.07] bg-black/20 p-3">
              <div className="text-[10px] uppercase tracking-[.14em] text-slate-600">Evidence</div>
              <p className="mt-1.5 whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-slate-400">{issue.evidence}</p>
            </div>
          )}
          {issue.snippet && (
            <div className="mt-3">
              <div className="mb-1.5 text-[10px] uppercase tracking-[.14em] text-slate-600">Redacted snippet</div>
              <CodeBlock code={issue.snippet} language={issue.file.split(".").pop() || "text"} maxHeight="180px" />
            </div>
          )}
          {issue.remediation && (
            <div className="mt-4 rounded-xl border border-mint/15 bg-mint/[.035] p-4">
              <div className="flex items-center gap-2 text-[10px] uppercase tracking-[.14em] text-mint/80"><Lightbulb size={13} /> Recommended fix</div>
              <p className="mt-2 text-sm leading-relaxed text-slate-300">{issue.remediation}</p>
              {command && (
                <div className="mt-3">
                  <CodeBlock code={command} language="shell" maxHeight="80px" />
                </div>
              )}
            </div>
          )}
          {issue.tags.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {issue.tags.filter(Boolean).map((tag) => (
                <span key={tag} className="rounded-md border border-white/[.06] bg-white/[.02] px-2 py-1 text-[10px] text-slate-500">{tag}</span>
              ))}
            </div>
          )}

          <div className="mt-6 border-t border-white/[.07] pt-5">
            <button type="button" className="btn-secondary" onClick={explain} disabled={loading}>
              {loading ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
              Explain this finding
            </button>
            <p className="mt-2 text-[10px] text-slate-600">
              Deterministic explanation. No source code is sent to an AI provider for this action.
            </p>
            {error && <p className="mt-2 text-xs text-rose-300" role="alert">{error}</p>}
            {explanation && (
              <div className="mt-3 whitespace-pre-wrap rounded-xl border border-white/[.07] bg-white/[.02] p-4 text-xs leading-relaxed text-slate-300">
                {explanation}
              </div>
            )}
          </div>
          <p className="mt-6 text-[10px] leading-relaxed text-slate-600">
            Secret values are redacted before storage and rendering. If this finding points to a real
            credential, rotate it now — deleting the code does not revoke the key.
          </p>
        </div>
      </aside>
    </div>
  );
}

function ReadmePanel({ report }: { report: ScanReport }) {
  const readme = "markdown" in report.readme ? report.readme : null;
  const coverage = readme?.coverage ?? {};
  const labels: Record<string, string> = {
    description: "Description",
    installation: "Installation",
    usage: "Usage",
    examples: "Code examples",
    screenshots: "Screenshot or preview",
    license: "License",
    contributing: "Contributing",
    badges: "Status badges",
  };
  if (!readme?.markdown) {
    return (
      <EmptyState icon={<BookOpen size={20} />} title="No README draft">
        The documentation analyzer did not produce a draft for this repository.
      </EmptyState>
    );
  }
  const covered = Object.values(coverage).filter(Boolean).length;
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
      <div className="rounded-2xl border border-white/[.07] bg-white/[.02]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[.06] px-5 py-3.5">
          <div>
            <h2 className="text-sm font-bold text-slate-200">Generated README draft</h2>
            <p className="mt-0.5 text-[10px] text-slate-600">Project-specific skeleton. Replace every placeholder before merging.</p>
          </div>
          <div className="flex gap-2">
            <CopyButton value={readme.markdown} label="Copy markdown" />
            <button
              type="button"
              className="btn-ghost"
              onClick={() => downloadText("README.md", readme.markdown, "text/markdown;charset=utf-8")}
            >
              <Download size={14} /> Download
            </button>
          </div>
        </div>
        <pre className="max-h-[640px] overflow-auto whitespace-pre-wrap p-5 font-mono text-[11.5px] leading-relaxed text-slate-300">
          {readme.markdown}
        </pre>
      </div>
      <aside className="space-y-4">
        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-200">Section coverage</h3>
            <span className="text-xs font-semibold text-slate-400">{covered}/{Object.keys(labels).length}</span>
          </div>
          <div className="mt-3 space-y-2">
            {Object.entries(labels).map(([key, label]) => (
              <div key={key} className="flex items-center gap-2 text-xs">
                {coverage[key]
                  ? <Check size={13} className="text-mint" />
                  : <X size={13} className="text-slate-700" />}
                <span className={coverage[key] ? "text-slate-300" : "text-slate-600"}>{label}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5 text-xs leading-relaxed text-slate-500">
          <Info size={17} className="text-sky" />
          <p className="mt-3">
            The draft is generated from manifests, scripts and the repository structure. It cannot
            know your product story, so write a real description and add a screenshot.
          </p>
        </div>
      </aside>
    </div>
  );
}

function riskStyle(risk: string): string {
  if (risk === "high") return "border-coral/30 bg-coral/[.07] text-coral";
  if (risk === "medium") return "border-amber/30 bg-amber/[.07] text-amber";
  return "border-mint/25 bg-mint/[.05] text-mint";
}

function FixesPanel({ report, config }: { report: ScanReport; config: AppConfig | null }) {
  const [consent, setConsent] = useState(false);
  const [result, setResult] = useState<FixResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const aiEnabled = Boolean(config?.ai.enabled);
  const patch = result ? combinedPatch(result.fixes) : "";

  async function generate() {
    setLoading(true);
    setError("");
    try {
      setResult(await fetchFixes(report.id, consent));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate fixes.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-100"><Wand2 size={17} className="text-mint" /> Fix suggestions</h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              Rule-based fixes work without a key. They are reviewable suggestions and patch drafts;
              nothing is written to the repository and no code is executed.
            </p>
          </div>
          <button type="button" className="btn-primary" onClick={generate} disabled={loading}>
            {loading ? <Loader2 size={14} className="animate-spin" /> : <Wand2 size={14} />}
            {result ? "Regenerate" : "Generate fixes"}
          </button>
        </div>

        {aiEnabled && (
          <label className="mt-4 flex cursor-pointer items-start gap-3 rounded-xl border border-sky/20 bg-sky/[.035] p-3.5">
            <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} className="mt-0.5 accent-mint" />
            <span>
              <span className="block text-xs font-semibold text-slate-200">Use the configured AI provider</span>
              <span className="mt-0.5 block text-[10px] leading-relaxed text-slate-500">
                Provider: {config?.ai.provider} · model: {config?.ai.model || "default"}. Redacted
                issue descriptions and snippets may be sent. Leave unchecked to keep everything local.
              </span>
            </span>
          </label>
        )}
        {!aiEnabled && (
          <div className="mt-4 rounded-xl border border-white/[.06] bg-white/[.02] p-3.5 text-[10px] leading-relaxed text-slate-500">
            <KeyRound size={13} className="mr-1.5 inline text-slate-500" />
            No AI provider is configured on this server. Static rule-based fixes remain fully available.
          </div>
        )}
        {error && <p className="mt-3 text-xs text-rose-300" role="alert">{error}</p>}
      </div>

      {!result && !loading && (
        <div className="mt-4">
          <EmptyState icon={<Sparkles size={20} />} title="Generate reviewable fixes">
            The engine will map findings to safe templates (for example .gitignore, README, test
            skeleton and credential removal guidance) and produce patches where it can.
          </EmptyState>
        </div>
      )}

      {loading && (
        <div className="mt-5 flex items-center gap-2 rounded-xl border border-white/[.07] bg-white/[.02] p-4 text-xs text-slate-500">
          <Spinner /> Building safe suggestions…
        </div>
      )}

      {result && (
        <div className="mt-4 space-y-4">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-white/[.07] bg-white/[.02] px-4 py-3">
            <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${result.used_ai ? "border-sky/30 bg-sky/[.07] text-sky" : "border-white/[.08] text-slate-400"}`}>
              {result.used_ai ? `AI · ${result.provider}` : "Static rules"}
            </span>
            <span className="text-[11px] text-slate-500">{result.fixes.length} suggestion(s)</span>
            {patch.trim() && (
              <button type="button" className="btn-ghost ml-auto" onClick={() => downloadText("repo-doctor.patch", patch, "text/x-patch;charset=utf-8")}>
                <Download size={14} /> Download patch
              </button>
            )}
          </div>
          {result.notes.map((note) => (
            <p key={note} className="rounded-xl border border-white/[.06] bg-white/[.02] px-4 py-2.5 text-[11px] leading-relaxed text-slate-500">
              {note}
            </p>
          ))}
          {result.fixes.map((fix, index) => (
            <article key={`${fix.issue_id}-${index}`} className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-bold uppercase tracking-[.14em] text-slate-600">Fix {index + 1}</span>
                <span className={`rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide ${riskStyle(fix.risk)}`}>
                  {fix.risk} risk
                </span>
                <span className="rounded-full border border-white/[.07] px-2 py-0.5 text-[9px] uppercase tracking-wide text-slate-500">
                  {fix.source}
                </span>
              </div>
              <h3 className="mt-2 text-sm font-semibold text-slate-200">{fix.title}</h3>
              <p className="mt-1.5 whitespace-pre-wrap text-xs leading-relaxed text-slate-400">{fix.explanation}</p>
              {fix.patch && (
                <div className="mt-3">
                  <CodeBlock code={fix.patch} language={fix.language || "diff"} maxHeight="260px" />
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function SharePanel({ report, config, isGitHub }: { report: ScanReport; config: AppConfig | null; isGitHub: boolean }) {
  const [badge, setBadge] = useState<BadgeInfo | null>(null);
  const [draft, setDraft] = useState<GitHubDraft | null>(null);
  const [prDraft, setPrDraft] = useState<GitHubDraft | null>(null);
  const [loading, setLoading] = useState<"badge" | "draft" | "pr" | "">("");
  const [confirm, setConfirm] = useState(false);
  const [created, setCreated] = useState<{ number: number; url: string } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchBadge(report.id).then(setBadge).catch(() => setBadge(null));
  }, [report.id]);

  async function loadDraft() {
    setLoading("draft");
    setError("");
    try {
      setDraft(await fetchGitHubDraft(report.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the issue draft.");
    } finally {
      setLoading("");
    }
  }

  async function loadPrDraft() {
    setLoading("pr");
    setError("");
    try {
      setPrDraft(await fetchPullRequestDraft(report.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the pull request draft.");
    } finally {
      setLoading("");
    }
  }

  async function create() {
    setLoading("draft");
    setError("");
    try {
      const result = await createGitHubIssue(report.id, confirm);
      setCreated(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the GitHub issue.");
    } finally {
      setLoading("");
    }
  }

  const shareUrl = badge?.report_url || `${window.location.origin}/report/${report.id}`;
  const markdown = badge?.markdown || `[![Repo Health: ${report.overall}/100](${badgeUrl(report.id)})](${shareUrl})`;

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="space-y-4">
        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-200"><Share2 size={16} className="text-mint" /> Share report</h2>
          <p className="mt-1.5 text-xs text-slate-500">The report is stored by a random ID for {config?.limits.report_ttl_days ?? 30} days.</p>
          <div className="mt-3 flex gap-2">
            <input readOnly value={shareUrl} className="input text-[11px]" aria-label="Share URL" />
            <CopyButton value={shareUrl} label="Copy" />
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <a className="btn-secondary" href={reportDownloadUrl(report.id, "html")}>
              <Download size={14} /> HTML report
            </a>
            <a className="btn-secondary" href={reportDownloadUrl(report.id, "markdown")}>
              <Download size={14} /> Markdown
            </a>
            <a className="btn-secondary" href={badgeUrl(report.id)} target="_blank" rel="noreferrer">
              <ExternalLink size={14} /> Badge SVG
            </a>
          </div>
        </div>

        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
          <h2 className="text-sm font-bold text-slate-200">README badge</h2>
          <div className="mt-3 flex items-center gap-3 rounded-xl border border-white/[.06] bg-black/20 p-3">
            <img src={badgeUrl(report.id)} alt={`Repo health badge: ${report.overall} out of 100`} className="h-7" />
            <CopyButton value={markdown} label="Copy markdown" className="ml-auto" />
          </div>
          <div className="mt-3">
            <CodeBlock code={markdown} language="markdown" maxHeight="100px" />
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-200"><Github size={16} /> GitHub issue draft</h2>
            <button type="button" className="btn-secondary" onClick={loadDraft} disabled={!isGitHub || loading === "draft"}>
              {loading === "draft" ? <Loader2 size={14} className="animate-spin" /> : <FileText size={14} />}
              {draft ? "Refresh draft" : "Create draft"}
            </button>
          </div>
          {!isGitHub ? (
            <p className="mt-3 rounded-xl border border-white/[.06] bg-white/[.02] p-3 text-[11px] text-slate-500">
              GitHub drafts require a scan started from a public GitHub URL. This report came from
              an archive upload or local folder.
            </p>
          ) : (
            <>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
                Drafts include the score, category table and highest-priority findings. Secrets stay redacted.
              </p>
              {error && <p className="mt-3 text-xs text-rose-300" role="alert">{error}</p>}
              {draft && (
                <div className="mt-3 space-y-3">
                  <div>
                    <div className="text-[10px] uppercase tracking-[.14em] text-slate-600">Title</div>
                    <p className="mt-1 text-xs font-medium text-slate-300">{draft.title}</p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {draft.labels.map((label) => (
                      <span key={label} className="rounded-full border border-white/[.08] px-2 py-0.5 text-[10px] text-slate-500">{label}</span>
                    ))}
                  </div>
                  <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-xl border border-white/[.06] bg-black/20 p-3 text-[10.5px] leading-relaxed text-slate-400">{draft.body}</pre>
                  <div className="flex flex-wrap gap-2">
                    <CopyButton value={`${draft.title}\n\n${draft.body}`} label="Copy issue" />
                    <button type="button" className="btn-secondary" onClick={loadPrDraft} disabled={loading === "pr"}>
                      {loading === "pr" ? <Loader2 size={14} className="animate-spin" /> : <GitBranch size={14} />}
                      PR draft
                    </button>
                  </div>
                  {draft.write_enabled ? (
                    <div className="rounded-xl border border-mint/15 bg-mint/[.03] p-3">
                      <label className="flex cursor-pointer items-start gap-2 text-[11px] text-slate-400">
                        <input type="checkbox" checked={confirm} onChange={(event) => setConfirm(event.target.checked)} className="mt-0.5 accent-mint" />
                        I understand this will create a real issue on GitHub using the server's token.
                      </label>
                      <button type="button" className="btn-primary mt-2 w-full" onClick={create} disabled={!confirm || loading === "draft"}>
                        {loading === "draft" ? <Loader2 size={14} className="animate-spin" /> : <Rocket size={14} />}
                        Create issue
                      </button>
                      {created && (
                        <a href={created.url} target="_blank" rel="noreferrer" className="mt-2 flex items-center gap-1 text-[11px] text-mint">
                          <CheckCircle2 size={12} /> Issue #{created.number} created
                        </a>
                      )}
                    </div>
                  ) : (
                    <p className="rounded-lg border border-white/[.06] px-3 py-2 text-[10px] text-slate-600">
                      {config?.github?.message || "This server only creates drafts. Set GITHUB_TOKEN and RD_GITHUB_WRITE=true to allow confirmed issue creation."}
                    </p>
                  )}
                </div>
              )}
              {prDraft && (
                <div className="mt-4 border-t border-white/[.07] pt-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-200">Pull request draft</span>
                    <span className="text-[10px] text-slate-600">{prDraft.branch_suggestion}</span>
                  </div>
                  <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap rounded-xl border border-white/[.06] bg-black/20 p-3 text-[10.5px] leading-relaxed text-slate-400">{prDraft.body}</pre>
                  <div className="mt-2 flex gap-2">
                    <CopyButton value={`${prDraft.title}\n\n${prDraft.body}`} label="Copy PR" />
                    {prDraft.patch && (
                      <button type="button" className="btn-ghost" onClick={() => downloadText("repo-doctor.patch", prDraft.patch ?? "", "text/x-patch;charset=utf-8")}>
                        <Download size={14} /> Patch
                      </button>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div className="rounded-2xl border border-white/[.07] bg-white/[.02] p-5 text-[11px] leading-relaxed text-slate-500">
          <ShieldCheck size={17} className="text-mint" />
          <p className="mt-2">
            Repo Doctor never pushes commits, opens pull requests or modifies your repository.
            Issue creation only happens after the confirmation above and requires write access
            enabled on the server. Secret values are never included in a draft.
          </p>
        </div>
      </div>
    </div>
  );
}
