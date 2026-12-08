import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Badge } from "@codegouvfr/react-dsfr/Badge";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Checkbox } from "@codegouvfr/react-dsfr/Checkbox";
import { Input } from "@codegouvfr/react-dsfr/Input";
import { Select } from "@codegouvfr/react-dsfr/Select";
import { ToggleSwitch } from "@codegouvfr/react-dsfr/ToggleSwitch";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, SESSION_ADMIN, adminHeaders, api } from "../api";
import { useAuth } from "../lib/auth";
import { useConfig } from "../lib/config";
import type { DictionaryInfo } from "../types";

interface Status {
  version: string;
  python: string;
  sandbox?: { mode: string; landlock_abi: number; files: boolean; network: boolean; signals: boolean };
  engines: Record<string, { ok: boolean; version?: string; enabled: boolean; detail?: string }>;
  limits: Record<string, number>;
  features: Record<string, boolean>;
  work_disk: { total: number; free: number } | null;
  jobs: { total: number; par_statut: Record<string, number>; file_attente: number } | null;
}

const TOKEN_KEY = "correcteur.admin";  // nom de clé de stockage local (secret-factice)
const LIMIT_LABELS: Record<string, string> = {
  max_text_chars: "Taille maximale d’un texte (caractères)",
  max_upload_mb: "Taille maximale d’un fichier (Mo)",
  max_concurrent_jobs: "Traitements documentaires simultanés",
  job_retention_minutes: "Conservation des documents (minutes)",
  job_timeout_s: "Durée maximale d’un traitement (secondes)",
};

function gb(n: number) {
  return `${(n / 1024 ** 3).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} Go`;
}

interface SessionsStats {
  authentification: boolean;
  sessions_actives: number;
  comptes_connectes: number;
  comptes_bloques: number;
  comptes_synchronises: number;
}

/** Sessions et comptes : nombres seulement ; un compte n'est désigné que par l'identifiant saisi. */
function SessionsAdmin({ token }: { token: string }) {
  const [stats, setStats] = useState<SessionsStats | null>(null);
  const [ident, setIdent] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const H = adminHeaders(token);
  const load = useCallback(() => {
    api<SessionsStats>("/admin/sessions", { headers: adminHeaders(token) }).then(setStats).catch(() => setStats(null));
  }, [token]);
  useEffect(load, [load]);
  if (!stats?.authentification) return null;
  const call = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      setMsg({ ok: true, text: ok });
      load();
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  };
  const compte = (action: "desactiver" | "reactiver") => (e: FormEvent) => {
    e.preventDefault();
    const nom = ident.trim();
    if (!nom) return;
    void call(
      () => api(`/admin/comptes/${action}`, { method: "POST", headers: H, body: JSON.stringify({ identifiant: nom }) }),
      action === "desactiver" ? "Compte désactivé : ses sessions sont fermées." : "Demande de réactivation traitée.",
    );
  };
  return (
    <section className={fr.cx("fr-mt-4w")}>
      <h2 className={fr.cx("fr-h5")}>Sessions et comptes</h2>
      <p>
        Sessions actives : {stats.sessions_actives} ({stats.comptes_connectes} comptes) · comptes désactivés :{" "}
        {stats.comptes_bloques} · comptes avec préférences synchronisées : {stats.comptes_synchronises}. Les comptes
        ne sont conservés que sous forme d’empreinte : aucune liste d’identités n’est tenue.
      </p>
      <Button
        priority="secondary"
        iconId="fr-icon-logout-box-r-line"
        onClick={() => {
          if (window.confirm("Fermer toutes les sessions ? Chaque utilisateur devra se reconnecter."))
            void call(() => api("/admin/sessions/fermer-toutes", { method: "POST", headers: H }), "Toutes les sessions sont fermées.");
        }}
      >
        Fermer toutes les sessions
      </Button>
      <form className={fr.cx("fr-mt-3w") + " narrow-form"} onSubmit={compte("desactiver")}>
        <Input
          label="Identifiant du compte"
          hintText="Identifiant de connexion (annuaire) ou identifiant « sub » du fournisseur d’identité."
          nativeInputProps={{ value: ident, onChange: (e) => setIdent(e.target.value), autoComplete: "off" }}
        />
        <ul className={fr.cx("fr-btns-group", "fr-btns-group--inline-md")}>
          <li>
            <Button type="submit">Désactiver le compte</Button>
          </li>
          <li>
            <Button type="button" priority="secondary" onClick={(e) => compte("reactiver")(e as unknown as FormEvent)}>
              Réactiver le compte
            </Button>
          </li>
        </ul>
      </form>
      {msg && <Alert severity={msg.ok ? "success" : "error"} small description={msg.text} className="fr-mt-2w" />}
    </section>
  );
}

