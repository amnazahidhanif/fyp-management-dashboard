// One place that talks to the FastAPI backend.
const BASE = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const TOKEN_KEY = "fyp_token";

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

// FastAPI sends errors as {detail: "text"} or, for bad input, {detail: [{loc, msg}, ...]}
function errorText(data, status) {
  const d = data && data.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d
      .map((e) => {
        const field = Array.isArray(e.loc) ? e.loc[e.loc.length - 1] : "";
        return field && field !== "body" ? `${field}: ${e.msg}` : e.msg;
      })
      .join(". ");
  }
  return `Something went wrong (error ${status})`;
}

let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn);

async function send(path, { method = "GET", body, form, blob = false } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload;
  if (form) payload = form;                          // the browser sets the multipart header itself
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body: payload });
  } catch {
    throw new Error("Cannot reach the server. Is the backend running on " + BASE + " ?");
  }
  if (res.ok && blob) return res.blob();
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* no body */
  }
  if (!res.ok) {
    // a 401 on a protected call means the session ended; the login call itself also returns 401 for a wrong password
    if (res.status === 401 && token && !path.startsWith("/auth/login")) onUnauthorized();
    throw new Error(errorText(data, res.status));
  }
  return data;
}

export const api = (path, opts) => send(path, opts);
export const apiForm = (path, form) => send(path, { method: "POST", form });
export const apiBlob = (path) => send(path, { blob: true });
