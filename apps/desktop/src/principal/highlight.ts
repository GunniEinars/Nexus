// Small, dependency-free syntax highlighter for code blocks in principal answers (SIGNAL_2.md §6 Principal).
// Produces plain-text tokens only: the caller renders each token as a React text node inside a <span>, so untrusted
// code can never become markup. Unknown languages and very large blocks fall back to a single plain token.

export type TokenType = "plain" | "kw" | "str" | "com" | "num" | "fn" | "type" | "lit" | "prop" | "var" | "add" | "del" | "meta";
export interface Token { t: TokenType; v: string }

interface Lang {
  kw: string[];
  lit?: string[];
  line?: string[];          // line-comment openers
  block?: [string, string][]; // block-comment delimiters
  quotes: string[];         // string delimiters
  triple?: boolean;         // python-style triple-quoted strings
  multiline?: string[];     // quotes that may span lines
  types?: boolean;          // Capitalised identifiers are types
  keyColon?: boolean;       // `key:` / `"key":` render as properties (json, yaml)
  dollarVars?: boolean;     // $name / ${name} variables (shell, powershell)
  caseless?: boolean;       // keywords match case-insensitively (sql, powershell)
  identDash?: boolean;      // identifiers may contain '-' (css, yaml keys, powershell cmdlets)
}

const JS_KW = ["break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete", "do", "else", "export",
  "extends", "finally", "for", "from", "function", "if", "import", "in", "instanceof", "let", "new", "of", "return", "static",
  "super", "switch", "this", "throw", "try", "typeof", "var", "void", "while", "with", "yield", "async", "await", "as",
  "interface", "type", "enum", "implements", "private", "protected", "public", "readonly", "declare", "namespace",
  "abstract", "keyof", "satisfies", "infer", "is"];
const C_LIKE_KW = ["auto", "break", "case", "catch", "class", "const", "continue", "default", "delete", "do", "else", "enum",
  "extern", "final", "for", "goto", "if", "import", "inline", "interface", "namespace", "new", "operator", "override",
  "package", "private", "protected", "public", "return", "sizeof", "static", "struct", "switch", "template", "this", "throw",
  "try", "typedef", "typename", "union", "using", "virtual", "void", "volatile", "while", "int", "long", "short", "char",
  "float", "double", "bool", "boolean", "byte", "unsigned", "signed", "var", "val", "fun", "func", "let", "in", "is",
  "extends", "implements", "abstract", "async", "await", "readonly", "string", "object", "where", "when"];

const LANGS: Record<string, Lang> = {
  js: { kw: JS_KW, lit: ["true", "false", "null", "undefined", "NaN", "Infinity"], line: ["//"], block: [["/*", "*/"]],
        quotes: ["'", '"', "`"], multiline: ["`"], types: true },
  py: { kw: ["and", "as", "assert", "async", "await", "break", "class", "continue", "def", "del", "elif", "else", "except",
             "finally", "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise",
             "return", "try", "while", "with", "yield", "match", "case", "self"],
        lit: ["True", "False", "None"], line: ["#"], quotes: ["'", '"'], triple: true, types: true },
  rust: { kw: ["as", "async", "await", "break", "const", "continue", "crate", "dyn", "else", "enum", "extern", "fn", "for", "if",
               "impl", "in", "let", "loop", "match", "mod", "move", "mut", "pub", "ref", "return", "self", "Self", "static",
               "struct", "super", "trait", "type", "unsafe", "use", "where", "while"],
          lit: ["true", "false", "None", "Some", "Ok", "Err"], line: ["//"], block: [["/*", "*/"]], quotes: ['"'], types: true },
  go: { kw: ["break", "case", "chan", "const", "continue", "default", "defer", "else", "fallthrough", "for", "func", "go", "goto",
             "if", "import", "interface", "map", "package", "range", "return", "select", "struct", "switch", "type", "var"],
        lit: ["true", "false", "nil", "iota"], line: ["//"], block: [["/*", "*/"]], quotes: ['"', "'", "`"], multiline: ["`"], types: true },
  c: { kw: C_LIKE_KW, lit: ["true", "false", "null", "nullptr", "NULL", "nil"], line: ["//"], block: [["/*", "*/"]],
       quotes: ['"', "'"], types: true },
  sh: { kw: ["if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac", "in", "function", "return",
             "export", "local", "readonly", "set", "unset", "source", "echo", "cd", "exit", "shift", "trap"],
        lit: ["true", "false"], line: ["#"], quotes: ["'", '"'], multiline: ["'", '"'], dollarVars: true },
  ps: { kw: ["if", "else", "elseif", "foreach", "for", "while", "do", "until", "switch", "function", "param", "return", "try",
             "catch", "finally", "throw", "begin", "process", "end", "in", "break", "continue", "-eq", "-ne", "-gt", "-lt",
             "-ge", "-le", "-and", "-or", "-not", "-like", "-match"],
        lit: ["$true", "$false", "$null"], line: ["#"], block: [["<#", "#>"]], quotes: ["'", '"'], dollarVars: true,
        caseless: true, identDash: true },
  json: { kw: [], lit: ["true", "false", "null"], quotes: ['"'], keyColon: true },
  yaml: { kw: [], lit: ["true", "false", "null", "yes", "no", "on", "off", "~"], line: ["#"], quotes: ["'", '"'], keyColon: true,
          identDash: true },
  toml: { kw: [], lit: ["true", "false"], line: ["#"], quotes: ["'", '"'], triple: true, keyColon: false, identDash: true },
  css: { kw: ["@media", "@import", "@keyframes", "@font-face", "@supports", "!important"], line: [], block: [["/*", "*/"]],
         quotes: ["'", '"'], identDash: true, keyColon: true },
  sql: { kw: ["select", "from", "where", "and", "or", "not", "insert", "into", "values", "update", "set", "delete", "create",
              "table", "index", "view", "drop", "alter", "add", "join", "left", "right", "inner", "outer", "on", "as", "group",
              "by", "order", "having", "limit", "offset", "distinct", "union", "all", "primary", "key", "foreign", "references",
              "default", "is", "in", "like", "case", "when", "then", "else", "end", "with", "returning", "begin", "commit",
              "rollback", "integer", "text", "real", "blob", "varchar", "exists", "pragma"],
         lit: ["null", "true", "false"], line: ["--"], block: [["/*", "*/"]], quotes: ["'", '"'], caseless: true },
};

