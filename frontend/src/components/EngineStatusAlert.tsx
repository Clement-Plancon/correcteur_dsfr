import { Alert } from "@codegouvfr/react-dsfr/Alert";
import type { EngineStatus } from "../types";

/** Avertit lorsque l'analyse a été produite en mode dégradé (moteur indisponible). */
export function EngineStatusAlert({ engines, degraded }: { engines: EngineStatus[]; degraded: boolean }) {
  if (!degraded) return null;
  const down = engines.filter((e) => e.status === "indisponible" || e.status === "erreur");
  return (
    <Alert
      severity="warning"
      small
      className="fr-mb-2w"
      description={
        <>
          Analyse partielle : {down.map((e) => e.label).join(", ") || "un moteur"}{" "}
          {down.length > 1 ? "n’ont pas répondu" : "n’a pas répondu"}. Les erreurs que ce moteur aurait détectées
          peuvent manquer. Relancez l’analyse dans quelques instants.
        </>
      }
    />
  );
}
