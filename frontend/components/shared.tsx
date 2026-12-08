"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { AlertCircle, Inbox, LoaderCircle } from "lucide-react";
import { request, type Role } from "../lib/api";

export function useResource<T>(path: string | null, role: Role, refresh = 0) {
  const [state, setState] = useState<{
    key: string;
    data?: T;
    error?: string;
    loading: boolean;
  }>({ key: "", loading: true });
  const [attempt, setAttempt] = useState(0);
  const key = `${role}:${path}:${refresh}:${attempt}`;
  const retry = useCallback(() => setAttempt(value => value + 1), []);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, role, { signal: controller.signal }).then(
      data => setState({ key, data, loading: false }),
      (error: Error) => {
        if (!controller.signal.aborted) setState({ key, error: error.message, loading: false });
      },
    );
    return () => controller.abort();
  }, [key, path, role]);
  return { ...(key === state.key ? state : { data: undefined, error: undefined, loading: Boolean(path) }), retry };
}

export function Load({ label = "Loading workspace data…" }: { label?: string }) {
  return <div className="feedback" role="status"><LoaderCircle className="spinner" size={19} />{label}</div>;
}

export function Failure({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="feedback error" role="alert"><AlertCircle size={19} /><span>{message}</span>{retry && <button className="btn small" onClick={retry}>Try again</button>}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="feedback empty"><Inbox size={19} />{children}</div>;
}

export function Badge({ children, tone }: { children: ReactNode; tone?: string }) {
  const value = String(children).toLowerCase();
  const style = tone ?? (
    /^(open|medium|partial evidence|review required|in review|remediation required|overdue|pending)$/.test(value) ? "amber" :
    /^(high|critical|evidence missing|missing|rejected|contradiction)$/.test(value) ? "red" :
    /^(active|evidence available|confirmed|resolved|verified|ready)$/.test(value) ? "green" : "slate"
  );
  return <span className={`badge ${style}`}>{children}</span>;
}

export function Panel({ title, description, action, children, className = "" }: {
  title?: string; description?: string; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return <section className={`panel ${className}`}>
    {(title || description || action) && (
      <div className="panel-heading">
        <div>{title && <h2>{title}</h2>}{description && <p>{description}</p>}</div>
        {action}
      </div>
    )}
    {children}
  </section>;
}

export function titleCase(value: string) {
  return value.replace(/[_.-]/g, " ").replace(/\b\w/g, char => char.toUpperCase());
}

export function dateLabel(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  if (!Number.isFinite(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" }).format(date);
}

export function percentage(value: unknown) {
  return typeof value === "number" ? new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 }).format(value) : "—";
}
