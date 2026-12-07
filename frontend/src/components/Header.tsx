import { Activity, Github, Plus, Stethoscope } from "lucide-react";
import type { AppConfig } from "../types";

export function Header({
  config,
  onNewScan,
  onHome,
}: {
  config: AppConfig | null;
  onNewScan?: () => void;
  onHome: () => void;
}) {
  return (
    <header className="sticky top-0 z-40 border-b border-white/[.06] bg-ink-950/75 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6 lg:px-8">
        <button
          type="button"
          onClick={onHome}
          className="group flex items-center gap-2.5 rounded-xl text-left focus-ring"
          aria-label="Repo Doctor AI home"
        >
          <span className="relative grid h-9 w-9 place-items-center rounded-xl border border-mint/25 bg-mint/[.08] text-mint shadow-glow">
            <Stethoscope size={19} strokeWidth={1.9} />
            <span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full border border-ink-950 bg-mint" />
          </span>
          <span className="leading-none">
            <span className="block text-sm font-extrabold tracking-[-.02em] text-slate-100">
              Repo Doctor <span className="text-mint">AI</span>
            </span>
            <span className="mt-1 hidden text-[10px] uppercase tracking-[.18em] text-slate-600 sm:block">
              Repository health
            </span>
          </span>
        </button>

        <nav className="ml-auto hidden items-center gap-1 md:flex" aria-label="Main navigation">
          <a className="btn-ghost" href="#how-it-works" onClick={onHome}>
            How it works
          </a>
          <a className="btn-ghost" href="#trust" onClick={onHome}>
            Trust model
          </a>
          <span className="mx-2 h-5 w-px bg-white/[.08]" />
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/[.08] px-2.5 py-1 text-[10px] font-medium text-slate-500">
            <Activity size={11} className="text-mint" />
            {config ? `v${config.version}` : "real analysis"}
          </span>
          <a
            className="btn-ghost"
            href="https://github.com/abidsheraniabro-design/repo-doctor-ai"
            target="_blank"
            rel="noreferrer noopener"
          >
            <Github size={14} />
            GitHub
          </a>
        </nav>

        {onNewScan && (
          <button type="button" className="btn-primary ml-auto md:ml-2" onClick={onNewScan}>
            <Plus size={15} />
            <span className="hidden sm:inline">New scan</span>
          </button>
        )}
        {!onNewScan && (
          <a
            className="btn-primary ml-auto md:hidden"
            href="#scan"
          >
            <Plus size={15} />
            Scan
          </a>
        )}
      </div>
    </header>
  );
}

export function Footer({ config }: { config: AppConfig | null }) {
  return (
    <footer className="mt-16 border-t border-white/[.06]">
      <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-8 text-xs text-slate-600 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
        <div className="flex items-center gap-2">
          <Stethoscope size={14} className="text-mint/70" />
          <span>Repo Doctor AI</span>
          <span className="text-slate-700">·</span>
          <span>MIT licensed</span>
          <span className="text-slate-700">·</span>
          <span>No repository code is executed</span>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {config && (
            <span>
              AI: {config.ai.enabled ? `${config.ai.provider} (consent required)` : "optional / disabled"}
            </span>
          )}
          <a className="hover:text-slate-300" href="/api/docs">
            API
          </a>
          <a className="hover:text-slate-300" href="https://github.com/abidsheraniabro-design/repo-doctor-ai">
            Source
          </a>
        </div>
      </div>
    </footer>
  );
}
