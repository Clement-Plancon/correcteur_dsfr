import { describe, expect, it } from "vitest";
import { computeStats, countSyllables } from "./stats";
import { diffWords } from "./diff";

describe("statistiques", () => {
  it("compte mots, phrases et paragraphes", () => {
    const s = computeStats("Bonjour à tous. Voici un essai !\n\nDeuxième paragraphe.");
    expect(s.words).toBe(8);
    expect(s.sentences).toBe(3);
    expect(s.paragraphs).toBe(2);
  });
  it("compte les syllabes écrites", () => {
    expect(countSyllables("table")).toBe(1);
    expect(countSyllables("administration")).toBe(5);
    expect(countSyllables("été")).toBe(2);
  });
  it("traite les émojis comme un seul caractère", () => {
    expect(computeStats("a😀b").characters).toBe(3);
  });
});

describe("différence mot à mot", () => {
  it("isole la modification", () => {
    const d = diffWords("Les enfant jouent.", "Les enfants jouent.");
    expect(d).toEqual([
      { type: "same", text: "Les " },
      { type: "del", text: "enfant" },
      { type: "add", text: "enfants" },
      { type: "same", text: " jouent." },
    ]);
  });
});