const ALIASES: Record<string, string> = {
  js: "js", javascript: "js", jsx: "js", mjs: "js", cjs: "js", ts: "js", typescript: "js", tsx: "js",
  py: "py", python: "py", python3: "py", rs: "rust", rust: "rust", go: "go", golang: "go",
  c: "c", h: "c", cpp: "c", "c++": "c", cc: "c", hpp: "c", cs: "c", csharp: "c", java: "c", kotlin: "c", kt: "c",
  swift: "c", scala: "c", dart: "c",
  sh: "sh", bash: "sh", shell: "sh", zsh: "sh", console: "sh", shellsession: "sh",
  ps: "ps", ps1: "ps", powershell: "ps", pwsh: "ps",
  json: "json", jsonc: "json", json5: "json", yaml: "yaml", yml: "yaml", toml: "toml", ini: "toml", cfg: "toml",
  css: "css", scss: "css", less: "css", sql: "sql", sqlite: "sql", postgres: "sql", diff: "diff", patch: "diff",
};

const LABELS: Record<string, string> = {
  js: "JavaScript", javascript: "JavaScript", jsx: "JSX", ts: "TypeScript", typescript: "TypeScript", tsx: "TSX",
  py: "Python", python: "Python", rs: "Rust", rust: "Rust", go: "Go", sh: "Shell", bash: "Bash", zsh: "Zsh", shell: "Shell",
  console: "Console", ps1: "PowerShell", powershell: "PowerShell", pwsh: "PowerShell", json: "JSON", yaml: "YAML", yml: "YAML",
  toml: "TOML", css: "CSS", scss: "SCSS", sql: "SQL", diff: "Diff", patch: "Patch", html: "HTML", xml: "XML", md: "Markdown",
  markdown: "Markdown", cpp: "C++", c: "C", cs: "C#", csharp: "C#", java: "Java", kotlin: "Kotlin", swift: "Swift",
  text: "Text", txt: "Text", plaintext: "Text",
};

/** Human label for a fence language ("ts" → "TypeScript"); unknown fences keep their own name; none → "Text". */
export function languageLabel(lang: string | null | undefined): string {
  if (!lang) return "Text";
  const k = lang.toLowerCase();
  return LABELS[k] ?? lang;
}

export const MAX_HIGHLIGHT_CHARS = 40_000;

function push(out: Token[], t: TokenType, v: string) {
  if (!v) return;
  const last = out[out.length - 1];
  if (last && last.t === t) last.v += v;
  else out.push({ t, v });
}

function highlightDiff(code: string): Token[] {
  const out: Token[] = [];
  const lines = code.split("\n");
  lines.forEach((line, i) => {
    const nl = i < lines.length - 1 ? "\n" : "";
    const t: TokenType = line.startsWith("+++") || line.startsWith("---") || line.startsWith("@@") || line.startsWith("diff ")
      ? "meta" : line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "plain";
    push(out, t, line + nl);
  });
  return out;
}

