import { describe, expect, it } from "vitest";
import { collectConversation } from "./bridge";
import type { ConversationItem, ConversationPage } from "./types";

const item = (seq: number) => ({ seq } as unknown as ConversationItem);

describe("conversation paging (found in W2 review)", () => {
  it("follows pages to the newest item and keeps the last delivery states", async () => {
    const all = Array.from({ length: 2391 }, (_, i) => item(i + 1));
    const calls: number[] = [];
    const page = async (after: number): Promise<ConversationPage> => {
      calls.push(after);
      const items = all.filter((x) => x.seq > after).slice(0, 1000);
      return { items, next_after: items.length ? items[items.length - 1].seq : after, messages: [{ message_id: `m${after}` } as never] };
    };
    const r = await collectConversation(page, 0);
    expect(r.items.length).toBe(2391);
    expect(r.items[r.items.length - 1].seq).toBe(2391);       // the newest item is included
    expect(calls).toEqual([0, 1000, 2000]);
    expect(r.messages[0].message_id).toBe("m2000");
  });

  it("is bounded and stops when the cursor does not advance", async () => {
    let n = 0;
    const stuck = async (): Promise<ConversationPage> => { n++; return { items: Array.from({ length: 1000 }, () => item(5)), next_after: 5, messages: [] }; };
    await collectConversation(stuck, 5);
    expect(n).toBe(1);
  });
});