function DictionaryAdmin({ token, profiles }: { token: string; profiles: { id: string; label: string }[] }) {
  const [dicts, setDicts] = useState<DictionaryInfo[]>([]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [newDict, setNewDict] = useState({ id: "", label: "", description: "" });
  const [entry, setEntry] = useState({ dict: "", term: "", status: "autorise", replacement: "", note: "" });
  const load = useCallback(() => {
    api<DictionaryInfo[]>("/dictionaries").then(setDicts).catch(() => {});
  }, []);
  useEffect(load, [load]);
  const call = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      setMsg({ ok: true, text: ok });
      load();
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  };
  const H = adminHeaders(token);
  const create = (e: FormEvent) => {
    e.preventDefault();
    void call(
      () => api("/admin/dictionaries", { method: "POST", headers: H, body: JSON.stringify({ ...newDict, profiles: [] }) }),
      `Dictionnaire « ${newDict.label} » créé.`,
    ).then(() => setNewDict({ id: "", label: "", description: "" }));
  };
  const addEntry = (e: FormEvent) => {
    e.preventDefault();
    const { dict, ...item } = entry;
    void call(
      () => api(`/admin/dictionaries/${encodeURIComponent(dict)}/entries`, { method: "POST", headers: H, body: JSON.stringify([item]) }),
      `« ${item.term} » ajouté.`,
    ).then(() => setEntry((x) => ({ ...x, term: "", replacement: "", note: "" })));
  };
  const importFile = (d: DictionaryInfo, f: File | undefined) => {
    if (!f) return;
    const body = new FormData();
    body.append("file", f);
    void call(() => api(`/admin/dictionaries/${encodeURIComponent(d.id)}/import`, { method: "POST", headers: H, body }), "Import terminé.");
  };
  return (
    <section aria-labelledby="adm-dicos" className="fr-mt-4w">
      <h2 className={fr.cx("fr-h4")} id="adm-dicos">
        Dictionnaires de l’instance
      </h2>
      {msg && <Alert small severity={msg.ok ? "success" : "error"} description={msg.text} closable onClose={() => setMsg(null)} className="fr-mb-2w" />}
      {dicts.map((d) => (
        <div key={d.id} className="dico-card fr-mb-3w">
          <h3 className={fr.cx("fr-h6", "fr-mb-1w")}>
            {d.label} <code className={fr.cx("fr-text--xs")}>{d.id}</code> {d.builtin && <Badge small>fourni</Badge>}
          </h3>
          <p className={fr.cx("fr-text--sm")}>{d.count ?? 0} entrées</p>
          <ToggleSwitch
            label="Actif"
            checked={d.enabled}
            onChange={(v) =>
              void call(
                () => api(`/admin/dictionaries/${encodeURIComponent(d.id)}`, { method: "PATCH", headers: H, body: JSON.stringify({ enabled: v }) }),
                v ? "Dictionnaire activé." : "Dictionnaire désactivé.",
              )
            }
          />
          <Checkbox
            small
            orientation="horizontal"
            legend="Profils qui l’utilisent"
            options={profiles.map((p) => ({
              label: p.label,
              nativeInputProps: {
                checked: d.profiles.includes(p.id),
                onChange: () => {
                  const next = d.profiles.includes(p.id) ? d.profiles.filter((x) => x !== p.id) : [...d.profiles, p.id];
                  void call(
                    () => api(`/admin/dictionaries/${encodeURIComponent(d.id)}`, { method: "PATCH", headers: H, body: JSON.stringify({ profiles: next }) }),
                    "Profils mis à jour.",
                  );
                },
              },
            }))}
          />
          <ul className={fr.cx("fr-btns-group", "fr-btns-group--inline", "fr-btns-group--sm")}>
            <li>
              <label className={fr.cx("fr-btn", "fr-btn--sm", "fr-btn--secondary")}>
                Importer des entrées
                <input type="file" accept=".txt,.csv,.json,.dic" hidden onChange={(e) => importFile(d, e.target.files?.[0])} />
              </label>
            </li>
            <li>
              <a className={fr.cx("fr-btn", "fr-btn--sm", "fr-btn--tertiary")} href={`/api/v1/dictionaries/${encodeURIComponent(d.id)}/export?fmt=json`} download>
                Exporter (JSON)
              </a>
            </li>
            {!d.builtin && (
              <li>
                <Button
                  size="small"
                  priority="tertiary"
                  iconId="fr-icon-delete-line"
                  onClick={() => {
                    if (window.confirm(`Supprimer définitivement le dictionnaire « ${d.label} » ?`))
                      void call(() => api(`/admin/dictionaries/${encodeURIComponent(d.id)}`, { method: "DELETE", headers: H }), "Dictionnaire supprimé.");
                  }}
                >
                  Supprimer
                </Button>
              </li>
            )}
          </ul>
        </div>
      ))}

      <div className={fr.cx("fr-grid-row", "fr-grid-row--gutters")}>
        <form onSubmit={addEntry} className={fr.cx("fr-col-12", "fr-col-md-6")}>
          <h3 className={fr.cx("fr-h6")}>Ajouter une entrée</h3>
          <Select label="Dictionnaire" nativeSelectProps={{ value: entry.dict, required: true, onChange: (e) => setEntry({ ...entry, dict: e.target.value }) }}>
            <option value="" disabled>
              Choisir
            </option>
            {dicts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.label}
              </option>
            ))}
          </Select>
          <Input label="Terme" nativeInputProps={{ value: entry.term, required: true, onChange: (e) => setEntry({ ...entry, term: e.target.value }) }} />
          <Select label="Statut" nativeSelectProps={{ value: entry.status, onChange: (e) => setEntry({ ...entry, status: e.target.value }) }}>
            <option value="autorise">Autorisé</option>
            <option value="deconseille">Déconseillé</option>
          </Select>
          {entry.status === "deconseille" && (
            <Input label="Remplacement" nativeInputProps={{ value: entry.replacement, onChange: (e) => setEntry({ ...entry, replacement: e.target.value }) }} />
          )}
          <Input label="Note (facultatif)" nativeInputProps={{ value: entry.note, onChange: (e) => setEntry({ ...entry, note: e.target.value }) }} />
          <Button type="submit">Ajouter</Button>
        </form>
        <form onSubmit={create} className={fr.cx("fr-col-12", "fr-col-md-6")}>
          <h3 className={fr.cx("fr-h6")}>Nouveau dictionnaire</h3>
          <Input
            label="Identifiant"
            hintText="Lettres minuscules, chiffres et tirets."
            nativeInputProps={{ value: newDict.id, required: true, pattern: "[a-z0-9][a-z0-9-]{1,40}", onChange: (e) => setNewDict({ ...newDict, id: e.target.value }) }}
          />
          <Input label="Nom" nativeInputProps={{ value: newDict.label, required: true, onChange: (e) => setNewDict({ ...newDict, label: e.target.value }) }} />
          <Input label="Description" nativeInputProps={{ value: newDict.description, onChange: (e) => setNewDict({ ...newDict, description: e.target.value }) }} />
          <Button type="submit">Créer</Button>
        </form>
      </div>
    </section>
  );
}

