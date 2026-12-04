import { describe, expect, it } from "vitest";
import { highlight, languageLabel, MAX_HIGHLIGHT_CHARS } from "./highlight";

const join = (ts: { v: string }[]) => ts.map((t) => t.v).join("");
const kinds = (code: string, lang: string) => highlight(code, lang).filter((t) => t.t !== "plain").map((t) => [t.t, t.v.trim()]);

describe("code highlighter", () => {
  const samples: [string, string][] = [
    ["ts", "// note\nexport async function f(a: number): Promise<string> {\n  const s = `x${a}`; /* c */ return \"y\" + 0x1f;\n}\n"],
    ["python", "def f(x):\n    \"\"\"doc\n    string\"\"\"\n    return None if x else 'a' # done\n"],
    ["bash", "export A=1 # c\necho \"$A ${B}\" '$C'\n"],
    ["json", "{\"a\": [1, 2.5e3, true, null], \"b\": \"s\"}"],
    ["yaml", "name: dcc\nlist:\n  - one: 1 # c\n"],
    ["sql", "SELECT id FROM tasks WHERE state = 'MERGED' -- c"],
    ["rust", "fn main() { let mut v: Vec<u8> = Vec::new(); }"],
    ["diff", "--- a\n+++ b\n@@ -1 +1 @@\n-old\n+new\n same"],
    ["powershell", "$x = Get-Item -Path 'a' # c\nif ($x -eq $null) { }"],
    ["css", ".a { color: var(--fg); } /* c */"],
    ["unknown-lang", "<b>not html</b>"],
  ];

  it("always reproduces the source exactly (tokens are text only)", () => {
    for (const [lang, code] of samples) expect(join(highlight(code, lang))).toBe(code);
  });

  it("classifies keywords, strings, comments, numbers and functions", () => {
    const k = kinds("const s = \"hi\"; // c\nf(42);", "js");
    expect(k).toContainEqual(["kw", "const"]);
    expect(k).toContainEqual(["str", "\"hi\""]);
    expect(k).toContainEqual(["com", "// c"]);
    expect(k).toContainEqual(["fn", "f"]);
    expect(k).toContainEqual(["num", "42"]);
    expect(kinds("x = None  # n", "py")).toEqual([["lit", "None"], ["com", "# n"]]);
    expect(kinds("{\"k\": 1}", "json")).toEqual([["prop", "\"k\""], ["num", "1"]]);
    expect(kinds("echo $HOME", "sh")).toEqual([["kw", "echo"], ["var", "$HOME"]]);
  });

  it("marks diff additions and deletions per line", () => {
    const t = highlight("+a\n-b\n c", "diff");
    expect(t.map((x) => x.t)).toEqual(["add", "del", "plain"]);
  });

  it("falls back to plain text for unknown languages and very large blocks", () => {
    expect(highlight("const x = 1", null)).toEqual([{ t: "plain", v: "const x = 1" }]);
    const big = "x".repeat(MAX_HIGHLIGHT_CHARS + 1);
    expect(highlight(big, "ts")).toEqual([{ t: "plain", v: big }]);
    expect(highlight("", "ts")).toEqual([]);
  });

  it("labels languages for the code header", () => {
    expect(languageLabel("ts")).toBe("TypeScript");
    expect(languageLabel("py")).toBe("Python");
    expect(languageLabel(null)).toBe("Text");
    expect(languageLabel("zig")).toBe("zig");
  });
});
