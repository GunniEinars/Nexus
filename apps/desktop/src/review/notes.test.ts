import { describe, expect, it } from "vitest";
import { OWNER_MESSAGE_LIMIT, composeNotesMessage, type ReviewNote } from "./notes";

const CLOSING = "Please decide the correction (continue the task, or explain why not).";

function note(overrides: Partial<ReviewNote> = {}): ReviewNote {
  return {
    id: "n1",
    path: "src/a.ts",
    side: "new",
    line: 1,
    code: "const a = 1;",
    text: "Please explain this.",
    ...overrides,
  };
}

describe("composeNotesMessage", () => {
  it("renders the heading with a head and with an unknown head", () => {
    const withHead = composeNotesMessage("W1B", "w1b-review-notes", "abc1234", [note()]);
    expect(withHead.split("\n")[0]).toBe(
      "## Owner review notes for task W1B (branch w1b-review-notes, head abc1234)",
    );

    const withoutHead = composeNotesMessage("W1B", "w1b-review-notes", null, [note()]);
    expect(withoutHead.split("\n")[0]).toBe(
      "## Owner review notes for task W1B (branch w1b-review-notes, head unknown)",
    );
  });

  it("orders files by path and notes by line, side (old before new) then id, independent of input order", () => {
    const shuffled: ReviewNote[] = [
      note({ id: "b", path: "z.ts", side: "new", line: 2, text: "zeta" }),
      note({ id: "a", path: "a.ts", side: "new", line: 10, text: "ten" }),
      note({ id: "c", path: "a.ts", side: "old", line: 10, text: "ten old" }),
      note({ id: "d", path: "a.ts", side: "new", line: 2, text: "two" }),
      note({ id: "e", path: "a.ts", side: "old", line: 2, text: "two old" }),
    ];
    const sorted: ReviewNote[] = [shuffled[4], shuffled[3], shuffled[2], shuffled[1], shuffled[0]];

    const shuffledOutput = composeNotesMessage("T", "b", "h", shuffled);
    expect(shuffledOutput).toBe(composeNotesMessage("T", "b", "h", sorted));

    const twoOld = shuffledOutput.indexOf("two old");
    const twoNew = shuffledOutput.indexOf("\n\ntwo\n\n");
    const tenOld = shuffledOutput.indexOf("ten old");
    const tenNew = shuffledOutput.indexOf("ten\n\n");
    const zeta = shuffledOutput.indexOf("zeta");
    expect(twoOld).toBeGreaterThan(-1);
    expect(twoOld).toBeLessThan(twoNew);
    expect(twoNew).toBeLessThan(tenOld);
    expect(tenOld).toBeLessThan(tenNew);
    expect(tenNew).toBeLessThan(zeta);
    expect(shuffledOutput.indexOf("### a.ts")).toBeLessThan(shuffledOutput.indexOf("### z.ts"));
  });

  it("uses a fence longer than any backtick run in the code line", () => {
    const triple = composeNotesMessage("T", "b", "h", [note({ code: "```" })]);
    expect(triple).toContain("````\n```\n````");

    const quadruple = composeNotesMessage("T", "b", "h", [note({ code: "````" })]);
    expect(quadruple).toContain("`````\n````\n`````");

    const single = composeNotesMessage("T", "b", "h", [note({ code: "const tick = `x`;" })]);
    expect(single).toContain("```\nconst tick = `x`;\n```");
  });

  it("keeps a path containing a backtick intact in the inline reference", () => {
    const output = composeNotesMessage("T", "b", "h", [note({ path: "src/a`b.ts", line: 5 })]);
    expect(output).toContain("### src/a`b.ts");
    expect(output).toContain("`` src/a`b.ts:5 `` (new side)");
  });

  it("rejects an empty note list", () => {
    expect(() => composeNotesMessage("T", "b", "h", [])).toThrow(/no notes/i);
  });

  it("rejects empty or whitespace-only note text and names the note", () => {
    expect(() => composeNotesMessage("T", "b", "h", [note({ id: "bad", text: "" })])).toThrow(/bad/);
    expect(() => composeNotesMessage("T", "b", "h", [note({ id: "blank", text: "   \n\t" })])).toThrow(/blank/);
    expect(() => composeNotesMessage("T", "b", "h", [note({ id: "blank", text: "   " })])).toThrow(/empty text/i);
  });

  it("rejects a non-positive or non-integer line and names the note", () => {
    expect(() => composeNotesMessage("T", "b", "h", [note({ id: "zero", line: 0 })])).toThrow(/zero/);
    expect(() => composeNotesMessage("T", "b", "h", [note({ id: "negative", line: -3 })])).toThrow(/negative/);
    expect(() => composeNotesMessage("T", "b", "h", [note({ id: "fraction", line: 1.5 })])).toThrow(/fraction/);
  });

  it("caps the message at the limit with a correct truncation marker and the closing line", () => {
    const total = 600;
    const notes: ReviewNote[] = Array.from({ length: total }, (_, i) =>
      note({
        id: `n${i}`,
        path: `src/file${String(i % 7)}.ts`,
        line: i + 1,
        code: `const value${i} = ${i};`,
        text: "x".repeat(120),
      }),
    );

    const output = composeNotesMessage("T", "b", "h", notes);
    expect(output.length).toBeLessThanOrEqual(OWNER_MESSAGE_LIMIT);

    const marker = /… (\d+) more notes not included \(message limit 20000 characters\)\./.exec(output);
    expect(marker).not.toBeNull();
    const moreCount = Number(marker![1]);

    const rendered = (output.match(/\((?:new|old) side\)/g) ?? []).length;
    expect(rendered + moreCount).toBe(total);

    expect(output).toContain("more notes not included (message limit 20000 characters).");
    expect(output.endsWith(`\n\n${CLOSING}`)).toBe(true);
    expect(output.indexOf("more notes not included")).toBeLessThan(output.indexOf(CLOSING));
  });

  it("truncates a single note that is too long by itself", () => {
    const output = composeNotesMessage("T", "b", "h", [note({ text: "y".repeat(50000) })]);
    expect(output.length).toBeLessThanOrEqual(OWNER_MESSAGE_LIMIT);
    expect(output).toContain("[truncated]");
    expect(output).not.toContain("more notes not included");
    expect(output.endsWith(`\n\n${CLOSING}`)).toBe(true);
  });

  it("matches an exact snapshot for a small two-file example", () => {
    const notes: ReviewNote[] = [
      note({ id: "n2", path: "src/b.ts", side: "new", line: 8, code: "const b = 2;", text: "Rename this." }),
      note({ id: "n1", path: "src/a.ts", side: "old", line: 3, code: "old line", text: "This line should go." }),
      note({ id: "n3", path: "src/a.ts", side: "new", line: 3, code: "new line", text: "Prefer this." }),
    ];

    const expected = [
      "## Owner review notes for task T1 (branch w1b-review-notes, head abc1234)",
      "",
      "### src/a.ts",
      "",
      "`src/a.ts:3` (old side)",
      "",
      "```",
      "old line",
      "```",
      "",
      "This line should go.",
      "",
      "`src/a.ts:3` (new side)",
      "",
      "```",
      "new line",
      "```",
      "",
      "Prefer this.",
      "",
      "### src/b.ts",
      "",
      "`src/b.ts:8` (new side)",
      "",
      "```",
      "const b = 2;",
      "```",
      "",
      "Rename this.",
      "",
      CLOSING,
    ].join("\n");

    expect(composeNotesMessage("T1", "w1b-review-notes", "abc1234", notes)).toBe(expected);
  });
});