const IDENT = /[A-Za-z_][\w]*/y;
const IDENT_DASH = /[A-Za-z_@!-][\w-]*/y;
const NUM = /(?:0[xX][\da-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)[a-zA-Z]{0,4}/y;

/** Tokenise `code` for `lang`. Concatenating the token values always reproduces `code` exactly. */
export function highlight(code: string, lang: string | null | undefined): Token[] {
  const key = lang ? ALIASES[lang.toLowerCase()] : undefined;
  if (!key || code.length > MAX_HIGHLIGHT_CHARS) return code ? [{ t: "plain", v: code }] : [];
  if (key === "diff") return highlightDiff(code);
  const L = LANGS[key];
  const norm = (w: string) => (L.caseless ? w.toLowerCase() : w);
  const kw = new Set(L.kw.map(norm));
  const lit = new Set((L.lit ?? []).map(norm));
  const out: Token[] = [];
  const n = code.length;
  let i = 0;
  let lineStart = true; // only whitespace seen since the last newline (yaml keys)
  outer: while (i < n) {
    const ch = code[i];
    // block comments
    for (const [open, close] of L.block ?? []) {
      if (code.startsWith(open, i)) {
        const end = code.indexOf(close, i + open.length);
        const stop = end < 0 ? n : end + close.length;
        push(out, "com", code.slice(i, stop)); i = stop; lineStart = false; continue outer;
      }
    }
    // line comments
    for (const open of L.line ?? []) {
      if (code.startsWith(open, i) && !(open === "#" && key === "sh" && i > 0 && code[i - 1] === "$")) {
        const end = code.indexOf("\n", i);
        const stop = end < 0 ? n : end;
        push(out, "com", code.slice(i, stop)); i = stop; continue outer;
      }
    }
    // strings
    if (L.quotes.includes(ch)) {
      let stop: number;
      if (L.triple && code.startsWith(ch.repeat(3), i)) {
        const end = code.indexOf(ch.repeat(3), i + 3);
        stop = end < 0 ? n : end + 3;
      } else {
        const multi = L.multiline?.includes(ch) ?? false;
        let j = i + 1;
        while (j < n) {
          const c = code[j];
          if (c === "\\" && !(key === "sh" && ch === "'")) { j += 2; continue; }
          if (c === ch) { j += 1; break; }
          if (c === "\n" && !multi) break;
          j += 1;
        }
        stop = Math.min(j, n);
      }
      const s = code.slice(i, stop);
      let k = stop;
      while (k < n && (code[k] === " " || code[k] === "\t")) k += 1;
      push(out, L.keyColon && code[k] === ":" ? "prop" : "str", s);
      i = stop; lineStart = false; continue;
    }
    // shell / powershell variables
    if (L.dollarVars && ch === "$") {
      const m = /\$(?:\{[^}\n]*\}|[A-Za-z_][\w:]*|[0-9#?@*!$-])/y;
      m.lastIndex = i;
      const r = m.exec(code);
      if (r) {
        const word = r[0];
        push(out, lit.has(norm(word)) ? "lit" : "var", word); i += word.length; lineStart = false; continue;
      }
    }
    // numbers (not inside identifiers)
    if (/\d/.test(ch) && !(i > 0 && /[\w$]/.test(code[i - 1]))) {
      NUM.lastIndex = i;
      const r = NUM.exec(code);
      if (r) { push(out, "num", r[0]); i += r[0].length; lineStart = false; continue; }
    }
    // identifiers and keywords
    const re = L.identDash ? IDENT_DASH : IDENT;
    if (/[A-Za-z_@!-]/.test(ch) && (L.identDash || /[A-Za-z_]/.test(ch))) {
      re.lastIndex = i;
      const r = re.exec(code);
      if (r && r[0].length && !(r[0] === "-" || /^-+$/.test(r[0]))) {
        const word = r[0];
        let k = i + word.length;
        while (k < n && (code[k] === " " || code[k] === "\t")) k += 1;
        const nextCh = code[k];
        const prevCh = i > 0 ? code[i - 1] : "";
        let t: TokenType = "plain";
        if (kw.has(norm(word))) t = "kw";
        else if (lit.has(norm(word))) t = "lit";
        else if (L.keyColon && nextCh === ":" && (key !== "yaml" || lineStart || prevCh === "-" || prevCh === " ")
                 && code[k + 1] !== ":") t = "prop";
        else if (nextCh === "(" && key !== "css") t = "fn";
        else if (L.types && /^[A-Z][a-z0-9]/.test(word)) t = "type";
        push(out, t, word); i += word.length; lineStart = false; continue;
      }
    }
    push(out, "plain", ch);
    if (ch === "\n") lineStart = true;
    else if (ch !== " " && ch !== "\t" && !(key === "yaml" && ch === "-")) lineStart = false;
    i += 1;
  }
  return out;
}
