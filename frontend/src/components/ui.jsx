import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { MONTHS, monthRange, toISO } from "../lib/format";

/* ---------- shared class names ---------- */
export const inputCls =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:bg-slate-100";

const buttonStyles = {
  primary: "bg-indigo-600 text-white hover:bg-indigo-700",
  secondary: "bg-white text-slate-700 border border-slate-300 hover:bg-slate-50",
  danger: "bg-red-600 text-white hover:bg-red-700",
  ghost: "text-slate-600 hover:bg-slate-100",
};

export function Button({ variant = "primary", size = "md", className = "", ...props }) {
  const sizes = size === "sm" ? "px-2.5 py-1 text-xs" : "px-4 py-2 text-sm";
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-1 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${sizes} ${buttonStyles[variant]} ${className}`}
      {...props}
    />
  );
}

/* ---------- layout pieces ---------- */
export function Card({ className = "", children }) {
  return <div className={`rounded-xl border border-slate-200 bg-white p-4 shadow-sm ${className}`}>{children}</div>;
}

/** A card with a title and a [−] / [+] button that collapses it. Remembers the choice in this browser (storageKey). */
export function CollapsibleCard({ title, subtitle, actions, storageKey, defaultOpen = true, className = "", children }) {
  const read = () => {
    try {
      const v = storageKey ? localStorage.getItem(`collapse:${storageKey}`) : null;
      return v === null ? defaultOpen : v === "1";
    } catch {
      return defaultOpen;
    }
  };
  const [open, setOpen] = useState(read);
  const toggle = () => {
    const next = !open;
    setOpen(next);
    try {
      if (storageKey) localStorage.setItem(`collapse:${storageKey}`, next ? "1" : "0");
    } catch { /* private mode: just do not remember */ }
  };
  return (
    <div className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      <div className={`flex items-start justify-between gap-3 px-4 py-3 ${open ? "border-b border-slate-100" : ""}`}>
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
          {subtitle && open && <p className="text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-3">
          {actions}
          <button
            type="button"
            onClick={toggle}
            aria-expanded={open}
            aria-label={open ? "Collapse" : "Expand"}
            title={open ? "Collapse" : "Expand"}
            className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-300 text-base font-medium leading-none text-slate-600 hover:bg-slate-50"
          >
            {open ? "−" : "+"}
          </button>
        </div>
      </div>
      {open && <div>{children}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({ label, value, sub, tone = "slate" }) {
  const tones = { slate: "text-slate-900", green: "text-emerald-600", red: "text-red-600", indigo: "text-indigo-600" };
  return (
    <Card>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`tabular mt-1 text-lg font-bold sm:text-xl ${tones[tone]}`}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </Card>
  );
}

export function Badge({ tone = "slate", children }) {
  const tones = {
    slate: "bg-slate-100 text-slate-700",
    green: "bg-emerald-100 text-emerald-700",
    red: "bg-red-100 text-red-700",
    amber: "bg-amber-100 text-amber-800",
    indigo: "bg-indigo-100 text-indigo-700",
    blue: "bg-sky-100 text-sky-700",
  };
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

export function ProgressBar({ value, status = "ok" }) {
  const colors = { ok: "bg-emerald-500", warn: "bg-amber-500", over: "bg-red-500", none: "bg-slate-300" };
  const width = Math.max(0, Math.min(100, value || 0));
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={`h-full rounded-full ${colors[status] || colors.ok}`} style={{ width: `${width}%` }} />
    </div>
  );
}

export function Spinner() {
  return <div className="py-10 text-center text-sm text-slate-400">Loading…</div>;
}

export function ErrorBox({ message }) {
  if (!message) return null;
  return <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{message}</div>;
}

export function EmptyState({ children }) {
  return <div className="py-10 text-center text-sm text-slate-400">{children}</div>;
}

export function Field({ label, hint, children, className = "" }) {
  return (
    <label className={`block ${className}`}>
      <span className="mb-1 block text-xs font-medium text-slate-600">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </label>
  );
}

/* ---------- modal ---------- */
export function Modal({ open, title, onClose, children, footer, wide = false }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-slate-900/50 sm:items-center sm:p-4" onMouseDown={onClose}>
      <div
        className={`flex max-h-[92vh] w-full flex-col rounded-t-2xl bg-white shadow-xl sm:rounded-2xl ${wide ? "sm:max-w-3xl" : "sm:max-w-lg"}`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h2 className="text-base font-semibold">{title}</h2>
          <button type="button" onClick={onClose} className="rounded p-1 text-xl leading-none text-slate-400 hover:text-slate-700" aria-label="Close">
            ×
          </button>
        </div>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

/* ---------- month picker ---------- */
export function MonthPicker({ year, month, onChange }) {
  const shift = (n) => {
    const index = year * 12 + (month - 1) + n;
    onChange(Math.floor(index / 12), (index % 12) + 1);
  };
  return (
    <div className="inline-flex items-center rounded-lg border border-slate-300 bg-white">
      <button type="button" className="px-3 py-1.5 text-slate-600 hover:bg-slate-50" onClick={() => shift(-1)} aria-label="Previous month">
        ‹
      </button>
      <span className="min-w-[8.5rem] text-center text-sm font-medium">
        {MONTHS[month - 1]} {year}
      </span>
      <button type="button" className="px-3 py-1.5 text-slate-600 hover:bg-slate-50" onClick={() => shift(1)} aria-label="Next month">
        ›
      </button>
    </div>
  );
}

/** "Show hidden (3)" check box used on every page that can hide things. Renders nothing when nothing is hidden. */
export function ShowHidden({ checked, onChange, count }) {
  if (!count && !checked) return null;
  return (
    <label className="flex items-center gap-2 text-sm text-slate-600">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      Show hidden{count ? ` (${count})` : ""}
    </label>
  );
}

/** Dropdown with check boxes: pick several values. options = [{value, label, indent?}], value = array. */
export function MultiSelect({ options, value, onChange, placeholder = "All" }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const chosen = new Set(value.map(String));
  const toggle = (v) => {
    const next = new Set(chosen);
    if (next.has(String(v))) next.delete(String(v)); else next.add(String(v));
    onChange(options.filter((o) => next.has(String(o.value))).map((o) => o.value));
  };
  const labels = options.filter((o) => chosen.has(String(o.value))).map((o) => o.label);
  const text = labels.length === 0 ? placeholder : labels.length <= 2 ? labels.join(", ") : `${labels.length} selected`;

  return (
    <div className="relative" ref={box}>
      <button type="button" className={`${inputCls} flex items-center justify-between text-left`} onClick={() => setOpen(!open)}>
        <span className={`truncate ${labels.length ? "" : "text-slate-500"}`}>{text}</span>
        <span className="ml-2 text-xs text-slate-400">▾</span>
      </button>
      {open && (
        <div className="absolute z-30 mt-1 max-h-64 w-full min-w-[12rem] overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg">
          {labels.length > 0 && (
            <button type="button" className="w-full px-3 py-1.5 text-left text-xs font-medium text-indigo-600 hover:bg-slate-50" onClick={() => onChange([])}>
              Clear selection
            </button>
          )}
          {options.length === 0 && <div className="px-3 py-2 text-sm text-slate-400">Nothing to choose</div>}
          {options.map((o) => (
            <label key={o.value} className={`flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm hover:bg-slate-50 ${o.indent ? "pl-7" : ""}`}>
              <input type="checkbox" checked={chosen.has(String(o.value))} onChange={() => toggle(o.value)} />
              <span className="truncate">{o.label}</span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

/** Dashboard period: step month by month, a quick preset, or any custom date range.
 *  period = {start, end} (ISO dates, inclusive). */
export function PeriodPicker({ period, onChange }) {
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth() + 1;
  const [startStr, endStr] = [period.start, period.end];
  const s = new Date(`${startStr}T00:00:00`);
  const wholeMonth = startStr === monthRange(s.getFullYear(), s.getMonth() + 1)[0] && endStr === monthRange(s.getFullYear(), s.getMonth() + 1)[1];

  const setMonth = (yy, mm) => { const [a, b] = monthRange(yy, mm); onChange({ start: a, end: b }); };
  const shift = (n) => {
    const index = s.getFullYear() * 12 + s.getMonth() + n;
    setMonth(Math.floor(index / 12), (index % 12) + 1);
  };
  const lastDays = (n) => { const e = new Date(); const b = new Date(); b.setDate(b.getDate() - (n - 1)); onChange({ start: toISO(b), end: toISO(e) }); };
  const presets = [
    ["This month", () => setMonth(y, m)],
    ["Last 30 days", () => lastDays(30)],
    ["Last 3 months", () => { const [a] = monthRange(...(m > 2 ? [y, m - 2] : [y - 1, m + 10])); onChange({ start: a, end: monthRange(y, m)[1] }); }],
    ["This year", () => onChange({ start: `${y}-01-01`, end: `${y}-12-31` })],
  ];

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="inline-flex items-center rounded-lg border border-slate-300 bg-white">
        <button type="button" className="px-3 py-1.5 text-slate-600 hover:bg-slate-50 disabled:opacity-30" disabled={!wholeMonth} onClick={() => shift(-1)} aria-label="Previous month">‹</button>
        <span className="min-w-[8.5rem] text-center text-sm font-medium">
          {wholeMonth ? `${MONTHS[s.getMonth()]} ${s.getFullYear()}` : "Custom range"}
        </span>
        <button type="button" className="px-3 py-1.5 text-slate-600 hover:bg-slate-50 disabled:opacity-30" disabled={!wholeMonth} onClick={() => shift(1)} aria-label="Next month">›</button>
      </div>
      <input type="date" className={`${inputCls} !w-auto`} value={startStr} max={endStr} onChange={(e) => e.target.value && onChange({ start: e.target.value, end: endStr })} aria-label="From date" />
      <span className="text-slate-400">–</span>
      <input type="date" className={`${inputCls} !w-auto`} value={endStr} min={startStr} onChange={(e) => e.target.value && onChange({ start: startStr, end: e.target.value })} aria-label="To date" />
      <div className="flex flex-wrap gap-1">
        {presets.map(([label, fn]) => <Button key={label} size="sm" variant="secondary" onClick={fn}>{label}</Button>)}
      </div>
    </div>
  );
}

/* ---------- toasts ---------- */
const ToastContext = createContext(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, tone = "success") => {
    const id = Math.random().toString(36).slice(2);
    setItems((list) => [...list, { id, message, tone }]);
    setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), 4000);
  }, []);

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4">
        {items.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto max-w-md rounded-lg px-4 py-2 text-sm text-white shadow-lg ${t.tone === "error" ? "bg-red-600" : "bg-slate-800"}`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
