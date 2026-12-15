// A short in-app guide for someone returning to NEXUS after a few days away. Plain English, short sentences,
// no internal ids or decision numbers. Mounted by the principal in the shell; this component has no props and
// makes no network calls.
import type { JSX, ReactNode } from "react";
import { Panel } from "../design/primitives";

function Steps({ children }: { children: ReactNode }) {
  return <ul className="path">{children}</ul>;
}

export function GettingStarted(): JSX.Element {
  return (
    <div className="mc">
      <header>
        <div className="eyebrow">Getting started</div>
        <h1 className="mc-title">How to use NEXUS well</h1>
        <p className="muted">Two minutes to a good first run.</p>
      </header>

      <Panel title="First steps">
        <Steps>
          <li>Pick your project in the project switcher at the top of the window.</li>
          <li>Open Connections and check that Claude Code and DeepSeek both show as connected.</li>
          <li>Open the Principal view to talk to the lead engineer.</li>
        </Steps>
      </Panel>

      <Panel title="Setting up a project">
        <Steps>
          <li>Open Projects and choose Set up a project.</li>
          <li>Pick how the project starts: an existing folder already on this computer, a clone of a repository from its web address, or a brand-new project.</li>
          <li>NEXUS keeps its work on an integration branch. Finished changes land there, and your main branch stays as it is until you decide to merge.</li>
          <li>An automatic principal starts with the project, so you can talk to the lead engineer straight away.</li>
        </Steps>
      </Panel>

      <Panel title="Reviewing and merging">
        <Steps>
          <li>Open Projects to see the repository state: which branch is checked out, whether there are unsaved changes, and how far the integration branch is ahead of main.</li>
          <li>Merge to main brings NEXUS's work into your main branch when it is ready and no conflicts are in the way.</li>
          <li>NEXUS never merges into main and never pushes to your remote by itself.</li>
          <li>Your merge and your push each ask for confirmation first.</li>
        </Steps>
      </Panel>

      <Panel title="Writing a good goal">
        <ul>
          <li>Say what "done" looks like and how the team can check it: which tests must pass, what behaviour you expect to see.</li>
          <li>Name what must not change, such as public interfaces, existing data or things that already work.</li>
          <li>Give the context the team cannot guess from the code alone.</li>
          <li>Write one goal per outcome. Small is fine.</li>
        </ul>
      </Panel>

      <Panel title="Overnight runs and limits">
        <p>
          The principal (Claude) plans and reviews. DeepSeek workers build in parallel in sandboxes, so several
          changes can be made at once without touching each other.
        </p>
        <p>
          Claude usage has a 5-hour window and a weekly cap shared with your normal Claude chats. When a limit is
          reached, NEXUS parks the principal and resumes after the reset, while workers finish what they can.
        </p>
        <p>
          DeepSeek is prepaid credit. When it runs out, work is held and the app shows a banner with one-click
          resume after you top up.
        </p>
        <p>"Pause all autonomy" stops new work at any time.</p>
      </Panel>

      <Panel title="Who is active on Team">
        <p>The Team view's "Who is active" list shows the principal and any workers, each with a short status in plain words:</p>
        <ul>
          <li>Working: the run is making progress now.</li>
          <li>Quiet: the run is still alive but has nothing new to report.</li>
          <li>Stalled: there has been no progress for a while, so it may need a look.</li>
          <li>Parked: the run is waiting out a Claude limit and will start again by itself.</li>
        </ul>
      </Panel>

      <Panel title="Claude accounts and the weekly reserve">
        <p>Open Connections to see each Claude account, whether it is signed in, and how much of the five-hour and weekly limits it has used.</p>
        <p>The weekly reserve is the point you set, shown as a percentage, where the principal pauses so a single week is not used up. Between runs, "Use for the principal" switches the account for the next principal run; a run already in progress is never interrupted.</p>
      </Panel>

      <Panel title="DeepSeek balance">
        <p>Open Connections to see the DeepSeek balance. DeepSeek is prepaid credit: when it runs out, work is held and the app shows a banner with one-click resume after you top up.</p>
        <p>A low balance is called out there so you can top up in good time. The key stays on this computer and is never shown.</p>
      </Panel>

      <Panel title="The morning check">
        <p>Mission Control's handback report tells you what happened while you were away:</p>
        <ul>
          <li>What ran overnight, with the tests that passed.</li>
          <li>What was sent back for you to look at, and what was rejected or parked, with the reason.</li>
          <li>What waits for you: the questions the team set aside and the changes ready to review.</li>
        </ul>
        <p>Read it first, then approve, merge or push only what you are happy with.</p>
      </Panel>

      <Panel title="In the morning">
        <p>Open Mission Control and read the handback report:</p>
        <ul>
          <li>What was done, with the tests that passed.</li>
          <li>What was rejected or parked, and why.</li>
          <li>What it cost.</li>
        </ul>
        <p>Review the changes, then approve, merge and push from the app.</p>
        <p>Nothing reaches your main branch or GitHub without your approval.</p>
      </Panel>

      <Panel title="Keeping NEXUS up to date">
        <p>
          Settings → Update NEXUS runs the tests first, installs, checks the app really starts, and rolls back by
          itself if it does not.
        </p>
        <p>Roll back is one click.</p>
      </Panel>

      <Panel title="If something looks wrong">
        <ul>
          <li>Look at the attention items on Mission Control.</li>
          <li>Use "Pause all autonomy" to stop new work.</li>
          <li>Open Settings → Service health to see what is running.</li>
        </ul>
      </Panel>

      <Panel title="Known limits (Dec 2026)">
        <ul>
          <li>NEXUS is in its trial period; the owner decides when it is ready.</li>
          <li>Laptop sleep during a run is handled by tests only so far; keep the computer plugged in for overnight runs.</li>
          <li>An Autopilot run ending at "the goal is done" relies on the principal's judgement; "a number of hours", "I'm back" and "the budget is spent" end by themselves.</li>
          <li>OpenRouter and Google keys can be stored, but those routes stay off until you enable them; DeepSeek is the worker provider.</li>
          <li>The phone route (the same app over Tailscale) is not available yet.</li>
          <li>Android builds are signed automatically with your debug key; installing on the phone and the head unit stays yours.</li>
          <li>Costs are estimates unless marked measured; DeepSeek's off-peak half price is applied from its published windows.</li>
          <li>Pushing to GitHub always asks you first; NEXUS never pushes on its own.</li>
        </ul>
      </Panel>
    </div>
  );
}
