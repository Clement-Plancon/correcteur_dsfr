import { describe, expect, it } from "vitest";
import { rerank } from "./rerank";

describe("reclassement par la relecture", () => {
  const doc = "Il faut qu’il vient demain.";
  const from = doc.indexOf("vient");
  const item = { key: "a", from, to: from + 5, replacements: ["viens", "vienne", "venait"] };

  it("place en tête la proposition retenue par le modèle", () => {
    const res = rerank(doc, [item], [{ start: from, end: from + 5, replacement: "vienne" }]);
    expect(res.get("a")).toEqual(["vienne", "viens", "venait"]);
  });

  it("compare le résultat local, même si les passages diffèrent", () => {
    const res = rerank(doc, [item], [{ start: from - 3, end: from + 5, replacement: "il vienne" }]);
    expect(res.get("a")?.[0]).toBe("vienne");
  });

  it("ne change rien si le modèle choisit déjà la première ou une autre correction", () => {
    expect(rerank(doc, [item], [{ start: from, end: from + 5, replacement: "viens" }]).size).toBe(0);
    expect(rerank(doc, [item], [{ start: from, end: from + 5, replacement: "vint" }]).size).toBe(0);
    expect(rerank(doc, [item], [{ start: 0, end: 2, replacement: "Elle" }]).size).toBe(0);
  });
});
