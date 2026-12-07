import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Input } from "@codegouvfr/react-dsfr/Input";
import { type FormEvent, useState } from "react";
import { api } from "../api";
import { useAuth } from "../lib/auth";

const MESSAGES: Record<string, string> = {
  refusee: "La connexion a été refusée ou a expiré. Recommencez.",
  indisponible: "Le fournisseur d’identité n’est pas joignable pour le moment.",
};

export function LoginPage() {
  const { session, reload } = useAuth();
  const [id, setId] = useState("");
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(() => {
    const k = new URLSearchParams(window.location.search).get("connexion");
    return k ? (MESSAGES[k] ?? null) : null;
  });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/auth/ldap", {
        method: "POST",
        body: JSON.stringify({ identifiant: id, mot_de_passe: pw }),
      });
      setPw("");
      await reload();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={fr.cx("fr-container", "fr-pt-6w")}>
      <div className={fr.cx("fr-grid-row", "fr-grid-row--center")}>
        <div className={fr.cx("fr-col-12", "fr-col-md-8", "fr-col-lg-6")}>
          <h1 className={fr.cx("fr-h3")}>Connexion</h1>
          <p>
            L’accès à ce correcteur est réservé aux agents de l’organisation.
          </p>
          {err && (
            <Alert
              severity="error"
              small
              description={err}
              className={fr.cx("fr-mb-3w")}
            />
          )}
          {session?.mode === "oidc" ? (
            <Button
              linkProps={{ href: "/api/v1/auth/oidc" }}
              iconId="fr-icon-account-circle-line"
            >
              Se connecter avec le compte de l’organisation
            </Button>
          ) : (
            <form onSubmit={submit}>
              <Input
                label="Identifiant"
                nativeInputProps={{
                  value: id,
                  onChange: (e) => setId(e.target.value),
                  autoComplete: "username",
                  required: true,
                }}
              />
              <Input
                label="Mot de passe"
                nativeInputProps={{
                  type: "password",
                  value: pw,
                  onChange: (e) => setPw(e.target.value),
                  autoComplete: "current-password",
                  required: true,
                }}
              />
              <Button type="submit" disabled={busy || !id || !pw}>
                Se connecter
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
