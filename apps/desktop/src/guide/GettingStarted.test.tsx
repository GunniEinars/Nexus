import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { GettingStarted } from "./GettingStarted";

afterEach(cleanup);

const SECTION_HEADINGS = [
  "First steps",
  "Setting up a project",
  "Reviewing and merging",
  "Writing a good goal",
  "Overnight runs and limits",
  "Who is active on Team",
  "Claude accounts and the weekly reserve",
  "DeepSeek balance",
  "The morning check",
  "In the morning",
  "Keeping NEXUS up to date",
  "If something looks wrong",
  "Known limits (Dec 2026)",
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

  it("explains setting up a project", () => {
    const body = text();
    expect(body).toMatch(/Projects and choose Set up a project/);
    expect(body).toMatch(/an existing folder already on this computer/);
    expect(body).toMatch(/a clone of a repository from its web address/);
    expect(body).toMatch(/a brand-new project/);
    expect(body).toMatch(/integration branch/);
    expect(body).toMatch(/automatic principal starts with the project/);
  });

  it("explains reviewing and merging", () => {
    const body = text();
    expect(body).toMatch(/Projects to see the repository state/);
    expect(body).toMatch(/Merge to main brings NEXUS's work into your main branch/);
    expect(body).toMatch(/NEXUS never merges into main and never pushes to your remote by itself/);
    expect(body).toMatch(/Your merge and your push each ask for confirmation first/);
  });

  it("explains what Who is active means on Team", () => {
    const body = text();
    expect(body).toMatch(/"Who is active" list shows the principal and any workers/);
    expect(body).toMatch(/Working: the run is making progress now/);
    expect(body).toMatch(/Quiet: the run is still alive but has nothing new to report/);
    expect(body).toMatch(/Stalled: there has been no progress for a while/);
    expect(body).toMatch(/Parked: the run is waiting out a Claude limit/);
  });

  it("explains Claude accounts and the weekly reserve", () => {
    const body = text();
    expect(body).toMatch(/Open Connections to see each Claude account/);
    expect(body).toMatch(/five-hour and weekly limits/);
    expect(body).toMatch(/weekly reserve is the point you set, shown as a percentage/);
    expect(body).toMatch(/"Use for the principal" switches the account for the next principal run/);
    expect(body).toMatch(/a run already in progress is never interrupted/);
  });

  it("explains the DeepSeek balance", () => {
    const body = text();
    expect(body).toMatch(/Open Connections to see the DeepSeek balance/);
    expect(body).toMatch(/DeepSeek is prepaid credit/);
    expect(body).toMatch(/A low balance is called out there/);
    expect(body).toMatch(/The key stays on this computer and is never shown/);
  });

  it("explains the morning check", () => {
    const body = text();
    expect(body).toMatch(/handback report tells you what happened while you were away/);
    expect(body).toMatch(/What ran overnight, with the tests that passed/);
    expect(body).toMatch(/What was sent back for you to look at/);
    expect(body).toMatch(/What waits for you: the questions the team set aside/);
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
    expect(body).toMatch(/handback report/);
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

  it("lists the known limits", () => {
    const body = text();
    expect(body).toMatch(/NEXUS is in its trial period; the owner decides when it is ready/);
    expect(body).toMatch(/Laptop sleep during a run is handled by tests only so far; keep the computer plugged in for overnight runs/);
    expect(body).toMatch(/Autopilot run ending at "the goal is done" relies on the principal's judgement/);
    expect(body).toMatch(/"a number of hours", "I'm back" and "the budget is spent" end by themselves/);
    expect(body).toMatch(/OpenRouter and Google keys can be stored, but those routes stay off until you enable them; DeepSeek is the worker provider/);
    expect(body).toMatch(/The phone route \(the same app over Tailscale\) is not available yet/);
    expect(body).toMatch(/Android builds are signed automatically with your debug key; installing on the phone and the head unit stays yours/);
    expect(body).toMatch(/Costs are estimates unless marked measured; DeepSeek's off-peak half price is applied from its published windows/);
    expect(body).toMatch(/Pushing to GitHub always asks you first; NEXUS never pushes on its own/);
  });
});
