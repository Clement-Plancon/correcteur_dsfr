import { fr } from "@codegouvfr/react-dsfr";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Checkbox } from "@codegouvfr/react-dsfr/Checkbox";
import { RadioButtons } from "@codegouvfr/react-dsfr/RadioButtons";
import { Select } from "@codegouvfr/react-dsfr/Select";
import { ToggleSwitch } from "@codegouvfr/react-dsfr/ToggleSwitch";
import { CATEGORIES, CATEGORY_ORDER } from "../lib/categories";
import { useConfig } from "../lib/config";
import { downloadText } from "../lib/download";
import { DEFAULT_PREFS, type Prefs, resetPrefs, setPrefs, usePrefs } from "../lib/prefs";

export function SettingsPage() {
  const prefs = usePrefs();
  const { config } = useConfig();
  const profile = config?.profiles.find((p) => p.id === prefs.profile);

  const importPrefs = async (f: File | undefined) => {
    if (!f) return;
    try {
      const data = JSON.parse(await f.text());
      const clean: Partial<Prefs> = {};
      for (const k of Object.keys(DEFAULT_PREFS) as (keyof Prefs)[]) {
        if (k in data && typeof data[k] === typeof DEFAULT_PREFS[k]) (clean as Record<string, unknown>)[k] = data[k];
      }
      setPrefs(clean);
      window.alert("Paramètres importés.");
    } catch {
      window.alert("Fichier de paramètres illisible.");
    }
  };

  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Paramètres</h1>
      <p>
        Vos paramètres et votre dictionnaire personnel sont conservés <strong>uniquement dans ce navigateur</strong>.
        Ils accompagnent chaque demande d’analyse mais ne sont jamais enregistrés sur le serveur.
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
