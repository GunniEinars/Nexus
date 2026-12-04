// Rich, sanitised markdown for untrusted model output (principal answers). GFM through react-markdown, rehype-sanitize,
// raw HTML skipped, links and images neutralised, headings demoted below the page's h1, code blocks highlighted by the
// local tokenizer (rendered as text spans only) with a language label and a "Copy code" button.
import { memo, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { Check, Copy } from "lucide-react";
import { highlight, languageLabel } from "./highlight";

type HastNode = { type?: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: HastNode[] };

function hastText(n: HastNode | undefined): string {
  if (!n) return "";
  if (n.type === "text") return n.value ?? "";
  return (n.children ?? []).map(hastText).join("");
}

/** Copy text to the clipboard; resolves false when the clipboard is unavailable or refused. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (typeof navigator === "undefined" || !navigator.clipboard?.writeText) return false;
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export function CopyButton({ text, label, className = "" }: { text: string; label: string; className?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  async function run() {
    const ok = await copyText(text);
    setState(ok ? "copied" : "failed");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), 1800);
  }
  return (
    <button type="button" className={`md-copy ${state} ${className}`} onClick={() => void run()} aria-label={label}
            title={state === "failed" ? "Clipboard unavailable" : label}>
      {state === "copied" ? <Check size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
      <span aria-live="polite">{state === "copied" ? "Copied" : state === "failed" ? "Copy unavailable" : label}</span>
    </button>
  );
}

export const CodeBlock = memo(function CodeBlock({ code, lang }: { code: string; lang: string | null }) {
  const tokens = useMemo(() => highlight(code, lang), [code, lang]);
  const lines = useMemo(() => code.split("\n").length, [code]);
  return (
    <figure className="md-code">
      <figcaption className="md-code-head">
        <span className="md-code-lang">{languageLabel(lang)}</span>
        {lines > 1 && <span className="md-code-lines">{lines} lines</span>}
        <CopyButton text={code} label="Copy code" />
      </figcaption>
      <pre><code>{tokens.map((tk, i) => tk.t === "plain" ? tk.v : <span key={i} className={`tk-${tk.t}`}>{tk.v}</span>)}</code></pre>
    </figure>
  );
});

function languageOf(code: HastNode | undefined): string | null {
  const cls = code?.properties?.className;
  const list = Array.isArray(cls) ? cls.map(String) : typeof cls === "string" ? cls.split(/\s+/) : [];
  const hit = list.find((c) => c.startsWith("language-"));
  return hit ? hit.slice("language-".length) : null;
}

const heading = (level: number) => ({ children }: { children?: ReactNode }) => {
  const Tag = (`h${Math.min(level + 2, 6)}`) as "h3" | "h4" | "h5" | "h6";
  return <Tag className={`md-h md-h${level}`}>{children}</Tag>;
};

const COMPONENTS: Components = {
  a: ({ children, href }) => <span className="md-link" title={href ?? undefined}>{children}</span>,
  img: ({ alt }) => <span className="md-img">[image: {alt ?? "no description"}]</span>,
  h1: heading(1), h2: heading(2), h3: heading(3), h4: heading(4), h5: heading(5), h6: heading(6),
  pre: ({ node, children }) => {
    const code = (node as HastNode | undefined)?.children?.find((c) => c.type === "element" && c.tagName === "code");
    if (!code) return <pre>{children}</pre>;
    return <CodeBlock code={hastText(code).replace(/\n$/, "")} lang={languageOf(code)} />;
  },
  table: ({ children }) => <div className="md-table-wrap"><table>{children}</table></div>,
  blockquote: ({ children }) => <blockquote className="md-quote">{children}</blockquote>,
};

/** Markdown for untrusted model output: GFM, sanitized, raw HTML skipped, links and images neutralised. */
export const SafeMarkdown = memo(function SafeMarkdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]} skipHtml components={COMPONENTS}>
        {text}
      </ReactMarkdown>
    </div>
  );
});
