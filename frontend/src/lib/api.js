import axios from "axios";

// Every call to the backend goes through this one file. For the mobile app you only change baseURL:
// set VITE_API_URL in frontend/.env, e.g. VITE_API_URL=https://your-server/api
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || "/api" });

// Later, for login (JWT), add the token here once:
// api.interceptors.request.use((cfg) => { cfg.headers.Authorization = `Bearer ${token}`; return cfg; });

export const errMsg = (e) => e?.response?.data?.error || e?.message || "Something went wrong";

/** Download a file from the API (Excel export / template). */
export async function download(url, fallbackName) {
  const res = await api.get(url, { responseType: "blob" });
  const disposition = res.headers["content-disposition"] || "";
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(res.data);
  link.download = match ? decodeURIComponent(match[1]) : fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(link.href);
}
