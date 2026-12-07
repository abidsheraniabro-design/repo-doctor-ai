import {
  BookOpen,
  Check,
  Copy,
  FolderTree,
  Package,
  ShieldCheck,
  Sparkles,
  TestTube2,
  Workflow,
  Wrench,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { copyText } from "../api";
import type { CategoryScore, Confidence, Severity } from "../types";

export const categoryTone: Record<string, string> = {
  security: "#fb7185",
  quality: "#60a5fa",
  documentation: "#5eead4",
  testing: "#a3e635",
  dependencies: "#c084fc",
  structure: "#fbbf24",
  cicd: "#38bdf8",
  maintainability: "#f472b6",
};

export const severityTone: Record<Severity, {
  text: string;
  border: string;
  chip: string;
  bar: string;
}> = {
  critical: {
    text: "text-coral",
    border: "border-coral/40",
    chip: "bg-coral/10 text-coral border-coral/30",
    bar: "bg-coral",
  },
  high: {
    text: "text-orange-300",
    border: "border-orange-400/40",
    chip: "bg-orange-400/10 text-orange-300 border-orange-400/30",
    bar: "bg-orange-400",
  },
  medium: {
    text: "text-amber",
    border: "border-amber/40",
    chip: "bg-amber/10 text-amber border-amber/30",
    bar: "bg-amber",
  },
  low: {
    text: "text-sky",
    border: "border-sky/40",
    chip: "bg-sky/10 text-sky border-sky/30",
    bar: "bg-sky",
  },
  info: {
    text: "text-slate-400",
    border: "border-slate-500/40",
    chip: "bg-slate-500/10 text-slate-400 border-slate-500/30",
    bar: "bg-slate-500",
  },
};

export function scoreColor(score: number): string {
  if (score >= 90) return "#5eead4";
  if (score >= 80) return "#a3e635";
  if (score >= 70) return "#fbbf24";
  if (score >= 60) return "#fb923c";
  return "#fb7185";
}

export function categoryIcon(key: string): ReactNode {
  const common = { size: 18, strokeWidth: 1.7 } as const;
  switch (key) {
    case "security":
      return <ShieldCheck {...common} />;
    case "quality":
      return <Sparkles {...common} />;
    case "documentation":
      return <BookOpen {...common} />;
    case "testing":
      return <TestTube2 {...common} />;
    case "dependencies":
      return <Package {...common} />;
    case "structure":
      return <FolderTree {...common} />;
    case "cicd":
      return <Workflow {...common} />;
    default:
      return <Wrench {...common} />;
  }
}

export function ScoreGauge({
  score,
  grade,
  label,
  size = 188,
}: {
  score: number;
  grade: string;
  label: string;
  size?: number;
}) {
  const stroke = 12;
  const radius = (size - stroke * 2) / 2;
  const circumference = 2 * Math.PI * radius;
  const progress = Math.max(0, Math.min(100, score));
  const color = scoreColor(progress);
  return (
    <div
      className="relative grid shrink-0 place-items-center"
      style={{ width: size, height: size }}
      role="img"
      aria-label={`${label}: ${progress} out of 100, grade ${grade}`}
    >
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="#1e293b"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference - (progress / 100) * circumference}
          style={{ transition: "stroke-dashoffset 900ms cubic-bezier(.22,1,.36,1)" }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-extrabold tracking-[-.06em] tabular-nums" style={{ color, fontSize: size * 0.29 }}>
          {progress}
        </span>
        <span className="-mt-1 text-xs font-medium text-slate-500">out of 100</span>
        <span
          className="mt-2 rounded-full border px-2.5 py-0.5 text-[11px] font-bold tracking-wide"
          style={{ borderColor: `${color}55`, color }}
        >
          GRADE {grade}
        </span>
      </div>
    </div>
  );
}

export function SeverityPill({ severity }: { severity: Severity }) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-[.12em] ${severityTone[severity].chip}`}>
      {severity}
    </span>
  );
}

export function ConfidencePill({ confidence }: { confidence: Confidence }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${
        confidence === "confirmed"
          ? "border-emerald-400/20 bg-emerald-400/5 text-emerald-300/90"
          : "border-slate-500/30 bg-slate-500/5 text-slate-400"
      }`}
      title={
        confidence === "confirmed"
          ? "A concrete pattern was located in the code."
          : "A heuristic signal that needs manual verification."
      }
    >
      {confidence}
    </span>
  );
}

