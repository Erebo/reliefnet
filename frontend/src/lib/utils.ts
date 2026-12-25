import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(dateString?: string | null): string {
  if (!dateString) return "—";
  try {
    const d = new Date(dateString);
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
    const past = new Date(dateString);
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
