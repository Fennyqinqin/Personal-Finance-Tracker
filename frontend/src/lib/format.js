export const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export const PALETTE = [
  "#6366f1", "#f97316", "#0ea5e9", "#ef4444", "#a855f7",
  "#14b8a6", "#eab308", "#ec4899", "#22c55e", "#64748b",
];

const idrFormat = new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 });
const compactFormat = new Intl.NumberFormat("id-ID", { notation: "compact", maximumFractionDigits: 1 });
const numberFormat = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 6 });

export const idr = (n) => (n === null || n === undefined ? "-" : idrFormat.format(n));
export const compact = (n) => compactFormat.format(n || 0);
export const num = (n) => (n === null || n === undefined ? "-" : numberFormat.format(n));
export const pct = (n, digits = 0) => (n === null || n === undefined ? "-" : `${Number(n).toFixed(digits)}%`);

const pad = (n) => String(n).padStart(2, "0");
export const toISO = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const todayISO = () => toISO(new Date());

export const fmtDate = (iso) =>
  iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" }) : "";

export const monthLabel = (y, m) => `${MONTHS[m - 1]} ${y}`;
export const shortMonth = (label) => {
  // "2026-12" -> "Dec 26"
  const [y, m] = label.split("-");
  return `${MONTHS[Number(m) - 1].slice(0, 3)} ${y.slice(2)}`;
};

/** [first day, last day] of a month as ISO strings. */
export const monthRange = (y, m) => [`${y}-${pad(m)}-01`, toISO(new Date(y, m, 0))];

export const colorOf = (item, i) => item?.color || PALETTE[i % PALETTE.length];
