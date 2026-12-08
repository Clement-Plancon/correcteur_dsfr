import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { api } from "../api";
import { initSync } from "./prefs";

export interface AuthSession {
  mode: "aucune" | "oidc" | "ldap";
  connecte: boolean;
  nom: string | null;
  admin: boolean;
}

export const AUTH_EVENT = "correcteur:connexion-requise";

const Ctx = createContext<{
  session: AuthSession | null;
  reload(): Promise<void>;
}>({
  session: null,
  reload: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null);
  const reload = useCallback(async () => {
    try {
      const s = await api<AuthSession>("/auth/session");
      setSession(s);
      void initSync(s.mode !== "aucune" && s.connecte);
    } catch {
      setSession({ mode: "aucune", connecte: true, nom: null, admin: false });
    }
  }, []);
  useEffect(() => {
    void reload();
    const on = () => void reload();
    window.addEventListener(AUTH_EVENT, on);
    return () => window.removeEventListener(AUTH_EVENT, on);
  }, [reload]);
  return <Ctx.Provider value={{ session, reload }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  return useContext(Ctx);
}
