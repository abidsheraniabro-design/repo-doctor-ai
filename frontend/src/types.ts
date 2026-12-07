export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Confidence = "confirmed" | "potential";

export interface RepoInfo {
  owner: string;
  name: string;
  full_name: string;
  url: string;
  branch: string;
  source: "github" | "upload" | "local" | "self" | string;
  description: string;
  stars: number;
  license: string;
  default_branch: string;
  commit_sha: string;
  size_kb: number;
}

export interface Issue {
  id: string;
  category: string;
  severity: Severity;
  title: string;
  description: string;
  remediation: string;
  file: string;
  line: number | null;
  evidence: string;
  confidence: Confidence;
  tags: string[];
  meta: Record<string, unknown>;
  snippet: string;
}

export interface CategoryScore {
  key: string;
  label: string;
  score: number;
  weight: number;
  summary: string;
  metrics: Record<string, unknown>;
}

export interface ScanMetrics {
  files_scanned: number;
  source_files: number;
  test_files: number;
  total_lines: number;
  languages: Record<string, number>;
  frameworks: string[];
  key_files: Record<string, boolean>;
  functions: number;
  duplicated_lines: number;
  packages: number;
  vulnerabilities: number;
  duration_ms: number;
  offline: boolean;
}

export interface ReadmeDraft {
  markdown: string;
  coverage: Record<string, boolean>;
  generated_by: string;
}

export interface ScanReport {
  id: string;
  created_at: string;
  repo: RepoInfo;
  overall: number;
  grade: string;
  verdict: string;
  categories: CategoryScore[];
  issues: Issue[];
  metrics: ScanMetrics;
  readme: ReadmeDraft | Record<string, never>;
  analysis_flags: {
    errors?: Record<string, string>;
    offline?: boolean;
    bandit?: boolean;
    weights?: Record<string, number>;
    issue_counts?: Record<string, number>;
  };
  scanner_version: string;
  score_version: string;
  disclaimer: string;
}

export interface AppConfig {
  name: string;
  version: string;
  ai: {
    enabled: boolean;
    provider: string;
    model: string;
    consent_required: boolean;
    message: string;
  };
  limits: {
    max_upload_mb: number;
    max_files: number;
    max_scan_seconds: number;
    report_ttl_days: number;
    max_concurrent_scans: number;
  };
  github_write_enabled: boolean;
  github?: {
    token_configured: boolean;
    write_enabled: boolean;
    drafts_available: boolean;
    message: string;
  };
  supported_sources: string[];
}

export interface AIFix {
  issue_id: string;
  title: string;
  explanation: string;
  patch: string;
  language: string;
  risk: "low" | "medium" | "high" | string;
  source: string;
}

export interface FixResponse {
  scan_id: string;
  provider: string;
  model: string;
  used_ai: boolean;
  consent: boolean;
  generated_at: string;
  fixes: AIFix[];
  notes: string[];
}

export interface GitHubDraft {
  title: string;
  body: string;
  labels: string[];
  patch?: string;
  branch_suggestion?: string;
  write_enabled?: boolean;
}

export interface BadgeInfo {
  markdown: string;
  url: string;
  report_url: string;
}

export interface RecentScan {
  id: string;
  name: string;
  overall: number;
  grade: string;
  created_at: number;
}

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

export const severityRank: Record<Severity, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  info: 4,
};