export function AdminPage() {
  const { config, reload } = useConfig();
  const { session } = useAuth();
  const [token, setToken] = useState(() => (session?.admin ? SESSION_ADMIN : (sessionStorage.getItem(TOKEN_KEY) ?? "")));
  useEffect(() => {
    if (session?.admin && !token) setToken(SESSION_ADMIN);
  }, [session, token]);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState<Status | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!token) return;
    api<Status>("/admin/status", { headers: adminHeaders(token) })
      .then((s) => {
        setStatus(s);
        setErr(null);
      })
      .catch((e: ApiError) => {
        setStatus(null);
        setErr(e.status === 401 || e.status === 403 ? "Jeton refusé ou administration désactivée sur cette instance." : e.message);
        if (e.status === 401 || e.status === 403) {
          sessionStorage.removeItem(TOKEN_KEY);
          setToken("");
        }
      });
  }, [token]);
  useEffect(load, [load]);

  const login = (e: FormEvent) => {
    e.preventDefault();
    sessionStorage.setItem(TOKEN_KEY, input);
    setToken(input);
    setInput("");
  };

  const toggleEngine = async (name: string, enabled: boolean) => {
    try {
      await api(`/admin/engines/${name}`, { method: "PUT", headers: adminHeaders(token), body: JSON.stringify({ enabled }) });
      load();
      reload();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Administration</h1>
      {!token ? (
        <form onSubmit={login} className="narrow-form">
          <p>
            L’administration est protégée par le jeton défini par la variable <code>ADMIN_TOKEN</code> (ou le secret
            <code> ADMIN_TOKEN_FILE</code>). Le jeton est conservé dans cet onglet seulement.
          </p>
          <Input label="Jeton d’administration" nativeInputProps={{ type: "password", value: input, onChange: (e) => setInput(e.target.value), autoComplete: "off", required: true }} />
          <Button type="submit">Se connecter</Button>
          {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
        </form>
      ) : (
        <>
          <Button
            size="small"
            priority="tertiary"
            iconId="fr-icon-logout-box-r-line"
            onClick={() => {
              sessionStorage.removeItem(TOKEN_KEY);
              setToken("");
              setStatus(null);
            }}
          >
            Se déconnecter
          </Button>
          {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
          {status && (
            <>
              <section aria-labelledby="adm-etat" className="fr-mt-3w">
                <h2 className={fr.cx("fr-h4")} id="adm-etat">
                  État de l’instance
                </h2>
                <p>
                  Version {status.version} · Python {status.python}
                  {status.work_disk && ` · espace de travail : ${gb(status.work_disk.free)} libres sur ${gb(status.work_disk.total)}`}
                </p>
                {status.sandbox && (
                  <p>
                    Confinement du traitement des documents :{" "}
                    {status.sandbox.files
                      ? `actif (Landlock ${status.sandbox.landlock_abi} : fichiers${status.sandbox.network ? ", réseau" : ""}${status.sandbox.signals ? ", signaux" : ""})`
                      : status.sandbox.mode === "desactive"
                        ? "désactivé par la configuration"
                        : "indisponible sur ce noyau (limites de ressources seules)"}
                  </p>
                )}
                <div className={fr.cx("fr-table", "fr-table--sm")}>
                  <table>
                    <caption>Moteurs linguistiques</caption>
                    <thead>
                      <tr>
                        <th scope="col">Moteur</th>
                        <th scope="col">Version</th>
                        <th scope="col">État</th>
                        <th scope="col">Activation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(status.engines).map(([name, e]) => (
                        <tr key={name}>
                          <td>{name === "languagetool" ? "LanguageTool" : name === "grammalecte" ? "Grammalecte" : name}</td>
                          <td>{e.version ?? "—"}</td>
                          <td>
                            <Badge small severity={e.ok ? "success" : "error"}>
                              {e.ok ? "disponible" : "indisponible"}
                            </Badge>
                          </td>
                          <td>
                            <ToggleSwitch
                              label={`Activer ${name}`}
                              showCheckedHint
                              checked={e.enabled}
                              onChange={(v) => void toggleEngine(name, v)}
                              classes={{ label: "sr-only" }}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {status.jobs && (
                  <p>
                    Documents en mémoire : {status.jobs.total} (en file : {status.jobs.file_attente}). Aucune statistique
                    ne contient de texte d’utilisateur.
                  </p>
                )}
                <div className={fr.cx("fr-table", "fr-table--sm")}>
                  <table>
                    <caption>Limites (variables d’environnement, voir docs/ADMINISTRATION.md)</caption>
                    <tbody>
                      {Object.entries(status.limits).map(([k, v]) => (
                        <tr key={k}>
                          <th scope="row">{LIMIT_LABELS[k] ?? k}</th>
                          <td>{v.toLocaleString("fr-FR")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
              <SessionsAdmin token={token} />
              <DictionaryAdmin token={token} profiles={config?.profiles ?? []} />
            </>
          )}
        </>
      )}
    </div>
  );
}
