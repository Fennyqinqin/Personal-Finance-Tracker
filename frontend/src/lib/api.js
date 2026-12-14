import axios from "axios";
import { getToken, signOut } from "./auth";

// Every call to the backend goes through this one file. For the mobile app you only change baseURL:
// set VITE_API_URL in frontend/.env, e.g. VITE_API_URL=https://your-server/api
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || "/api" });

// Login: send the saved token with every request; a 401 from the server means "sign in again".
api.interceptors.request.use((cfg) => {
  const token = getToken();
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});
api.interceptors.response.use(
  (r) => r,
  (e) => {
    const url = e?.config?.url || "";
    if (e?.response?.status === 401 && !url.includes("/auth/login")) signOut();
    return Promise.reject(e);
  }
);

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
