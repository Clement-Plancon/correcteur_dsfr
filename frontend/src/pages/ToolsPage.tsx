import { fr } from "@codegouvfr/react-dsfr";
import { Alert } from "@codegouvfr/react-dsfr/Alert";
import { Button } from "@codegouvfr/react-dsfr/Button";
import { Checkbox } from "@codegouvfr/react-dsfr/Checkbox";
import { Input } from "@codegouvfr/react-dsfr/Input";
import { Tabs } from "@codegouvfr/react-dsfr/Tabs";
import { type FormEvent, useState } from "react";
import { api } from "../api";
import { useConfig } from "../lib/config";
import { StatsTable } from "../components/StatsPanel";

interface ConjResult {
  verb: string;
  info: string;
  table: Record<string, string>;
}

/** Regroupe la table de conjugaison de Grammalecte par mode puis par temps. */
function groupTable(t: Record<string, string>) {
  const modes: { title: string; tenses: { title: string; forms: string[] }[] }[] = [];
  const MODE_KEYS: Record<string, string> = { t_infi: "", t_ppre: "", t_ppas: "", t_imp: "", t_indi: "", t_cond: "", t_subj: "" };
  let mode: (typeof modes)[number] | null = null;
  let tense: { title: string; forms: string[] } | null = null;
  for (const [k, v] of Object.entries(t)) {
    if (k.startsWith("t_")) {
      if (k in MODE_KEYS && !["t_infi", "t_ppre", "t_ppas"].includes(k)) {
        mode = { title: v, tenses: [] };
        modes.push(mode);
        tense = null;
      } else if (["t_infi", "t_ppre", "t_ppas"].includes(k)) {
        if (!modes.length || modes[0].title !== "Formes nominales") modes.unshift({ title: "Formes nominales", tenses: [] });
        tense = { title: v, forms: [] };
        modes[0].tenses.push(tense);
        mode = modes[0];
      } else {
        tense = { title: v, forms: [] };
        mode?.tenses.push(tense);
      }
    } else if (tense && v) {
      tense.forms.push(v);
    }
  }
  return modes;
}

