import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api, getToken, setToken, setUnauthorizedHandler } from "./api.js";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(!!getToken());   // only wait if there is a saved token to check

  const clear = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(clear);
    if (!getToken()) return;
    api("/auth/me")
      .then(setUser)
      .catch(clear)
      .finally(() => setLoading(false));
  }, [clear]);

  async function login(email, password) {
    const t = await api("/auth/login", { method: "POST", body: { email, password } });
    setToken(t.access_token);
    setUser(await api("/auth/me"));
  }

  async function logout() {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {
      /* token may already be invalid */
    }
    clear();
  }

  return <AuthContext.Provider value={{ user, loading, login, logout }}>{children}</AuthContext.Provider>;
}

export const ROLE_LABEL = {
  student: "Student",
  coordinator: "Coordinator",
  supervisor: "Supervisor",
  panel_member: "Panel member",
  industry: "Industry partner",
};
