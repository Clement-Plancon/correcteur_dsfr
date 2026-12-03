/** Différence mot à mot (algorithme LCS sur jetons), utilisée pour la comparaison avant/après. */

export interface DiffPart {
  type: "same" | "add" | "del";
  text: string;
}

function tokenize(s: string): string[] {
  return s.match(/\s+|[\p{L}\p{N}]+(?:[’'-][\p{L}\p{N}]+)*|[^\s\p{L}\p{N}]/gu) || [];
}

export function diffWords(a: string, b: string): DiffPart[] {
  const x = tokenize(a);
  const y = tokenize(b);
  // Préfixe et suffixe communs : réduit fortement le coût sur de longs textes peu modifiés.
  let pre = 0;
  while (pre < x.length && pre < y.length && x[pre] === y[pre]) pre++;
  let suf = 0;
  while (suf < x.length - pre && suf < y.length - pre && x[x.length - 1 - suf] === y[y.length - 1 - suf]) suf++;
  const xs = x.slice(pre, x.length - suf);
  const ys = y.slice(pre, y.length - suf);
  const out: DiffPart[] = [];
  const push = (type: DiffPart["type"], text: string) => {
    if (!text) return;
    const last = out[out.length - 1];
    if (last && last.type === type) last.text += text;
    else out.push({ type, text });
  };
  push("same", x.slice(0, pre).join(""));
  if (xs.length * ys.length > 4_000_000) {
    // Trop grand pour une LCS en mémoire : comparaison grossière.
    push("del", xs.join(""));
    push("add", ys.join(""));
  } else {
    const n = xs.length;
    const m = ys.length;
    const dp: Uint32Array[] = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--)
      for (let j = m - 1; j >= 0; j--)
        dp[i][j] = xs[i] === ys[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (xs[i] === ys[j]) {
        push("same", xs[i]);
        i++;
        j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) push("del", xs[i++]);
      else push("add", ys[j++]);
    }
    while (i < n) push("del", xs[i++]);
    while (j < m) push("add", ys[j++]);
  }
  push("same", x.slice(x.length - suf).join(""));
  return out;
}