function Conjugation() {
  const [verb, setVerb] = useState("");
  const [flags, setFlags] = useState({ pronominal: false, negative: false, compound: false, interrogative: false, feminine: false });
  const [res, setRes] = useState<ConjResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!verb.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await api<ConjResult>("/tools/conjugate", { method: "POST", body: JSON.stringify({ verb, ...flags }) }));
    } catch (x) {
      setRes(null);
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const FLAG_LABELS: [keyof typeof flags, string][] = [
    ["compound", "Temps composés"],
    ["negative", "Forme négative"],
    ["interrogative", "Forme interrogative"],
    ["pronominal", "Forme pronominale"],
    ["feminine", "Accord au féminin"],
  ];
  return (
    <>
      <form onSubmit={submit} className="tool-form">
        <Input label="Verbe à l’infinitif" nativeInputProps={{ value: verb, onChange: (e) => setVerb(e.target.value), autoComplete: "off", spellCheck: false, lang: "fr" }} />
        <Checkbox
          orientation="horizontal"
          small
          legend="Options"
          options={FLAG_LABELS.map(([k, label]) => ({
            label,
            nativeInputProps: {
              checked: flags[k],
              onChange: () => {
                setFlags((f) => ({ ...f, [k]: !f[k] }));
              },
            },
          }))}
        />
        <Button type="submit" disabled={busy || !verb.trim()}>
          Conjuguer
        </Button>
      </form>
      {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
      {res && (
        <section className="fr-mt-3w" aria-labelledby="conj-titre">
          <h2 className={fr.cx("fr-h4")} id="conj-titre">
            {res.verb}
          </h2>
          <p className={fr.cx("fr-text--sm")}>{res.info}</p>
          {groupTable(res.table).map((m) => (
            <div key={m.title} className="fr-mb-3w">
              <h3 className={fr.cx("fr-h6")}>{m.title}</h3>
              <div className="conj-grid">
                {m.tenses.map((t) => (
                  <div key={t.title} className="conj-tense">
                    <h4 className={fr.cx("fr-text--md", "fr-text--bold", "fr-mb-1v")}>{t.title}</h4>
                    <ul className="conj-forms">
                      {t.forms.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          ))}
          <p className={fr.cx("fr-text--xs")}>Conjugaison produite localement par le conjugueur de Grammalecte.</p>
        </section>
      )}
    </>
  );
}

function Synonyms() {
  const [word, setWord] = useState("");
  const [res, setRes] = useState<{ word: string; groups: { category: string; words: string[] }[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e?: FormEvent, w = word) => {
    e?.preventDefault();
    if (!w.trim()) return;
    setErr(null);
    try {
      setRes(await api("/tools/synonyms", { method: "POST", body: JSON.stringify({ word: w }) }));
    } catch (x) {
      setErr((x as Error).message);
    }
  };
  return (
    <>
      <form onSubmit={submit} className="tool-form">
        <Input label="Mot" nativeInputProps={{ value: word, onChange: (e) => setWord(e.target.value), autoComplete: "off", spellCheck: false, lang: "fr" }} />
        <Button type="submit" disabled={!word.trim()}>
          Chercher des synonymes
        </Button>
      </form>
      {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
      {res && (
        <section className="fr-mt-3w" aria-live="polite">
          {res.groups.length === 0 ? (
            <p>Aucun synonyme trouvé pour « {res.word} ».</p>
          ) : (
            res.groups.map((g, i) => (
              <div key={i} className="fr-mb-2w">
                <h2 className={fr.cx("fr-h6", "fr-mb-1w")}>
                  {res.word} <span className={fr.cx("fr-text--sm")}>{g.category}</span>
                </h2>
                <ul className="tag-list">
                  {g.words.map((w) => (
                    <li key={w}>
                      <button
                        type="button"
                        className={fr.cx("fr-tag", "fr-tag--sm")}
                        onClick={() => {
                          setWord(w);
                          void submit(undefined, w);
                        }}
                        title={`Synonymes de « ${w} »`}
                      >
                        {w}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
          <p className={fr.cx("fr-text--xs")}>
            Source : thésaurus libre fourni avec Grammalecte. Les antonymes et les définitions ne sont pas disponibles :
            aucune source libre n’est intégrée à ce jour (voir la page À propos).
          </p>
        </section>
      )}
    </>
  );
}

function WordInfo() {
  const [word, setWord] = useState("");
  const [res, setRes] = useState<{ valid: boolean; lemmas: string[]; morphologies: string[] } | null>(null);
  const [sugg, setSugg] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!word.trim()) return;
    setErr(null);
    try {
      const a = await api<{ valid: boolean; lemmas: string[]; morphologies: string[] }>("/tools/analyze", {
        method: "POST",
        body: JSON.stringify({ word }),
      });
      setRes(a);
      setSugg(
        a.valid ? [] : (await api<{ suggestions: string[] }>("/tools/suggest", { method: "POST", body: JSON.stringify({ word }) })).suggestions,
      );
    } catch (x) {
      setErr((x as Error).message);
    }
  };
  return (
    <>
      <form onSubmit={submit} className="tool-form">
        <Input label="Mot" nativeInputProps={{ value: word, onChange: (e) => setWord(e.target.value), autoComplete: "off", spellCheck: false, lang: "fr" }} />
        <Button type="submit" disabled={!word.trim()}>
          Analyser
        </Button>
      </form>
      {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
      {res && (
        <section className="fr-mt-3w" aria-live="polite">
          {res.valid ? (
            <>
              <p>
                <strong>{word}</strong> figure dans le dictionnaire. Lemme{res.lemmas.length > 1 ? "s" : ""} :{" "}
                {res.lemmas.join(", ")}.
              </p>
              <ul>
                {res.morphologies.map((m, i) => (
                  <li key={i}>{m.trim()}</li>
                ))}
              </ul>
            </>
          ) : (
            <>
              <p>
                <strong>{word}</strong> ne figure pas dans le dictionnaire.
              </p>
              {sugg.length > 0 && <p>Vouliez-vous dire : {sugg.join(", ")} ?</p>}
            </>
          )}
        </section>
      )}
    </>
  );
}

function Readability() {
  const [text, setText] = useState("");
  return (
    <>
      <Input
        textArea
        label="Texte"
        hintText="Le texte est analysé dans votre navigateur ; il n’est pas transmis au serveur."
        nativeTextAreaProps={{ value: text, onChange: (e) => setText(e.target.value), rows: 8, lang: "fr" }}
      />
      {text.trim() && <StatsTable text={text} />}
    </>
  );
}

interface LexSource {
  nom: string;
  licence: string;
  date: string;
}

function LexiqueSource({ source }: { source: LexSource }) {
  return (
    <p className={fr.cx("fr-text--xs", "fr-mt-2w")}>
      Source : {source.nom}
      {source.date ? ` (extraction du ${source.date})` : ""}, licence {source.licence} — contenu collaboratif, à
      vérifier pour un usage officiel.
    </p>
  );
}

function useLookup<T>(path: string) {
  const [word, setWord] = useState("");
  const [res, setRes] = useState<T | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e?: FormEvent, w = word) => {
    e?.preventDefault();
    if (!w.trim()) return;
    setErr(null);
    setWord(w);
    try {
      setRes(await api<T>(path, { method: "POST", body: JSON.stringify({ word: w }) }));
    } catch (x) {
      setErr((x as Error).message);
    }
  };
  return { word, setWord, res, err, submit };
}

function Definitions() {
  const { word, setWord, res, err, submit } = useLookup<{
    mot: string;
    lemmes: string[];
    entrees: { mot: string; nature: string; sens: { definition: string; domaines: string[] }[] }[];
    source: LexSource;
  }>("/tools/definitions");
  return (
    <>
      <form onSubmit={submit} className="tool-form">
        <Input label="Mot" nativeInputProps={{ value: word, onChange: (e) => setWord(e.target.value), autoComplete: "off", spellCheck: false, lang: "fr" }} />
        <Button type="submit" disabled={!word.trim()}>
          Chercher les définitions
        </Button>
      </form>
      {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
      {res && (
        <section className="fr-mt-3w" aria-live="polite">
          {res.entrees.length === 0 ? (
            <p>Aucune définition trouvée pour « {res.mot} ».</p>
          ) : (
            res.entrees.map((e, i) => (
              <div key={i} className="fr-mb-3w" lang="fr">
                <h2 className={fr.cx("fr-h6", "fr-mb-1w")}>
                  {e.mot} <span className={fr.cx("fr-text--sm")}>{e.nature}</span>
                </h2>
                <ol>
                  {e.sens.map((s, k) => (
                    <li key={k}>
                      {s.domaines.length > 0 && <em>({s.domaines.join(", ")}) </em>}
                      {s.definition}
                    </li>
                  ))}
                </ol>
              </div>
            ))
          )}
          {res.lemmes.length > 0 && (
            <p>
              Forme fléchie de :{" "}
              {res.lemmes.map((l) => (
                <button key={l} type="button" className={fr.cx("fr-tag", "fr-tag--sm", "fr-mr-1w")} onClick={() => void submit(undefined, l)}>
                  {l}
                </button>
              ))}
            </p>
          )}
          <LexiqueSource source={res.source} />
        </section>
      )}
    </>
  );
}

function Antonyms() {
  const { word, setWord, res, err, submit } = useLookup<{
    mot: string;
    groupes: { mot: string; nature: string; antonymes: string[] }[];
    source: LexSource;
  }>("/tools/antonyms");
  return (
    <>
      <form onSubmit={submit} className="tool-form">
        <Input label="Mot" nativeInputProps={{ value: word, onChange: (e) => setWord(e.target.value), autoComplete: "off", spellCheck: false, lang: "fr" }} />
        <Button type="submit" disabled={!word.trim()}>
          Chercher des antonymes
        </Button>
      </form>
      {err && <Alert severity="error" small description={err} className="fr-mt-2w" />}
      {res && (
        <section className="fr-mt-3w" aria-live="polite">
          {res.groupes.length === 0 ? (
            <p>Aucun antonyme trouvé pour « {res.mot} ».</p>
          ) : (
            res.groupes.map((g, i) => (
              <div key={i} className="fr-mb-2w">
                <h2 className={fr.cx("fr-h6", "fr-mb-1w")}>
                  {g.mot} <span className={fr.cx("fr-text--sm")}>{g.nature}</span>
                </h2>
                <ul className="tag-list">
                  {g.antonymes.map((w) => (
                    <li key={w}>
                      <button type="button" className={fr.cx("fr-tag", "fr-tag--sm")} onClick={() => void submit(undefined, w)} title={`Antonymes de « ${w} »`}>
                        {w}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
          <LexiqueSource source={res.source} />
        </section>
      )}
    </>
  );
}

export function ToolsPage() {
  const { config } = useConfig();
  const lexique = config?.features.lexique === true;
  return (
    <div className={fr.cx("fr-container", "fr-pt-3w")}>
      <h1 className={fr.cx("fr-h3")}>Outils linguistiques</h1>
      <p>Tous les outils fonctionnent localement, sans service extérieur.</p>
      <Tabs
        tabs={[
          { label: "Conjugaison", iconId: "fr-icon-time-line", content: <Conjugation />, isDefault: true },
          { label: "Synonymes", iconId: "fr-icon-chat-3-line", content: <Synonyms /> },
          ...(lexique
            ? [
                { label: "Définitions", iconId: "fr-icon-book-2-line" as const, content: <Definitions /> },
                { label: "Antonymes", iconId: "fr-icon-arrow-left-right-line" as const, content: <Antonyms /> },
              ]
            : []),
          { label: "Informations grammaticales", iconId: "fr-icon-search-line", content: <WordInfo /> },
          { label: "Lisibilité", iconId: "fr-icon-line-chart-line", content: <Readability /> },
        ]}
      />
    </div>
  );
}
