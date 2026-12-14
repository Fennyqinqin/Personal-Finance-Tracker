import { useEffect, useState } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { api } from "./lib/api";
import Account from "./pages/Account.jsx";
import Accounts from "./pages/Accounts.jsx";
import Assets from "./pages/Assets.jsx";
import Budget from "./pages/Budget.jsx";
import Categories from "./pages/Categories.jsx";
import CreditCards from "./pages/CreditCards.jsx";
import Currencies from "./pages/Currencies.jsx";
import Debts from "./pages/Debts.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import FixedExpenses from "./pages/FixedExpenses.jsx";
import Goals from "./pages/Goals.jsx";
import ImportExport from "./pages/ImportExport.jsx";
import Login from "./pages/Login.jsx";
import Yearly from "./pages/Yearly.jsx";
import Transactions from "./pages/Transactions.jsx";

export default function App() {
  const [user, setUser] = useState(null);
  const [status, setStatus] = useState("checking"); // checking | in | out

  useEffect(() => {
    api.get("/auth/me").then((r) => { setUser(r.data); setStatus("in"); }).catch(() => setStatus("out"));
    const out = () => { setUser(null); setStatus("out"); };
    window.addEventListener("finance-signed-out", out);
    return () => window.removeEventListener("finance-signed-out", out);
  }, []);

  if (status === "checking") return <div className="py-20 text-center text-slate-400">Loading…</div>;
  if (status === "out") return <Login onSignedIn={(u) => { setUser(u); setStatus("in"); }} />;

  return (
    <Routes>
      <Route element={<Layout user={user} />}>
        <Route path="/account" element={<Account user={user} onUser={setUser} />} />
        <Route path="/" element={<Dashboard />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/yearly" element={<Yearly />} />
        <Route path="/budget" element={<Budget />} />
        <Route path="/fixed" element={<FixedExpenses />} />
        <Route path="/assets" element={<Assets />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/cards" element={<CreditCards />} />
        <Route path="/debts" element={<Debts />} />
        <Route path="/goals" element={<Goals />} />
        <Route path="/currencies" element={<Currencies />} />
        <Route path="/categories" element={<Categories />} />
        <Route path="/import-export" element={<ImportExport />} />
        <Route path="*" element={<div className="py-20 text-center text-slate-400">Page not found</div>} />
      </Route>
    </Routes>
  );
}
