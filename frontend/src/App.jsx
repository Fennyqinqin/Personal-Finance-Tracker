import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import Accounts from "./pages/Accounts.jsx";
import Assets from "./pages/Assets.jsx";
import Budget from "./pages/Budget.jsx";
import Categories from "./pages/Categories.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import FixedExpenses from "./pages/FixedExpenses.jsx";
import ImportExport from "./pages/ImportExport.jsx";
import Transactions from "./pages/Transactions.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/budget" element={<Budget />} />
        <Route path="/fixed" element={<FixedExpenses />} />
        <Route path="/assets" element={<Assets />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/categories" element={<Categories />} />
        <Route path="/import-export" element={<ImportExport />} />
        <Route path="*" element={<div className="py-20 text-center text-slate-400">Page not found</div>} />
      </Route>
    </Routes>
  );
}
