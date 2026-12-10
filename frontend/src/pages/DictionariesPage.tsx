import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Badge } from "@codegouvfr/react-dsfr/Badge";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Input } from "@codegouvfr/react-dsfr/Input";
import { Select } from "@codegouvfr/react-dsfr/Select";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { downloadText } from "../lib/download";
import { setPrefs, usePrefs } from "../lib/prefs";
import type { DictionaryEntry, DictionaryInfo } from "../types";

interface EntryRow extends DictionaryEntry {
  id: number;
}

function toCsv(entries: DictionaryEntry[]): string {
  const esc = (s: string) => (/[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  return ["terme;statut;remplacement;note", ...entries.map((e) => [e.term, e.status, e.replacement, e.note].map(esc).join(";"))].join(
    "\n",
  );
}

function PersonalDictionary() {
  const prefs = usePrefs();
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState<"autorise" | "deconseille">("autorise");
  const [replacement, setReplacement] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [filter, setFilter] = useState("");

  const add = (e: FormEvent) => {
    e.preventDefault();
    const t = term.trim();
    if (!t) return;
    setPrefs((p) => ({
      personalDictionary: [
        ...p.personalDictionary.filter((x) => x.term !== t),
        { term: t, status, replacement: status === "deconseille" ? replacement.trim() : "", note: "" },
      ],
    }));
    setTerm("");
    setReplacement("");
    setMsg({ ok: true, text: `« ${t} » ajouté.` });
  };

  const importFile = async (f: File | undefined) => {
    if (!f) return;
    const body = new FormData();
    body.append("file", f);
    try {
      const entries = await api<DictionaryEntry[]>("/dictionaries/parse", { method: "POST", body });
      setPrefs((p) => {
        const map = new Map(p.personalDictionary.map((e) => [e.term, e]));
        for (const e of entries) map.set(e.term, e);
        return { personalDictionary: [...map.values()] };
      });
      setMsg({ ok: true, text: `${entries.length} entrée(s) importée(s).` });
    } catch (x) {
      setMsg({ ok: false, text: (x as Error).message });
    }
  };

  const list = prefs.personalDictionary.filter((e) => !filter || e.term.toLowerCase().includes(filter.toLowerCase()));
  return (
    <section aria-labelledby="dico-perso" className="fr-mb-6w">
      <h2 className={fr.cx("fr-h4")} id="dico-perso">
        Mon dictionnaire personnel ({prefs.personalDictionary.length})
      </h2>
      <p>
        Les mots <strong>autorisés</strong> ne sont plus signalés comme fautes d’orthographe ; les accords et la
        grammaire autour d’eux restent vérifiés. Les termes <strong>déconseillés</strong> sont signalés avec le
        remplacement indiqué. Ce dictionnaire est conservé dans ce navigateur uniquement.
      </p>
      <form onSubmit={add} className="dico-form">
        <Input label="Terme" nativeInputProps={{ value: term, onChange: (e) => setTerm(e.target.value), required: true, maxLength: 200, spellCheck: false }} />
        <Select label="Statut" nativeSelectProps={{ value: status, onChange: (e) => setStatus(e.target.value as typeof status) }}>
          <option value="autorise">Autorisé</option>
          <option value="deconseille">Déconseillé</option>
        </Select>
        {status === "deconseille" && (
          <Input label="Remplacement proposé" nativeInputProps={{ value: replacement, onChange: (e) => setReplacement(e.target.value), maxLength: 200 }} />
        )}
        <Button type="submit" iconId="fr-icon-add-line">
          Ajouter
        </Button>
      </form>
      {msg && <Alert small severity={msg.ok ? "success" : "error"} description={msg.text} className="fr-mt-2w" closable onClose={() => setMsg(null)} />}
      <ul className={fr.cx("fr-btns-group", "fr-btns-group--inline-md", "fr-btns-group--sm", "fr-btns-group--icon-left", "fr-mt-2w")}>
        <li>
          <label className={fr.cx("fr-btn", "fr-btn--sm", "fr-btn--secondary", "fr-icon-upload-line", "fr-btn--icon-left")}>
            Importer (TXT, CSV, JSON)
            <input type="file" accept=".txt,.csv,.json,.dic" hidden onChange={(e) => void importFile(e.target.files?.[0])} />
          </label>
        </li>
        <li>
          <Button size="small" priority="secondary" iconId="fr-icon-download-line" disabled={!prefs.personalDictionary.length} onClick={() => downloadText(toCsv(prefs.personalDictionary), "dictionnaire-personnel.csv", "text/csv;charset=utf-8")}>
            Exporter en CSV
          </Button>
        </li>
        <li>
          <Button size="small" priority="secondary" iconId="fr-icon-download-line" disabled={!prefs.personalDictionary.length} onClick={() => downloadText(JSON.stringify(prefs.personalDictionary, null, 1), "dictionnaire-personnel.json", "application/json")}>
            Exporter en JSON
          </Button>
        </li>
      </ul>
      {prefs.personalDictionary.length > 10 && (
        <Input label="Filtrer" nativeInputProps={{ value: filter, onChange: (e) => setFilter(e.target.value), type: "search" }} />
      )}
      {list.length > 0 && (
        <div className={fr.cx("fr-table", "fr-table--sm")}>
          <table>
            <caption className="sr-only">Entrées du dictionnaire personnel</caption>
            <thead>
              <tr>
                <th scope="col">Terme</th>
                <th scope="col">Statut</th>
                <th scope="col">Remplacement</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {list.map((e) => (
                <tr key={e.term}>
                  <td>{e.term}</td>
                  <td>{e.status === "autorise" ? "Autorisé" : "Déconseillé"}</td>
                  <td>{e.replacement}</td>
                  <td>
                    <Button
                      size="small"
                      priority="tertiary no outline"
                      iconId="fr-icon-delete-line"
                      onClick={() => setPrefs((p) => ({ personalDictionary: p.personalDictionary.filter((x) => x.term !== e.term) }))}
                    >
                      Supprimer<span className="sr-only"> « {e.term} »</span>
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function InstanceDictionary({ d }: { d: DictionaryInfo }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<EntryRow[] | null>(null);
  useEffect(() => {
    if (!open) return;
    const t = window.setTimeout(() => {
      api<{ items: EntryRow[]; total: number }>(`/dictionaries/${encodeURIComponent(d.id)}/entries?limit=500&search=${encodeURIComponent(search)}`)
        .then((r) => setRows(r.items))
        .catch(() => setRows([]));
    }, 250);
    return () => window.clearTimeout(t);
  }, [open, search, d.id]);
  return (
    <div className="dico-card fr-mb-3w">
      <h3 className={fr.cx("fr-h6", "fr-mb-1w")}>
        {d.label} {!d.enabled && <Badge small>désactivé</Badge>}
      </h3>
      <p className={fr.cx("fr-text--sm", "fr-mb-1w")}>{d.description}</p>
      <p className={fr.cx("fr-text--xs", "fr-mb-1w")}>
        {d.count ?? 0} entrées · utilisé par les profils : {d.profiles.length ? d.profiles.join(", ") : "aucun"} · source : {d.source || "—"} ·
        licence : {d.license || "—"}
      </p>
      <ul className={fr.cx("fr-btns-group", "fr-btns-group--inline", "fr-btns-group--sm")}>
        <li>
          <Button size="small" priority="secondary" onClick={() => setOpen(!open)} aria-expanded={open}>
            {open ? "Masquer les entrées" : "Consulter les entrées"}
          </Button>
        </li>
        <li>
          <a className={fr.cx("fr-btn", "fr-btn--sm", "fr-btn--tertiary")} href={`/api/v1/dictionaries/${encodeURIComponent(d.id)}/export?fmt=csv`} download>
            Télécharger (CSV)
          </a>
        </li>
      </ul>
      {open && (
        <>
          <Input label="Rechercher" nativeInputProps={{ value: search, onChange: (e) => setSearch(e.target.value), type: "search" }} />
          {rows && (
            <div className={fr.cx("fr-table", "fr-table--sm")}>
              <table>
                <caption className="sr-only">Entrées du dictionnaire {d.label}</caption>
                <thead>
                  <tr>
                    <th scope="col">Terme</th>
                    <th scope="col">Statut</th>
                    <th scope="col">Remplacement</th>
                    <th scope="col">Note</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((e) => (
                    <tr key={e.id}>
                      <td>{e.term}</td>
                      <td>{e.status === "autorise" ? "Autorisé" : "Déconseillé"}</td>
                      <td>{e.replacement}</td>
                      <td>{e.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function DictionariesPage() {
  const [dicts, setDicts] = useState<DictionaryInfo[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api<DictionaryInfo[]>("/dictionaries").then(setDicts).catch((e: Error) => setErr(e.message));
  }, []);
  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Dictionnaires</h1>
      <PersonalDictionary />
      <section aria-labelledby="dico-instance">
        <h2 className={fr.cx("fr-h4")} id="dico-instance">
          Dictionnaires de l’instance
        </h2>
        <p>
          Gérés par les administrateurs, ils s’appliquent selon le profil de correction choisi. Un terme
          autorisé n’est jamais exempté des vérifications grammaticales.
        </p>
        {err && <Alert severity="error" small description={err} />}
        {dicts?.map((d) => <InstanceDictionary key={d.id} d={d} />)}
      </section>
    </div>
  );
}
