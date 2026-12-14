import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { signOut } from "../lib/auth";
import { useToast } from "./ui.jsx";

const NAV = [
  { to: "/", label: "Dashboard", icon: "▦" },
  { to: "/transactions", label: "Transactions", icon: "⇄" },
  { to: "/budget", label: "Budget", icon: "◔" },
  { to: "/yearly", label: "Yearly summary", icon: "▤" },
  { to: "/fixed", label: "Recurring", icon: "↻" },
  { to: "/assets", label: "Assets", icon: "◆" },
  { to: "/accounts", label: "Accounts", icon: "▭" },
  { to: "/cards", label: "Credit cards", icon: "▤" },
  { to: "/debts", label: "Debts", icon: "⚖" },
  { to: "/goals", label: "Savings goals", icon: "★" },
  { to: "/currencies", label: "Currencies", icon: "¤" },
  { to: "/categories", label: "Categories", icon: "☰" },
  { to: "/import-export", label: "Import / Export", icon: "⇅" },
  { to: "/account", label: "Account", icon: "☺" },
];

function NavItems({ onNavigate }) {
  return (
    <nav className="space-y-1">
      {NAV.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
              isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100"
            }`
          }
        >
          <span className="w-5 text-center text-base">{item.icon}</span>
          {item.label}
        </NavLink>
      ))}
    </nav>
  );
}

export default function Layout({ user }) {
  const [ready, setReady] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const toast = useToast();
  const location = useLocation();

  // When the app opens, post the fixed items that became due (safe to run many times).
  useEffect(() => {
    api
      .post("/recurring/generate")
      .then((r) => r.data.created > 0 && toast(`${r.data.created} fixed item(s) posted automatically`))
      .catch(() => {})
      .finally(() => setReady(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => setMenuOpen(false), [location.pathname]);

  return (
    <div className="min-h-screen md:flex">
      {/* desktop sidebar */}
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 bg-white p-4 md:block">
        <div className="mb-6 px-3 text-lg font-bold text-indigo-600">Finance Tracker</div>
        <NavItems />
        <button type="button" onClick={signOut} className="mt-4 w-full rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-500 hover:bg-slate-100">
          ⎋ Sign out
        </button>
      </aside>

      {/* mobile top bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white md:hidden">
        <div className="flex items-center justify-between px-4 py-3">
          <span className="font-bold text-indigo-600">Finance Tracker</span>
          <button
            type="button"
            onClick={() => setMenuOpen((v) => !v)}
            className="rounded-lg border border-slate-300 px-3 py-1 text-sm"
            aria-label="Menu"
          >
            {menuOpen ? "Close" : "Menu"}
          </button>
        </div>
        {menuOpen && (
          <div className="border-t border-slate-100 p-3">
            <NavItems onNavigate={() => setMenuOpen(false)} />
            <button type="button" onClick={signOut} className="mt-2 w-full rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-500 hover:bg-slate-100">⎋ Sign out</button>
          </div>
        )}
      </header>

      <main className="min-w-0 flex-1 p-4 sm:p-6">
        <div className="mx-auto max-w-6xl">
          {user?.default_password && (
            <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-800">
              You are still using the default password. <Link to="/account" className="font-semibold underline">Change it now</Link>.
            </div>
          )}{ready ? <Outlet /> : <div className="py-20 text-center text-slate-400">Loading…</div>}</div>
      </main>
    </div>
  );
}
