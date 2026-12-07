import { AlertTriangle, ArrowLeft, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { fetchConfig, fetchScan, scanUpload, scanUrl } from "./api";
import { Footer, Header } from "./components/Header";
import { Landing } from "./components/Landing";
import { ReportView } from "./components/ReportView";
import { ScanLoading } from "./components/ScanLoading";
import type { AppConfig, RecentScan, ScanReport } from "./types";

const RECENT_KEY = "repo-doctor:recent-scans";

function scanIdFromPath(): string | null {
  const match = window.location.pathname.match(/^\/report\/([A-Za-z0-9_-]+)\/?$/);
  return match ? match[1] : null;
}

function loadRecent(): RecentScan[] {
  try {
    const raw = window.localStorage.getItem(RECENT_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as RecentScan[];
    return Array.isArray(parsed) ? parsed.filter((item) => item?.id && item?.name).slice(0, 5) : [];
  } catch {
    return [];
  }
}

function storeRecent(report: ScanReport, current: RecentScan[]): RecentScan[] {
  const next: RecentScan[] = [
    {
      id: report.id,
      name: report.repo.full_name || report.repo.name || "repository",
      overall: report.overall,
      grade: report.grade,
      created_at: Date.now(),
    },
    ...current.filter((item) => item.id !== report.id),
  ].slice(0, 5);
  try {
    window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    // Private browsing can block storage; the current session still works.
  }
  return next;
}

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [report, setReport] = useState<ScanReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [recent, setRecent] = useState<RecentScan[]>(() => loadRecent());

  const openReport = useCallback((next: ScanReport, remember = true) => {
    setReport(next);
    setError("");
    setRecent((current) => (remember ? storeRecent(next, current) : current));
    const url = `/report/${next.id}`;
    if (window.location.pathname !== url) window.history.pushState({}, "", url);
    document.title = `${next.repo.full_name} · ${next.overall}/100 · Repo Doctor AI`;
  }, []);

  const loadById = useCallback(async (id: string) => {
    setLoading(true);
    setError("");
    try {
      const next = await fetchScan(id);
      openReport(next, false);
    } catch (err) {
      setReport(null);
      setError(err instanceof Error ? err.message : "The report could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [openReport]);

  useEffect(() => {
    fetchConfig().then(setConfig).catch(() => setConfig(null));
    const id = scanIdFromPath();
    if (id) void loadById(id);
    const onPop = () => {
      const next = scanIdFromPath();
      if (next) {
        void loadById(next);
      } else {
        setReport(null);
        setError("");
        setLoading(false);
        document.title = "Repo Doctor AI — Repository Health Doctor";
      }
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [loadById]);

  async function handleUrl(url: string, branch: string) {
    setLoading(true);
    setError("");
    setReport(null);
    window.history.pushState({}, "", "/");
    try {
      openReport(await scanUrl(url, branch));
    } catch (err) {
      setError(err instanceof Error ? err.message : "The scan failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleUpload(file: File) {
    setLoading(true);
    setError("");
    setReport(null);
    window.history.pushState({}, "", "/");
    try {
      openReport(await scanUpload(file));
    } catch (err) {
      setError(err instanceof Error ? err.message : "The scan failed.");
    } finally {
      setLoading(false);
    }
  }

  function goHome() {
    setReport(null);
    setLoading(false);
    setError("");
    window.history.pushState({}, "", "/");
    document.title = "Repo Doctor AI — Repository Health Doctor";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function openRecent(id: string) {
    void loadById(id);
  }

  async function refresh() {
    if (!report) return;
    setLoading(true);
    setError("");
    try {
      const next = await fetchScan(report.id);
      openReport(next, false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Refresh failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="relative min-h-screen overflow-x-hidden">
      <div className="app-bg" aria-hidden="true" />
      <Header config={config} onHome={goHome} onNewScan={report ? goHome : undefined} />
      <main id="main" className="relative">
        {error && report && (
          <div className="mx-auto mt-4 flex max-w-7xl items-center gap-2 rounded-xl border border-coral/25 bg-coral/[.06] px-4 py-2.5 text-xs text-rose-200 mx-4 sm:mx-6 lg:mx-8">
            <AlertTriangle size={14} />
            <span>{error}</span>
            <button type="button" onClick={() => setError("")} className="ml-auto text-rose-300/70 hover:text-rose-200">Dismiss</button>
          </div>
        )}
        {loading ? (
          <ScanLoading />
        ) : report ? (
          <ReportView report={report} config={config} onNewScan={goHome} onRefresh={refresh} />
        ) : error ? (
          <section className="mx-auto max-w-3xl px-4 py-20 sm:px-6">
            <div className="rounded-3xl border border-coral/20 bg-coral/[.04] p-8 text-center">
              <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl border border-coral/25 bg-coral/[.08] text-coral">
                <AlertTriangle size={22} />
              </div>
              <h1 className="mt-5 text-xl font-bold text-slate-100">That scan did not finish</h1>
              <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-400" role="alert">{error}</p>
              <div className="mt-6 flex flex-wrap justify-center gap-2">
                <button type="button" className="btn-primary" onClick={goHome}>
                  <ArrowLeft size={14} /> Start a new scan
                </button>
                {scanIdFromPath() && (
                  <button type="button" className="btn-secondary" onClick={() => void loadById(scanIdFromPath() ?? "")}>
                    <RefreshCw size={14} /> Try again
                  </button>
                )}
              </div>
            </div>
          </section>
        ) : (
          <Landing
            config={config}
            busy={loading}
            error={error}
            recent={recent}
            onScanUrl={handleUrl}
            onScanUpload={handleUpload}
            onOpenRecent={openRecent}
            onDismissError={() => setError("")}
          />
        )}
      </main>
      <Footer config={config} />
    </div>
  );
}
