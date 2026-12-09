import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { GettingStarted } from "./GettingStarted";

afterEach(cleanup);

const SECTION_HEADINGS = [
  "First steps",
  "Writing a good goal",
  "Overnight runs and limits",
  "In the morning",
  "Keeping NEXUS up to date",
  "If something looks wrong",
];

function text(): string {
  const { container } = render(<GettingStarted />);
  return (container.textContent ?? "").replace(/\s+/g, " ");
}

describe("GettingStarted", () => {
  it("renders every section heading", () => {
    render(<GettingStarted />);
    for (const heading of SECTION_HEADINGS) {
      expect(screen.getByRole("heading", { name: heading })).toBeTruthy();
    }
  });

  it("uses plain words, with no raw ids or decision numbers", () => {
    const body = text();
    expect(body).not.toMatch(/\bD\d+\b/);
    expect(body).not.toMatch(/\b[a-z]+_[a-z_]+\b/i);
    expect(body).not.toMatch(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i);
  });

  it("states the first steps", () => {
    const body = text();
    expect(body).toMatch(/project switcher/);
    expect(body).toMatch(/Connections/);
    expect(body).toMatch(/Claude Code and DeepSeek both show as connected/);
    expect(body).toMatch(/Principal view/);
  });

  it("explains how to write a good goal", () => {
    const body = text();
    expect(body).toMatch(/what "done" looks like/);
    expect(body).toMatch(/which tests must pass/);
    expect(body).toMatch(/must not change/);
    expect(body).toMatch(/context the team cannot guess/);
    expect(body).toMatch(/one goal per outcome/);
    expect(body).toMatch(/Small is fine/);
  });

  it("explains overnight runs and limits", () => {
    const body = text();
    expect(body).toMatch(/principal \(Claude\) plans and reviews/);
    expect(body).toMatch(/DeepSeek workers build in parallel in sandboxes/);
    expect(body).toMatch(/5-hour window and a weekly cap shared with your normal Claude chats/);
    expect(body).toMatch(/parks the principal and resumes after the reset/);
    expect(body).toMatch(/DeepSeek is prepaid credit/);
    expect(body).toMatch(/banner with one-click resume after you top up/);
    expect(body).toMatch(/"Pause all autonomy" stops new work at any time/);
  });

  it("explains the morning review", () => {
    const body = text();
    expect(body).toMatch(/Mission Control/);
    expect(body).toMatch(/morning report/);
    expect(body).toMatch(/What was done, with the tests that passed/);
    expect(body).toMatch(/rejected or parked, and why/);
    expect(body).toMatch(/cost/);
    expect(body).toMatch(/approve, merge and push from the app/);
    expect(body).toMatch(/Nothing reaches your main branch or GitHub without your approval/);
  });

  it("explains updates and rollback", () => {
    const body = text();
    expect(body).toMatch(/Update NEXUS runs the tests first/);
    expect(body).toMatch(/checks the app really starts/);
    expect(body).toMatch(/rolls back by itself if it does not/);
    expect(body).toMatch(/Roll back is one click/);
  });

  it("explains where to look when something is wrong", () => {
    const body = text();
    expect(body).toMatch(/attention items on Mission Control/);
    expect(body).toMatch(/Pause all autonomy/);
    expect(body).toMatch(/Service health/);
  });
});
