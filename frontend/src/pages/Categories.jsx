import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, ShowHidden, Spinner, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { PALETTE } from "../lib/format";
import { useFetch } from "../lib/hooks";

const GROUPS = [
  { value: "", label: "None" },
  { value: "need", label: "Need" },
  { value: "want", label: "Want" },
  { value: "saving", label: "Saving" },
];
const GROUP_TONE = { need: "indigo", want: "amber", saving: "green" };

export default function Categories() {
  const toast = useToast();
  const [kind, setKind] = useState("expense");
  const { data, loading, error, reload } = useFetch(
    () => api.get("/categories/", { params: { kind, include_inactive: 1 } }).then((r) => r.data),
    [kind]
  );
  const [showHidden, setShowHidden] = useState(false);
  const [dialog, setDialog] = useState(null); // {mode: "new"|"edit", parent?, item?}
  const [form, setForm] = useState({ name: "", group_tag: "", color: PALETTE[0] });
  const [formError, setFormError] = useState(null);

  const open = (next) => {
    setDialog(next);
    setFormError(null);
    const item = next.item;
    setForm({
      name: item?.name || "",
      group_tag: item?.group_tag || next.parent?.group_tag || "",
      color: item?.color || PALETTE[(data?.length || 0) % PALETTE.length],
    });
  };

  const save = async () => {
    try {
      const body = { name: form.name, group_tag: kind === "expense" ? form.group_tag || null : null };
      if (!dialog.parent && !(dialog.item && dialog.item.parent_id)) body.color = form.color;
      if (dialog.mode === "edit") await api.put(`/categories/${dialog.item.id}`, body);
      else await api.post("/categories/", { ...body, kind, parent_id: dialog.parent?.id || null });
      toast("Category saved");
      setDialog(null);
      reload();
    } catch (e) {
      setFormError(errMsg(e));
    }
  };

  const unhide = async (c) => {
    try {
      await api.post(`/categories/${c.id}/restore`);
      toast("Category is visible again");
      reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const all = data || [];
  const hiddenCount = all.reduce((n, c) => n + (c.is_active ? 0 : 1) + c.children.filter((s) => !s.is_active).length, 0);
  const tree = all
    .filter((c) => c.is_active || showHidden)
    .map((c) => ({ ...c, children: c.children.filter((s) => s.is_active || showHidden) }));

  const remove = async (c) => {
    const extra = c.children?.length ? ` and its ${c.children.length} subcategories` : "";
    if (!window.confirm(`Hide "${c.name}"${extra}? Existing transactions keep their category. You can unhide it later.`)) return;
    try {
      await api.delete(`/categories/${c.id}`);
      toast("Category hidden");
      reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const isMain = dialog && (dialog.mode === "new" ? !dialog.parent : !dialog.item.parent_id);

  return (
    <>
      <PageHeader
        title="Categories"
        subtitle="Main categories with subcategories, for expenses and for income"
        actions={<><ShowHidden checked={showHidden} onChange={setShowHidden} count={hiddenCount} /><Button onClick={() => open({ mode: "new" })}>+ Add category</Button></>}
      />

      <div className="mb-4 inline-flex rounded-lg bg-slate-200 p-1">
        {["expense", "income"].map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setKind(k)}
            className={`rounded-md px-4 py-1.5 text-sm font-medium capitalize ${kind === k ? "bg-white text-indigo-700 shadow" : "text-slate-600"}`}
          >
            {k}
          </button>
        ))}
      </div>

      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && tree.length === 0 ? (
        <Card><EmptyState>No {kind} categories yet.</EmptyState></Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {tree.map((c) => (
            <Card key={c.id} className={c.is_active ? "" : "opacity-60"}>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="h-3 w-3 rounded-full" style={{ background: c.color || "#94a3b8" }} />
                  <span className="font-semibold">{c.name}</span>{!c.is_active && <span className="text-xs text-slate-400">(hidden)</span>}
                  {c.group_tag && <Badge tone={GROUP_TONE[c.group_tag]}>{c.group_tag}</Badge>}
                </div>
                <div className="flex shrink-0 gap-1">
                  {c.is_active ? (
                    <>
                      <Button size="sm" variant="ghost" onClick={() => open({ mode: "new", parent: c })}>+ Sub</Button>
                      <Button size="sm" variant="ghost" onClick={() => open({ mode: "edit", item: c })}>Edit</Button>
                      <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(c)}>Hide</Button>
                    </>
                  ) : <Button size="sm" variant="secondary" onClick={() => unhide(c)}>Unhide</Button>}
                </div>
              </div>
              {c.children.length > 0 && (
                <ul className="mt-3 space-y-1 border-t border-slate-100 pt-2">
                  {c.children.map((s) => (
                    <li key={s.id} className="flex items-center justify-between rounded px-2 py-1 text-sm hover:bg-slate-50">
                      <span className={s.is_active ? "" : "text-slate-400"}>{s.name}{!s.is_active && " (hidden)"}</span>
                      <span className="flex gap-1">
                        {s.is_active ? (
                          <>
                            <Button size="sm" variant="ghost" onClick={() => open({ mode: "edit", item: s })}>Edit</Button>
                            <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(s)}>Hide</Button>
                          </>
                        ) : <Button size="sm" variant="secondary" onClick={() => unhide(s)}>Unhide</Button>}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={!!dialog}
        onClose={() => setDialog(null)}
        title={dialog?.mode === "edit" ? "Edit category" : dialog?.parent ? `New subcategory of ${dialog.parent.name}` : `New ${kind} category`}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}
      >
        <div className="space-y-4">
          <ErrorBox message={formError} />
          <Field label="Name">
            <input className={inputCls} value={form.name} maxLength={100} autoFocus onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          {kind === "expense" && (
            <Field label="Group" hint="Used for the needs / wants chart on the dashboard">
              <select className={inputCls} value={form.group_tag} onChange={(e) => setForm({ ...form, group_tag: e.target.value })}>
                {GROUPS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
              </select>
            </Field>
          )}
          {isMain && (
            <Field label="Color (charts)">
              <input type="color" className="h-10 w-20 cursor-pointer rounded border border-slate-300" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} />
            </Field>
          )}
        </div>
      </Modal>
    </>
  );
}
