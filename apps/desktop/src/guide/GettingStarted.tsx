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

      <Panel title="In the morning">
        <p>Open Mission Control and read the morning report:</p>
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
    </div>
  );
}
