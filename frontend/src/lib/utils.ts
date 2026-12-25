import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Returns true when running in local Vite dev mode, explicitly enabled demo
 * mode (`VITE_DEMO_MODE=true`), or signed in with a local dev demo token.
 */
export function isDevOrDemoMode(): boolean {
  const token = typeof window !== "undefined" ? localStorage.getItem("reliefnet_token") : null;
  return (
    import.meta.env.DEV ||
    import.meta.env.VITE_DEMO_MODE === "true" ||
    Boolean(token && token.startsWith("demo-"))
  );
}

export function isLocalhostHost(): boolean {
  if (typeof window === "undefined") return false;
  const host = window.location.hostname;
  return host === "localhost" || host === "127.0.0.1" || host === "[::1]";
}

/**
 * Checks whether local demo features (Demo Admin login / SMS test simulator)
 * should be offered on built local bundles served by a development backend.
 * Production backends (`environment === "production"`) and non-local hosts
 * always return false.
 */
export async function checkLocalDemoBackend(): Promise<boolean> {
  if (isDevOrDemoMode()) return true;
  if (!isLocalhostHost()) return false;
  try {
    const base = import.meta.env.VITE_API_BASE_URL || "";
    const healthUrl = base.startsWith("http")
      ? `${base.replace(/\/api\/v1\/?$/, "")}/health`
      : "/health";
    const res = await fetch(healthUrl);
    if (!res.ok) return false;
    const data = (await res.json()) as { environment?: string };
    return String(data?.environment || "").toLowerCase() !== "production";
  } catch {
    return false;
  }
}

/** The API sends UTC times without saying so; left alone, browsers read them as local. */
function parseTime(value: string): Date {
  return new Date(/T[\d:.]+$/.test(value) ? `${value}Z` : value);
}

export function formatDate(dateString?: string | null): string {
  if (!dateString) return "—";
  try {
    const d = parseTime(dateString);
    return d.toLocaleString("en-GB", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return dateString;
  }
}

export function formatTimeAgo(dateString?: string | null): string {
  if (!dateString) return "—";
  try {
    const now = new Date();
    const past = parseTime(dateString);
    const diffMs = now.getTime() - past.getTime();
    const diffMins = Math.floor(diffMs / (1000 * 60));
    if (diffMins < 1) return "Just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    const diffHours = Math.floor(diffMins / 60);
    if (diffHours < 24) return `${diffHours}h ago`;
    const diffDays = Math.floor(diffHours / 24);
    return `${diffDays}d ago`;
  } catch {
    return dateString;
  }
}

export function getApiErrorMessage(err: unknown, fallback = 'Request failed. Please try again.'): string {
  if (!err || typeof err !== 'object') return fallback;
  const anyErr = err as {
    message?: string;
    response?: { data?: { detail?: unknown } };
  };
  const detail = anyErr.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const parts = detail
      .map((item) => {
        if (!item || typeof item !== 'object') return String(item);
        const rec = item as { loc?: unknown[]; msg?: string };
        const field = Array.isArray(rec.loc) ? rec.loc.filter((x) => x !== 'body').join('.') : '';
        return field && rec.msg ? `${field}: ${rec.msg}` : rec.msg || '';
      })
      .filter(Boolean);
    if (parts.length > 0) return parts.join('; ');
  }
  if (typeof anyErr.message === 'string' && anyErr.message.trim()) {
    return anyErr.message;
  }
  return fallback;
}
