import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { getConfig } from "../api";
import type { InstanceConfig } from "../types";

interface Ctx {
  config: InstanceConfig | null;
  error: string | null;
  reload(): void;
}

const ConfigContext = createContext<Ctx>({ config: null, error: null, reload: () => {} });

export function ConfigProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<InstanceConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => {
    getConfig()
      .then((c) => {
        setConfig(c);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(reload, [reload]);
  return <ConfigContext.Provider value={{ config, error, reload }}>{children}</ConfigContext.Provider>;
}

export function useConfig() {
  return useContext(ConfigContext);
}
