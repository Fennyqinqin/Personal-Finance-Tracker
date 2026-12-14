// The sign-in token lives in this browser only (localStorage). Wrapped in try/catch: it can be blocked.
const KEY = "finance_token";

export const getToken = () => {
  try { return localStorage.getItem(KEY) || ""; } catch { return ""; }
};
export const setToken = (token) => {
  try { token ? localStorage.setItem(KEY, token) : localStorage.removeItem(KEY); } catch { /* ignore */ }
};
export const signOut = () => {
  setToken("");
  window.dispatchEvent(new Event("finance-signed-out"));
};
