import { fr } from "@codegouvfr/react-dsfr";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Checkbox } from "@codegouvfr/react-dsfr/Checkbox";
import { RadioButtons } from "@codegouvfr/react-dsfr/RadioButtons";
import { Select } from "@codegouvfr/react-dsfr/Select";
import { ToggleSwitch } from "@codegouvfr/react-dsfr/ToggleSwitch";
import { CATEGORIES, CATEGORY_ORDER } from "../lib/categories";
import { useConfig } from "../lib/config";
import { downloadText } from "../lib/download";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { type Prefs, resetPrefs, sanitizePrefs, setPrefs, setSync, usePrefs, useSync } from "../lib/prefs";

interface SessionInfo {
  id: string;
  cree: number;
  vu: number;
  expire: number;
  courante: boolean;
}

const dateHeure = (t: number) =>
  new Date(t * 1000).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

/** Synchronisation des préférences et sessions ouvertes (authentification activée seulement). */
function CompteSection() {
  const sync = useSync();
  const [sessions, setSessions] = useState<SessionInfo[] | null>(null);
  const [message, setMessage] = useState("");
  const charger = useCallback(async () => {
    try {
      setSessions((await api<{ sessions: SessionInfo[] }>("/auth/sessions")).sessions);
    } catch {
      setSessions(null);
    }
  }, []);
  useEffect(() => {
    if (sync.available) void charger();
  }, [sync.available, charger]);
  if (!sync.available) return null;
  const basculer = async (on: boolean) => {
    if (!on && !window.confirm("Supprimer vos paramètres et votre dictionnaire personnel du serveur ? Ils restent dans ce navigateur.")) return;
    try {
      await setSync(on);
      setMessage(on ? "Synchronisation activée." : "Paramètres supprimés du serveur.");
    } catch {
      setMessage("L’opération a échoué ; réessayez.");
    }
  };
  const fermer = async (id: string | null) => {
    try {
      if (id) await api(`/auth/sessions/${id}`, { method: "DELETE" });
      else await api("/auth/sessions/fermer-autres", { method: "POST" });
      setMessage(id ? "Session fermée." : "Autres sessions fermées.");
    } catch {
      setMessage("L’opération a échoué ; réessayez.");
    }
    await charger();
  };
  return (
    <>
      <h2 className={fr.cx("fr-h5", "fr-mt-4w")}>Mon compte</h2>
      <ToggleSwitch
        label="Synchroniser mes paramètres entre mes appareils"
        helperText="Vos paramètres et votre dictionnaire personnel sont alors aussi enregistrés sur le serveur de l’instance, rattachés à votre compte. Les textes et documents analysés ne le sont jamais. Désactiver la synchronisation les supprime du serveur."
        checked={sync.active}
        onChange={(v) => void basculer(v)}
        showCheckedHint={false}
      />
      {sync.error && <p className={fr.cx("fr-error-text")}>{sync.error}</p>}
      <h3 className={fr.cx("fr-h6", "fr-mt-3w")}>Sessions ouvertes</h3>
      {sessions === null ? (
        <p>Liste des sessions indisponible.</p>
      ) : (
        <div className={fr.cx("fr-table")}>
          <table>
            <caption className={fr.cx("fr-sr-only")}>Sessions ouvertes avec votre compte</caption>
            <thead>
              <tr>
                <th scope="col">Ouverte le</th>
                <th scope="col">Dernière activité</th>
                <th scope="col">Expire le</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((x) => (
                <tr key={x.id}>
                  <td>{dateHeure(x.cree)}</td>
                  <td>{dateHeure(x.vu)}</td>
                  <td>{dateHeure(x.expire)}</td>
                  <td>
                    {x.courante ? (
                      <span className={fr.cx("fr-badge", "fr-badge--info", "fr-badge--sm")}>Cette session</span>
                    ) : (
                      <Button size="small" priority="secondary" onClick={() => void fermer(x.id)}>
                        Fermer
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {sessions && sessions.length > 1 && (
        <Button priority="secondary" iconId="fr-icon-logout-box-r-line" onClick={() => void fermer(null)}>
          Fermer toutes mes autres sessions
        </Button>
      )}
      <p role="status" className={fr.cx("fr-mt-2w")}>
        {message}
      </p>
    </>
  );
}

export function SettingsPage() {
  const prefs = usePrefs();
  const { config } = useConfig();
  const profile = config?.profiles.find((p) => p.id === prefs.profile);

  const importPrefs = async (f: File | undefined) => {
    if (!f) return;
    try {
      setPrefs(sanitizePrefs(JSON.parse(await f.text())));
      window.alert("Paramètres importés.");
    } catch {
      window.alert("Fichier de paramètres illisible.");
    }
  };

  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Paramètres</h1>
      <p>
        Vos paramètres et votre dictionnaire personnel sont conservés <strong>dans ce navigateur</strong> et
        accompagnent chaque demande d’analyse. Ils ne sont enregistrés sur le serveur que si vous activez la
        synchronisation (instances avec connexion).
      </p>

      <div className={fr.cx("fr-grid-row", "fr-grid-row--gutters")}>
        <div className={fr.cx("fr-col-12", "fr-col-md-6")}>
          <h2 className={fr.cx("fr-h5")}>Correction</h2>
          <Select
            label="Profil par défaut"
            hint={profile?.description}
            nativeSelectProps={{ value: prefs.profile, onChange: (e) => setPrefs({ profile: e.target.value }) }}
          >
            {config?.profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </Select>
          <RadioButtons
            legend="Orthographe de référence"
            hintText="Rectifications orthographiques de 1990 : « nénufar », « ognon », accents circonflexes facultatifs…"
            options={[
              { label: "Celle du profil", value: "" },
              { label: "Toutes variantes acceptées", value: "toutes" },
              { label: "Orthographe classique", value: "classique" },
              { label: "Orthographe rectifiée (1990)", value: "rectifiee" },
            ].map((o) => ({
              label: o.label,
              nativeInputProps: {
                value: o.value,
                checked: prefs.spellingVariant === o.value,
                onChange: () => setPrefs({ spellingVariant: o.value as Prefs["spellingVariant"] }),
              },
            }))}
          />
          <Checkbox
            legend="Catégories analysées"
            hintText="Décochez une catégorie pour ne plus la signaler, quel que soit le profil."
            options={CATEGORY_ORDER.map((c) => ({
              label: CATEGORIES[c].label,
              nativeInputProps: {
                checked: !prefs.disabledCategories.includes(c),
                onChange: () =>
                  setPrefs((p) => ({
                    disabledCategories: p.disabledCategories.includes(c)
                      ? p.disabledCategories.filter((x) => x !== c)
                      : [...p.disabledCategories, c],
                  })),
              },
            }))}
          />
        </div>

        <div className={fr.cx("fr-col-12", "fr-col-md-6")}>
          <h2 className={fr.cx("fr-h5")}>Éditeur</h2>
          <ToggleSwitch
            label="Analyse automatique pendant la saisie"
            checked={prefs.autoCheck}
            onChange={(v) => setPrefs({ autoCheck: v })}
            className={fr.cx("fr-mb-3w")}
          />
          <Select
            label="Délai avant analyse automatique"
            nativeSelectProps={{ value: String(prefs.debounceMs), onChange: (e) => setPrefs({ debounceMs: Number(e.target.value) }) }}
          >
            <option value="500">0,5 seconde</option>
            <option value="800">0,8 seconde</option>
            <option value="1500">1,5 seconde</option>
            <option value="3000">3 secondes</option>
          </Select>
          <ToggleSwitch
            label="Correcteur orthographique du navigateur"
            helperText="Désactivé par défaut pour éviter des soulignements contradictoires. Certains navigateurs transmettent le texte à un service distant lorsque leur correcteur « amélioré » est activé."
            checked={prefs.browserSpellcheck}
            onChange={(v) => setPrefs({ browserSpellcheck: v })}
            className={fr.cx("fr-mb-3w")}
          />
          <Select
            label="Taille du texte dans l’éditeur"
            nativeSelectProps={{ value: String(prefs.fontSize), onChange: (e) => setPrefs({ fontSize: Number(e.target.value) }) }}
          >
            {[15, 17, 19, 22, 26].map((s) => (
              <option key={s} value={s}>
                {s} pixels
              </option>
            ))}
          </Select>
        </div>
      </div>

      <h2 className={fr.cx("fr-h5", "fr-mt-4w")}>Règles ignorées</h2>
      {prefs.ignoredRules.length === 0 ? (
        <p>Aucune règle ignorée. Utilisez « Ignorer cette règle » sur un signalement.</p>
      ) : (
        <ul className="plain-list">
          {prefs.ignoredRules.map((r) => (
            <li key={r.id}>
              <code>{r.id}</code> — {r.label}{" "}
              <Button
                size="small"
                priority="tertiary no outline"
                onClick={() => setPrefs((p) => ({ ignoredRules: p.ignoredRules.filter((x) => x.id !== r.id) }))}
              >
                Réactiver<span className="sr-only"> la règle {r.id}</span>
              </Button>
            </li>
          ))}
        </ul>
      )}

      <h2 className={fr.cx("fr-h5", "fr-mt-4w")}>Mots ignorés</h2>
      {prefs.ignoredWords.length === 0 ? (
        <p>Aucun mot ignoré.</p>
      ) : (
        <ul className="tag-list">
          {prefs.ignoredWords.map((w) => (
            <li key={w}>
              <button
                type="button"
                className={fr.cx("fr-tag", "fr-tag--dismiss")}
                aria-label={`Ne plus ignorer « ${w} »`}
                onClick={() => setPrefs((p) => ({ ignoredWords: p.ignoredWords.filter((x) => x !== w) }))}
              >
                {w}
              </button>
            </li>
          ))}
        </ul>
      )}

      <CompteSection />

      <h2 className={fr.cx("fr-h5", "fr-mt-4w")}>Sauvegarde des paramètres</h2>
      <ul className={fr.cx("fr-btns-group", "fr-btns-group--inline-md", "fr-btns-group--icon-left")}>
        <li>
          <Button
            priority="secondary"
            iconId="fr-icon-download-line"
            onClick={() => downloadText(JSON.stringify(prefs, null, 2), "parametres-correcteur.json", "application/json")}
          >
            Exporter mes paramètres
          </Button>
        </li>
        <li>
          <label className={fr.cx("fr-btn", "fr-btn--secondary", "fr-icon-upload-line", "fr-btn--icon-left")}>
            Importer des paramètres
            <input type="file" accept=".json,application/json" hidden onChange={(e) => void importPrefs(e.target.files?.[0])} />
          </label>
        </li>
        <li>
          <Button
            priority="tertiary"
            iconId="fr-icon-refresh-line"
            onClick={() => {
              if (window.confirm("Rétablir tous les paramètres par défaut et vider le dictionnaire personnel ?")) resetPrefs();
            }}
          >
            Tout réinitialiser
          </Button>
        </li>
      </ul>
    </div>
  );
}