export function CategoryCard({ category, compact = false }: { category: CategoryScore; compact?: boolean }) {
  const color = scoreColor(category.score);
  return (
    <article
      className={`group rounded-2xl border border-white/[.07] bg-white/[.025] transition hover:border-white/[.14] hover:bg-white/[.04] ${
        compact ? "p-4" : "p-5"
      }`}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-slate-300">
          <span style={{ color }}>{categoryIcon(category.key)}</span>
          <h3 className="text-sm font-semibold">{category.label}</h3>
        </div>
        <span className="text-lg font-bold tabular-nums" style={{ color }}>
          {category.score}
        </span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/[.06]">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${category.score}%`, background: color }}
        />
      </div>
      {!compact && <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-slate-500">{category.summary}</p>}
      <div className="mt-2 flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-600">
        <span>{category.weight}% of score</span>
        <span className="opacity-0 transition group-hover:opacity-100">{category.score}/100</span>
      </div>
    </article>
  );
}

export function RadarPanel({ categories }: { categories: CategoryScore[] }) {
  const data = categories.map((category) => ({
    subject: category.label.replace(" Project", "").replace("Code ", ""),
    score: category.score,
    fullMark: 100,
  }));
  return (
    <div className="h-[320px] w-full" aria-label="Category score radar chart">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="72%">
          <PolarGrid stroke="#24324d" />
          <PolarAngleAxis dataKey="subject" tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <PolarRadiusAxis angle={90} domain={[0, 100]} tick={false} axisLine={false} />
          <Radar
            name="Score"
            dataKey="score"
            stroke="#5eead4"
            strokeWidth={2}
            fill="#5eead4"
            fillOpacity={0.16}
            isAnimationActive
          />
          <Tooltip
            contentStyle={{
              background: "#0b1120",
              border: "1px solid #1e2a45",
              borderRadius: 10,
              fontSize: 12,
              color: "#e2e8f0",
            }}
            formatter={(value: number) => [`${value}/100`, "Score"]}
          />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Metric({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="min-w-0">
      <div className="truncate text-lg font-bold tabular-nums text-slate-100">{value}</div>
      <div className="text-[10px] uppercase tracking-[.14em] text-slate-500">{label}</div>
      {hint && <div className="truncate text-[10px] text-slate-600">{hint}</div>}
    </div>
  );
}

export function CopyButton({
  value,
  label = "Copy",
  className = "",
}: {
  value: string;
  label?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className={`btn-ghost ${className}`}
      onClick={async () => {
        try {
          await copyText(value);
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1600);
        } catch {
          setCopied(false);
        }
      }}
    >
      {copied ? <Check size={14} /> : <Copy size={14} />}
      {copied ? "Copied" : label}
    </button>
  );
}

export function CodeBlock({
  code,
  language,
  maxHeight = "340px",
}: {
  code: string;
  language?: string;
  maxHeight?: string;
}) {
  return (
    <div className="relative overflow-hidden rounded-xl border border-white/[.08] bg-[#080d18]">
      <div className="flex items-center justify-between border-b border-white/[.06] px-3 py-2">
        <span className="text-[10px] uppercase tracking-[.14em] text-slate-600">{language || "text"}</span>
        <CopyButton value={code} />
      </div>
      <pre className="overflow-auto p-3 text-[11.5px] leading-relaxed text-slate-300" style={{ maxHeight }}>
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function Spinner({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent ${className}`}
      aria-hidden="true"
    />
  );
}

export function EmptyState({
  icon,
  title,
  children,
}: {
  icon: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-white/10 bg-white/[.02] px-6 py-12 text-center">
      <div className="mx-auto grid h-11 w-11 place-items-center rounded-xl border border-white/10 bg-white/[.04] text-slate-400">
        {icon}
      </div>
      <h3 className="mt-4 text-sm font-semibold text-slate-200">{title}</h3>
      {children && <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-slate-500">{children}</p>}
    </div>
  );
}
