import { inputCls } from "./ui.jsx";

/** Dropdown of categories grouped by main category, with its subcategories inside. */
export default function CategorySelect({ tree, value, onChange, placeholder = "Choose a category", mainOnly = false }) {
  return (
    <select
      className={inputCls}
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
    >
      <option value="">{placeholder}</option>
      {tree.map((main) =>
        mainOnly || main.children.length === 0 ? (
          <option key={main.id} value={main.id}>
            {main.name}
          </option>
        ) : (
          <optgroup key={main.id} label={main.name}>
            <option value={main.id}>{main.name} (general)</option>
            {main.children.map((sub) => (
              <option key={sub.id} value={sub.id}>
                {sub.name}
              </option>
            ))}
          </optgroup>
        )
      )}
    </select>
  );
}
