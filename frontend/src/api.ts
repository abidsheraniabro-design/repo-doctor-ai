import type {
  AppConfig,
  BadgeInfo,
  FixResponse,
  GitHubDraft,
  ScanReport,
} from "./types";

const API = "/api";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError("The server could not be reached. Is the API running?", 0);
  }
  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // Keep the status-based message.
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export function fetchConfig(): Promise<AppConfig> {
  return request<AppConfig>("/config");
}

export function scanUrl(url: string, branch: string): Promise<ScanReport> {
  return request<ScanReport>("/scan/url", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, branch }),
  });
}

export function scanUpload(file: File): Promise<ScanReport> {
  const form = new FormData();
  form.append("file", file);
  return request<ScanReport>("/scan/upload", { method: "POST", body: form });
}

export function scanSelf(): Promise<ScanReport> {
  return request<ScanReport>("/scan/self", { method: "POST" });
}

export function fetchScan(scanId: string): Promise<ScanReport> {
  return request<ScanReport>(`/scans/${encodeURIComponent(scanId)}`);
}

export function fetchFixes(scanId: string, consent: boolean): Promise<FixResponse> {
  return request<FixResponse>(`/scans/${encodeURIComponent(scanId)}/fixes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ consent }),
  });
}

export function fetchBadge(scanId: string): Promise<BadgeInfo> {
  return request<BadgeInfo>(`/scans/${encodeURIComponent(scanId)}/badge`);
}

export function fetchGitHubDraft(scanId: string): Promise<GitHubDraft> {
  return request<GitHubDraft>(`/scans/${encodeURIComponent(scanId)}/github/issue`);
}

export function fetchPullRequestDraft(scanId: string): Promise<GitHubDraft> {
  return request<GitHubDraft>(`/scans/${encodeURIComponent(scanId)}/github/pr-draft`);
}

export function createGitHubIssue(scanId: string, confirm: boolean): Promise<{
  number: number;
  url: string;
  title: string;
  labels: string[];
  created: boolean;
}> {
  return request(`/scans/${encodeURIComponent(scanId)}/github/issue`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm }),
  });
}

export function fetchExplanation(scanId: string, issueId: string): Promise<{
  issue_id: string;
  explanation: string;
  used_ai: boolean;
}> {
  return request(`/scans/${encodeURIComponent(scanId)}/explain`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ issue_id: issueId }),
  });
}

export function reportDownloadUrl(scanId: string, format: "html" | "markdown"): string {
  return `${API}/scans/${encodeURIComponent(scanId)}/${format}`;
}

export function badgeUrl(scanId: string): string {
  return `${API}/scans/${encodeURIComponent(scanId)}/badge.svg`;
}

export async function copyText(value: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(value);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = value;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand("copy");
  textarea.remove();
}
