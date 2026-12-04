import { describe, expect, it } from "vitest";
import { projectInitials } from "./initials";

describe("projectInitials", () => {
  it("skips punctuation and uses the first two words", () => {
    expect(projectInitials("Units (R6 sample)")).toBe("UR");
    expect(projectInitials("AI Development Command Center")).toBe("AD");
    expect(projectInitials("toy-calc")).toBe("TC");
    expect(projectInitials("nexus")).toBe("N");
    expect(projectInitials("((  ))")).toBe("·");
  });
});
