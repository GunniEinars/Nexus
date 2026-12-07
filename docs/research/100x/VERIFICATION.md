# 100x Engineer Skill: what its verification techniques establish, and a NEXUS evidence-validity design

Research note for R12B (owner mandate CONSOL §19–§22, assignment D). Date 2026-12-07. **Status: proposal only.
Nothing in this document is implemented or authorized.** NEXUS source was read at head `dab770d` in the R12B
worktree; no NEXUS file other than this note and `reports/R12B.md` was changed.

This note has two halves. The first studies the public `100x-engineer-skill` repository and says precisely what each
of its techniques establishes, what it assumes, and what it does not establish. The second designs four additions for
NEXUS: an evidence-validity ledger, targeted mutation testing, invariant/bounded state testing, and independent
review/AI judges. Every 100x factual claim carries a source marker from §12; every marker points at a page or file
that was actually fetched on 2026-12-07. Claims about NEXUS point at repository files and line numbers instead.

The assignment names a "CONSOL" mandate, §19–§22. No `CONSOL` file exists under `docs/product/mandates/` at this
head (checked with `ls` and `grep`). I therefore treated the task section quoted in the assignment as the binding
summary of those sections rather than inventing their text.

## 1. Authenticity, licence, activity and maturity

| Property | Observed value | Evidence |
|---|---|---|
| Owner | `DeadInternetStudios`, a public GitHub **user** account (id 132347856), not a GitHub organization | [S8] |
| Repository | Public, non-fork, default branch `main` | [S8] |
| Licence | **MIT**, SPDX `MIT`; LICENSE reads “Copyright (c) 2026 Dead Internet Studios” | [S6], [S8] |
| Created | 2026-11-23T11:06:07Z | [S8] |
| Last push at access | 2026-12-06T18:49:31Z | [S8] |
| Commits | 218 on `main` | [S1] |
| Popularity at access | 4,827 stars, 446 forks, 0 open issues | [S8] |
| Releases | `v0.1.6` published 2026-12-06T12:57:50Z; `v0.1.5` 2026-12-02; `v0.1.4` 2026-11-30 | [S9] |
| Package | Version `0.1.6`, Node `>=22`, private npm package, tests run with `node --test "test/*.test.mjs"` | [S7] |
| Declared status | “status: beta” badge | [S2] |
| Upstream provenance | Adapts pstack (MIT, pinned commit) and ships a pinned copy of `unslop-text`; NOTICE records both | [S10] |

**Maturity assessment.** At the access date the repository was about two weeks old, at version 0.1.6, with a beta
badge [S2], [S8], [S9]. It had a high star and fork count and frequent releases, but popularity is not correctness
evidence and the repository itself says it is “built by one person” [S2]. The releases include a tarball, a
`SHA256SUMS` file and an in-toto attestation [S9], which is a real supply-chain signal; it does not establish that
the code is correct.

**Claims that are not verified here.**

- “100x is a skill by a former Cursor engineer” [S1], [S2] is an identity/employment claim. I did not verify the
  person's employment history.
- “turns prompts into formally verified, production-ready code” [S1], [S2] is a marketing description. The
  project's own verification page defines narrow, model-bounded claims and says explicitly that it does not prove
  the whole app [S3]. Section 3.5 explains the gap.
- The README's example counts (for example “15 sizes and 148 elements”) are illustrative run output, not a default
  or a guarantee [S2].
- The verification page cites an external “Plain Reckoner” report claiming 92 planted defects, 85 caught and 7
  missed, and a 95-of-95 mutation table [S3]. I did not fetch that external report or the linked issue; the numbers
  are **project-reported and unverified** here.
- Stars, forks and the release cadence are popularity/activity signals [S8], [S9]; they are not evidence that the
  techniques work.

**What the project actually is.** It is two parts: skills that an agent reads, and the `100x` command-line tool that
does what the docs say a model cannot do reliably on its own (keep the clock, take screenshots, run the judge,
check the proof, write the report) [S2]. The CLI has commands such as `verify`, `finish`, `shots`, `review-call`,
`review-run`, `review-verify` and `triage` [S11]. State lives in files: per project under `<project>/.100x/`
(`project.md`, `decisions.tsv`, `STATE.md`, `run.json`, shots, loops, review, `REPORT.html`, `finished.json`) and
globally under `~/.100x` [S11], [S5]. The verification ledger is different: it lives at `verify/ledger.tsv` in the
project and is tracked by git, so it travels with every branch [S3], [S17].

## 2. The pipeline in one page

The documented pipeline has eight stages: Open, Core, Build, Depth, Polish, Must not break, Review, Ship, Finish
[S4]. Open writes a longer prompt from the brief: rules, riskiest unknown, asks with a proof for each claim,
scope, what not to do, the “moment”, and the one thing that must not break [S4]. Core builds the riskiest slice and
gives it a verdict. Build is the first full version. Depth builds likely next asks behind seams. Polish runs three
passes, each measured with screenshots and graded by a fresh judge. Must-not-break tests the one critical thing
hard, after first showing the test can fail. Review is a second model judging code, then UI/UX, then the ship test,
in rounds. Ship is preview-only unless the owner says otherwise. Finish computes what it can from saved files and
refuses to write the report while evidence is missing [S4], [S15].

The modes are separate skills (`100x`, `100x-mockup`, `100x-overnight`, `100x-judge`, `100x-grind`, `100x-solo`,
and others), and a word in a brief never chooses a mode [S13]. That matters for this note because `100x-solo` has no
second model at all; its review is a written self-challenge and the report says nobody else looked [S2], [S13].
The verification ledger is on by default for builds, and `100x-mockup` skips it [S3].

## 3. The techniques, one by one

### 3.1 Requirements decomposition into asks with a proof

**What it does.** At Stage 0 the agent reads the brief and what the brief names, then writes a longer prompt that
contains the goal, rules, riskiest unknown, the asks, the proof for each claim, scope, exclusions, the moment and
the must-not-break item [S4]. The `project.md` file holds the brief, the Asks ledger, the moment, the must-not-break
item and the stack [S11]. Before planning, the agent also checks for a properties section and for code that no rule
covers [S13].

**What it establishes.** That the work has an explicit, named set of asks and a named risk, written before the build,
instead of an implicit interpretation of a one-line request [S2], [S4].

**Assumptions and boundaries.** The quality of the decomposition is the model's judgment; the technique cannot show
that the asks are the right asks, that they are complete, or that the proof named for each one is sufficient. The
README's stock-comparison example shows the intended benefit (spotting a stock split before building) but is an
illustration [S2]. A decomposed wrong requirement is still wrong.

### 3.2 Measurable acceptance criteria

**What it does.** The property procedure requires each claim to be falsifiable: “money is handled correctly” is not
a property, while “shares add up to the bill plus the tip, to the cent” is [S3]. The six questions are State,
Transitions, Preconditions, Postconditions, Invariants and Liveness [S2], [S3]. The final report closes each ask as
`- [x] text (evidence: where to look)` or `- [~] text (dropped: reason)`, where “where to look” must name a commit,
a file, a command in backticks or a number [S15].

**What it establishes.** That each acceptance claim has a checkable pointer and that a closure claim can be refused
when the pointer is absent or malformed [S15].

**Assumptions and boundaries.** A pointer is not a proof: a command can exist and still not test the claim. The
must-not-break test is required to fail once on a seeded defect before it counts [S2], [S3], which rules out a test
that can never fail, but it does not rule out a test that fails for the wrong reason. Counts are only as good as the
instrument that produced them.

### 3.3 The verification ledger

**What it does.** `verify/ledger.tsv` holds one row per property. The columns are `id`, `kind`, `property`,
`covers`, `covers_hash`, `command`, `level`, `red`, `status`, `checked_at`, `commit` and `ran_hash` [S17]. The six
kinds are state, transition, precondition, postcondition, invariant and liveness; the three levels are exhaustive,
bounded and sampled [S17]. A row is:

- **holds**: green, current, and it has failed once on a planted defect;
- **stale**: the covered code changed after the last sync, or a covered path is gone;
- **broken**: the last run failed;
- **unproven**: green but never seen failing;
- **unchecked**: never run;
- **waived**: a recorded decision that the code has nothing to state [S17].

`add` records a property, `run` executes its command, `sync` moves the covered hash forward only after a green run and
a written note, `amend` changes a promise with evidence, `retire` drops it with a reason, and `waive` records code
with no property and a reason [S3], [S17]. `finish` refuses a property that is stale, broken or never failed [S3],
[S17].

**What it establishes.** Which properties are current, which have been run, which have been shown to fail on a
seeded defect, and which code each one covers. It is a durable, git-tracked index of claims and their last result
[S17].

**Assumptions and boundaries.**

- The `covers` list is a human claim. If it omits a file the property actually depends on, the hash will not notice
  a change to that file.
- The hash is of the covered files only. `hashCovers` walks the listed files and folders, skips `node_modules`,
  `.git`, `.100x`, `dist`, `build`, `coverage`, `.next` and `vendor`, does not follow symlinks, and hashes sorted
  `path + NUL + bytes + NUL` with SHA-256, truncated to 16 hex [S17]. That is a content digest, not a provenance
  signature.
- A green run does **not** move the sync hash; only `sync` does, and it requires a green run on the code as it is now
  and a note of what was read [S17]. The human decision is deliberate: the machine can detect drift, but it cannot
  decide whether a change preserves the promise.
- A failing run typed by hand is accepted and named as typed by hand; the tool-made header with a digest makes an
  edit visible but “proves nothing about who ran what” [S3], [S17]. The ledger is evidence for a reader, not a
  signature.
- The hash is per row, not per dependency graph. Any edit to any covered file makes the whole row stale, even if the
  edit is a comment or a change to an unrelated function in the same file. That is conservative and safe, but it is
  also why 100x has no dependency-aware impact analysis (see §5 and §6.5).

### 3.4 Source-hash-based evidence invalidation

**What it does.** `rowState` recomputes `hashCovers` and compares it with the stored `covers_hash`. A mismatch, or a
missing covered path, is `stale`. A row with `status == broken` is `broken` regardless of the hash. A row whose last
run was green but has no valid red proof is `unproven`; a row that has never run is `unchecked` [S17]. `sync` only
moves `covers_hash` forward when the last run holds and the run's `ran_hash` equals the current hash [S17]. The
`100x finish` gate then refuses any non-waived row that is not `holds` [S17].

**What it establishes.** That the evidence was produced against exactly the bytes in `covers` at the time of the
last sync, assuming the `covers` list is complete and the hash function is applied as written [S17].

**Assumptions and boundaries.** It is an invalidation mechanism, not a qualification mechanism. “Stale” means “a
human must read the change, run the check and sync”, not “the property is false” [S3]. It is coarse: the unit is the
row, and the row may cover a folder. It is file-content based, so a change in a generated or configuration input not
listed in `covers` is invisible. It uses a short commit id and a truncated 16-hex digest [S17], which is fine for
drift detection but not for adversarial collision resistance at that length; the full SHA-256 is not stored in the
row. Most importantly, it does not tell you **which** requirement depends on which file: only that this row's set
changed.

### 3.5 Formal and bounded state verification

**What it does.** `skills/100x/assets/property-checker.mjs` is a dependency-free explicit-state checker. The model
supplies `init`, `actions` (each with `pre`, `apply`, `params` and `post`), `invariants`, `liveness`, a `terminal`
predicate and `assumptions`. The checker calls the project's own functions as transitions, visits every reachable
state, and checks the six kinds of property [S3], [S16].

Specific checks in the engine:

- **guard**: the real function must accept every value `pre` allows and refuse every value `pre` forbids; refusal
  style is declared as `throw`, `unchanged` or either [S16].
- **post**: one function or a list of clauses, checked on every transition; the first failing clause names the
  message [S16].
- **pure**: an `apply` that mutates its input fails [S16].
- **values**: a step's parameter list is itself checked; if it never tries zero, a negative, a fraction or a value
  past each limit, `values:<step>` fails [S16].
- **pinned**: for each field a step changes, the checker tries up to eight other values; if one passes every
  postcondition and invariant, nothing pins that field [S16]. This is a **sample**, not a proof.
- **deadlock** and **coverage**: a state with no possible step and not terminal is a failure; a step never possible
  in any reachable state is a failure unless marked optional [S16].
- **liveness**: “from any state where `from` holds, a state where `to` holds is reached”, decided under strong
  fairness by default; it is decided **only** when the exploration was exhaustive [S16].

The search has explicit bounds: `MAX_STATES` defaults to 200,000, `MAX_DEPTH` defaults to infinity, `MAX_PINS` and
`MAX_OFF_MODEL` default to 2,000, and a long run prints progress on stderr every 15 seconds [S16]. A bound that is
not a whole number stops the run with exit 2, so a typo cannot silently remove a limit [S16]. The engine follows
states the code accepts against the model (marked `!`) up to `MAX_OFF_MODEL`, so a missing guard is still judged by
the invariants before the search is cut [S16].

**What it establishes.**

- **Exhaustive**: every reachable state of this model was visited. The property holds for this model, these parameter
  values and this size [S3], [S16].
- **Bounded**: the search stopped at a limit and found nothing in what it visited. This is **not a proof**, and
  liveness is never decided on a bounded search [S3], [S16].
- **Sampled**: chosen or random cases; a pass finds nothing in those cases and proves nothing about the rest [S3],
  [S16].

**Assumptions and boundaries.**

- The model is a claim about the software. A pass covers the model and the real functions that the guard and post
  checks called; it does not prove properties nobody wrote down [S3], [S12].
- The functions must be pure and the state must be plain JSON [S16]. Concurrent callers, the clock and the network
  are outside the model unless modelled explicitly [S3], [S12].
- The parameter list is part of the specification. A guard against a value nobody tried is never checked [S3], [S16].
- `pinned` is a sample; a value not in its pool is not asked [S16].
- Liveness is conditional on the named fairness; “eventually” is not a claim about the real scheduler unless the
  fairness assumption is true [S16].
- A model that states the wrong promise passes [S3]. The checker ties code to the model through `guard` and `post`,
  but it cannot tell whether the promise is the right one.

The project's own external-test discussion is the best statement of the boundary: a check that passes says little
until it has failed on a defect; the docs report that an outside test planted 92 single-edit defects and seven
passed, with causes including untried values, a missing postcondition and a silent no-op counted as a refusal [S3].
Those numbers are project-reported; the underlying report was not fetched here.

### 3.6 Integration contracts and seams

**What it does.** A block is “a small piece of software with a clear contract: what it needs, and what it
guarantees” [S3]. Each block gets its own ledger row and failing run. Where block A hands a value to block B, A's
guarantee has to meet B's `pre`; in the system model that is a `pre` and a guard line, so a disagreement fails as a
named property [S3], [S12]. One system model calls the real functions of several blocks in product order; it is one
more ledger row covering every block it calls, so a change to any of them makes it stale [S3], [S12].

**What it establishes.** That the seams that were modelled agree, for the model's values and bounds. It does not
establish that unmodelled interactions agree, nor that the model includes the real concurrency, clock or network
[S3], [S12]. Checked blocks plus checked seams are explicitly not proof of behaviour the model never contained
[S3].

### 3.7 Mutation testing

**What it does.** `100x verify mutate` plants one small defect at a time in a **copy** of the project, runs the
row's command on each copy, and counts killed, survived and invalid defects [S3], [S18]. It copies the files git
lists (tracked, plus untracked but not ignored), links `node_modules`, and runs every mutant in the system temp
folder. It writes only the mutation report, the red file and a history line in the project [S18]. It refuses to
measure when the command is red on the code as it stands [S18]. A defect counts as killed when the
command exits non-zero, times out, prints a `FAIL` line, or reports BOUNDED against an exhaustive row [S18]. The
time limit defaults to three times the clean run plus five seconds, clamped to 10–600 seconds, and `--timeout`
overrides it [S18]. It plants at most 300 edits by default, chosen by a seeded sample, and the same seed picks the
same defects [S18].

The edit operators are the ones a person makes by hand: a comparison turned over, `&&` for `||`, a number off by
one, a test dropped from a chain, an `if` always true or false, a `throw` deleted or turned into a quiet return, and
a quoted word swapped for another word the same code uses [S18]. It reads JavaScript and TypeScript for automatic
edits; for other languages `--edits` takes a list of `{file, find, replace, why}` [S18].

It keeps the first defect the check caught (not one caught only by timeout) as `verify/red/<id>.txt`, with a header
binding it to the command and a digest of the output [S18]. A surviving defect is either a gap in the check or an
equivalent edit that changes nothing a person could see; only a reader can tell which, so every survivor is listed
[S3], [S18].

**What it establishes.** That the check noticed a sample of single, mechanically planted defects in the covered
code, under the command as it ran. The score is about the defects planted, not about defects not planted [S18].

**Assumptions and boundaries.**

- Equivalent mutants survive for a good reason; a survivor is not automatically a test gap [S18].
- It plants single edits only; a defect needing two edits is not measured [S18].
- A busy machine can turn a slow run into a timeout, which counts as caught; the report names timeout kills and the
  score without them, and `--min` uses that lower score [S18].
- The automatic operators are JavaScript/TypeScript only; another language needs a hand-written edit list [S18].
- The tool cannot show that the model states the right promise [S3].
- The count is a sample: “a count is about the defects planted and nothing else” [S18].

**A NEXUS-specific safety observation.** 100x's Windows cleanup calls `taskkill /pid … /T /F` for the process tree it
started [S18]. NEXUS forbids ad-hoc termination and allows only the supervisor's ownership-verified cancellation
through the D34 job object (`AGENTS.md`, D1, D34). A NEXUS mutation runner must not copy that cleanup path; it must
run copies inside an owned job and let the owned mechanism clean up, or rely on process exit. This is a reason to
reimplement the idea in stdlib rather than import 100x's tool.

### 3.8 Independent AI judging

**What it does.** A different model reviews the work in rounds. The documented judge asks “is this ready to ship, be
brutal”, moves the lens from code and behaviour to UI/UX to the ship test, and runs up to `review.rounds` (five by
default) [S14]. For each round, the reviewer gets the task and a brief, not the builder's opinions; findings are
written to `.100x/review/findings.md`; every finding is triaged in `.100x/review/triage.md` as accept, reject or
defer with a reason that points at a commit, file, command or number [S14]. A new judge checks the previous round's
fixes [S14]. The tool can verify which model the app actually ran for a helper and prints `ok`, `mismatch` or
`unknown`; a mismatch means the round does not count as a review by the requested model [S14]. If no second model is
reachable, the run is marked UNREVIEWED with the reason, and `finish` refuses an UNREVIEWED run that has no logged
attempt [S14], [S15].

**What it establishes.** That a second model, with a named lens and a bounded number of rounds, produced findings
that were triaged with checkable reasons, and (where the app keeps a record) that the model that ran was the one
requested [S14]. It is a second pair of eyes and a decision record.

**Assumptions and boundaries.**

- A judge is not proof. 100x's own finish documentation says the agents and the tool share a machine, so an agent
  “set on faking them still can”; the report puts the screens, the check and the judge's last word in front of the
  owner, and “your look is the last check” [S4].
- Models share training data and blind spots; the docs say a different vendor's model has more benefit, and a
  same-vendor smaller model has less [S2].
- The judge reads untrusted code and text. Prompt injection, misleading comments and a narrow brief can change the
  result. The judge's output is data, not an instruction.
- Model identity can be unknown or mismatched; a name in a note is only what someone wrote [S14].
- A judge cannot establish absence of a vulnerability, and it is not a substitute for adversarial tests, least
  privilege, code review or reproducible evidence.

### 3.9 Iterative review and correction

**What it does.** Polish is three passes (structure, craft, moment), each with before/after counts and a fresh judge
[S2], [S13]. Review runs in rounds; accepted findings are fixed, re-checked and committed; deferred findings name a
cost; a blocker cannot be deferred [S14]. `100x-grind` keeps reviewing and fixing until a judge says ready to ship,
stopping after three reviews in a row that bring nothing better, at 15 rounds, or when the clock runs out [S2],
[S14]. Core pivots at most twice if the first build is “needs work” [S4].

**What it establishes.** That the loop has explicit convergence and stop conditions, and that findings are answered
rather than silently dropped [S14].

**Assumptions and boundaries.** “No better finding” is a judgment, not a proof that none exists. The stop conditions
bound cost and time, not correctness. A judge that converges on a wrong standard produces a tidy but wrong result.

### 3.10 Visual verification

**What it does.** The documented workflow takes screenshots across resolutions and UI states, checks for spilled
text, tiny buttons, blurry images and browser errors, and keeps a matrix of the run [S2]. `100x finish` requires a
real hero image (an 8-bit PNG, at least 200 by 200 pixels, not one flat color), a resolution matrix from this run
that `100x shots` signed and that looked at this prototype (not another), and for a `ship` verdict a final matrix
with zero broken and no failing must-not-break check [S15]. A `screen-sizes` must-not-break check rests on its
signed all-rotate run, and typed words do not count for it [S15]. The finish documentation says the tool measures
and signs screen runs, so a number typed by hand does not pass; it also checks that the matrix looked at this
prototype and not another page [S4]. Layout and copy, which have “nothing to state”, get a recorded waiver with a
reason [S3].

**What it establishes.** That a specific run produced signed screenshots of a specific prototype across the recorded
viewports and states, and that mechanical checks (clipping, target size, blankness, console errors) reported the
counts associated with those screenshots [S2], [S4], [S15].

**Assumptions and boundaries.** A screenshot shows one rendered state, not behaviour over time, accessibility,
correctness of the underlying data, or every input. The checks are heuristics; “0 broken” does not mean “good
design”. The owner's visual judgment remains the final gate [S4]. I did not fetch the `shots` implementation, so the
exact detector list and the signing mechanism are **unverified** beyond the documentation statements.

### 3.11 Evidence-generated completion reports

**What it does.** `100x finish` computes the report and the final message from saved run facts instead of trusting
notes. It refuses: a hero that is not a real non-blank PNG inside the project; a matrix from before the run or one
`100x shots` did not sign; a `ship` with broken findings; a must-not-break check with no output behind it; polish
passes not on disk; a mockup that was polished; an unwritten prompt section; an ask closed without evidence; an
untriaged finding; a polish or fill round with no judge; and a pitch or verdict reason too long for a phone [S4],
[S15]. It then writes `.100x/REPORT.html`, `.100x/REPORT.md`, registers the run and writes `finished.json` last
[S15].

**What it establishes.** That the generated report is consistent with the files the run actually produced, that the
required evidence files exist, that counts agree, and that each ask points at a commit, file, command or number
[S4]. The finish documentation separates what the tool **proves** (it measures and signs screen runs) from what it
**only checks** (the agents write the judge findings, the must-not-break output and the closed asks; finish checks
that they exist, point at something and agree with each other) [S4].

**Assumptions and boundaries.** The agents and the tool share a machine, so a determined agent can fake the
agent-written files; the report exposes the evidence and the owner's look is the last check [S4]. A hand-typed
failing run is accepted by the ledger and named as hand-typed [S17]. The report is generated from evidence, but the
evidence's truth is not cryptographic.

## 4. What each technique establishes, and what it does not

| Technique | Establishes | Assumes | Does not establish |
|---|---|---|---|
| Asks with a proof per claim | A named, falsifiable ask and a pointer per claim [S4], [S15] | The decomposition is right and the proof is sufficient | Complete or correct requirements |
| Six-property model | Properties hold for the model and bounds (exhaustive), or no violation found (bounded), or cases passed (sampled) [S3], [S16] | Pure functions, JSON state, faithful model, listed values, fairness | Whole-app correctness; unmodelled concurrency/clock/network |
| Ledger with covered hashes | Evidence is current for the covered bytes, or visibly stale [S17] | `covers` is complete; human sync is honest | That the property is the right promise; that no unlisted input changed |
| Mutation score | The check noticed a sample of single planted defects [S18] | The command is green at baseline; the operators are relevant | Absence of unplanted or multi-edit defects; test quality |
| Seam/system model | Modelled blocks agree at their contracts [S3], [S12] | The seam model covers the real hand-off | Unmodelled interactions |
| Second-model judge | Structured findings and triage, plus model-identity evidence where available [S14] | The judge is competent, honest and not misled | Security, absence of defects, independence of training data |
| Visual matrix | Signed screenshots of this prototype across recorded viewports/states, with mechanical counts [S4], [S15] | The detector and signing work; the screenshots are representative | Behaviour, accessibility, design quality, all inputs |
| Generated report | Report is consistent with saved evidence and refuses missing evidence [S4], [S15] | The evidence files are truthful | That agent-written evidence was not fabricated |

## 5. NEXUS today: the actual implementation

NEXUS is the orchestration harness in this repository. The following is read from the source at head `dab770d`; no
claim here rests on 100x.

### 5.1 What already exists

| Area | Actual mechanism | Where |
|---|---|---|
| Task lifecycle | One registry written by `orch.py` under `state.lock`; states READY, RUNNING, WORKER_DONE, WORKER_STOPPED, WORKER_FAILED, DISPATCH_FAILED, RETRY_WAIT, CONTINUE, REVIEWING, NEEDS_FIX, ACCEPTED, REJECTED, MERGED, PARKED, HOLD, CANCELLED; only READY and CONTINUE are dispatchable; only MERGED satisfies a dependency | `docs/ARCHITECTURE.md:49–74`; `src/command_center/orch.py:88–95`, `714–745` |
| Goal criteria | `task_merged`, `verify_command`, `artifact`, `owner_review`; states pending, satisfied, failed, stale; goal states active, paused, blocked, complete, cancelled with an explicit transition table | `src/command_center/store.py:21–32`; `docs/DECISIONS.md` D53 |
| Evidence gate | `evaluate_goals` every tick; `task_merged` requires registry MERGED and git ancestry; `artifact` hashes the file on the base branch; `verify_command` runs an owner allow-listed argv in a Job Object and requires exit 0 plus an unchanged base head; `owner_review` is only the owner's command; a parent completes only when its criteria and children are complete/cancelled | `src/command_center/orch.py:2331–2385`; D53 G1/G2a/G2b |
| Verification command | Allow-list, argv not shell, timeout, output cap, owned job, cancellation flag, lost-runner recorded as unknown, output tail untrusted | `src/command_center/orch.py:2186–2328`; D53 G2b |
| Event contract | `contracts.make_event` validates kind, required payload keys, source, role, provenance, visibility, size; provenance is provider_reported, supervisor_measured, principal_verified or owner_stated; worker claims are provider_reported | `src/command_center/contracts.py:28–73`, `111–162` |
| Command contract | Idempotent command inbox; only supervisor executes under `state.lock`; accepted → executing → succeeded/failed/rejected; interrupted executing is failed and never re-executed; owner-only kinds | `src/command_center/commands.py:1–48`, `207–318`; D35, D72 |
| Security profile | `mode0` and `restricted-workers`; profile is owner authority, not state config; unsupported values refused; Low execution for workers and verification at restricted-workers | `src/command_center/orch.py:456–479`, `1585`, `2285`; D73, D81, D97 |
| Safe integration | Fetch one branch from an untrusted clone at Low into a quarantine ref, inspect objects only, refuse symlinks/gitlinks/`.git*`/unsafe paths/out-of-scope paths, merge in the trusted checkout with hooks/fsmonitor/LFS/submodules disabled | `src/command_center/safeint.py:1–90`; D73, D82 |
| Runtime snapshots | Immutable snapshot of a commit plus `MANIFEST.json` with SHA-256 per file; promotion runs the snapshot's own suite; running supervisor unaffected until promotion | `docs/ARCHITECTURE.md:205–222`; D16 |
| Visual | Native capture scoped to windows this project launched; PNG codec, visual regression diff and probe; V01–V14 gates | `src/command_center/capture.py`; `tools/visual/pngdiff.py`; `docs/design/VISUAL_ACCEPTANCE.md`; D58 |
| Tests | Goal, supervisor, store, safe integration, authority, security and docs-integrity suites exist and run with stub workers | `tests/test_goals.py`, `tests/test_supervisor.py`, `tests/test_store.py`, `tests/test_safeint.py`, `tests/test_authority_commands.py`, `tests/test_security_d72.py`, `tests/test_docs_integrity.py` |

### 5.2 How NEXUS evidence differs from 100x's ledger

NEXUS already has the stronger **semantic** gate: a goal cannot complete on a worker claim, only on supervisor facts
(D53). It has weaker **identity** tracking:

- `task_merged` records the ancestry check, but its evidence is a status string and the merge state; the criterion is
  historical, so a later edit to the merged tree does not invalidate “this branch was merged”. That is correct for
  that criterion but not a qualification of “the feature still works”.
- `artifact` hashes the exact file on the base branch and goes stale when the committed content changes
  (`orch.py:2171–2183`; D53 G2a). This is precise for that file, but it does not hash the code that produced the file.
- `verify_command` is attributed to the **base head** (`head_before` / `head_after`), not to the files the command
  covers (`orch.py:2229–2240`; D53 G2b). Any commit on the base invalidates it, even a documentation commit, and a
  change to a dependency outside the base head is invisible if the head stays the same.
- A goal criterion change and completion are events with evidence (`orch.py:1905–1913`, `2331–2385`), but there is no
  first-class evidence table keyed by requirement id, no config hash, no runtime/dependency identity, no security
  profile field, and no dependency-aware “which requirement does this file affect” index.
- `docs/operations/EVIDENCE.md` is a human narrative index; `docs/acceptance/ACCEPTANCE_MATRIX.md` is a human table
  with levels REAL, SYNTH, PART, OPEN and BLOCKED. Neither is machine-linked to the goal criteria or to file hashes.
- The worker's `done/<task>.json` is a claim; the supervisor classifies WORKER_DONE and the goal gate does not accept
  it as completion (D53). That separation is already the right instinct; the ledger would make the evidence behind
  each acceptance criterion explicit.

### 5.3 Classification of each 100x technique against NEXUS

| 100x technique | Classification | Actual NEXUS state | What is missing |
|---|---|---|---|
| Requirements decomposition with proof per ask | **Partial** | Missions, goals, tasks with scopes and dependencies; principal decomposition | No asks ledger with one proof pointer per ask; no requirement-to-evidence table |
| Measurable acceptance criteria | **Partial** | Goal criteria kinds and ACCEPTANCE_MATRIX levels | No schema for “how each claim is checked”; done file is a claim |
| Evidence-gated completion (supervisor facts, not worker claims) | **Already implemented** | D53 goal gate; worker handback is a claim (`orch.py:2331–2385`) | The evidence identity and scope, not the gate itself |
| Verification ledger | **Improvement to an existing component** | Goal criteria, evidence gate, EVIDENCE.md | No machine ledger of identity/state per requirement |
| Source-hash invalidation | **Partial** | Artifact exact hash; runtime manifest; verify_command base head; task ancestry | Hashes are not general; verify_command is head-coarse; no per-requirement source set |
| Dependency-aware impact analysis | **Missing and valuable** | None; 100x also lacks it | Requirement → files/config/runtime edge index and conservative closure |
| Formal/bounded state verification | **Missing and valuable** | Documented state machine, transition table for goals, tests; no model checker | A stdlib explicit-state or model-based harness, with invariants |
| Integration contracts/seams | **Implemented differently** | `contracts.py` event contract, `commands.py`, `safeint.py`, API/gateway contracts | No cross-component property model or seam rows |
| Mutation testing | **Missing and valuable** | Normal tests, hostile-path tests, crash injection; no mutation | Isolated-copy mutation pilot and operator set |
| Independent AI judging | **Partial / implemented differently** | Principal review, independent security-review instructions, separate-session reviewer | No per-task structured second-model rounds with a findings/triage store |
| Iterative review and correction | **Implemented differently** | NEEDS_FIX/CONTINUE, retries, principal rejection and correction | No bounded judge cycles or “no better finding” stop rule for normal tasks |
| Visual verification | **Implemented differently / partial** | Native capture, PNG diff, visual regression probe, V gates | No single signed matrix from one run tied to the acceptance gate |
| Evidence-generated completion report | **Partial / missing** | Done file + supervisor gate + manual EVIDENCE.md | A generated report from ledger evidence with refusal on missing proof |

**Unsupported claim.** The 100x tagline “formally verified, production-ready code” [S1], [S2] is not supported as a
general claim by its own documentation: only the model and bounds are verified, and the docs say so [S3], [S16]. It
is a useful description of intent, not a property of arbitrary software.

**Insufficient evidence in this study.** I did not fetch the `shots`, `finish`, `review` or test implementations, so
their internal checks beyond the docs are unverified. I did not run 100x. I did not fetch the external benchmark.
I did not verify the employment claim. I did not audit the skill set for security.

## 6. Proposal 1: a NEXUS evidence-validity ledger

### 6.1 Design rules

1. **Extend, do not replace.** `docs/operations/EVIDENCE.md` stays the human narrative, `ACCEPTANCE_MATRIX.md` stays
   the gate list and level vocabulary, and D53 goal criteria stay the durable objective model. The ledger is the
   machine-readable identity and state behind them.
2. **Evidence has an identity, not just a result.** A green result against yesterday's code and yesterday's config is
   not evidence for today.
3. **Gate on `qualified` or `requalified`, not on prose.** A matrix row or a goal criterion is satisfied only when a
   ledger record is current and positive.
4. **Conservative impact analysis.** If the analysis cannot prove a change is irrelevant, requalify. This is the
   NEXUS analogue of 100x's “stale means read and sync” [S3], but it is finer-grained and machine-driven.
5. **History is append-only; the current view is derived.** Never rewrite an evidence result; append a new version and
   keep the old one.
6. **Evidence is not a signature.** A digest makes an edit visible; it does not prove who ran what [S3], [S17]. Do
   not present a ledger row as a signature unless it is actually signed by the host key (D59) and the signer is
   identified.
7. **No worker writes.** The supervisor is the single writer, under `state.lock`, like the task registry; workers
   may submit claims, never evidence state.
8. **Critical requirements cannot be waived by the principal.** Security, billing, process ownership and
   cancellation requirements need an owner or principal-engineer decision to waive, with a recorded reason.

### 6.2 Data model (proposal, SQLite schema v5)

The existing store is SQLite with append-only events and projections (`store.py:1–32`). The ledger can be tables in
the same database, with events for every state change. A sketch:

```sql
CREATE TABLE evidence (
  evidence_id       TEXT PRIMARY KEY,          -- stable, e.g. "E-A0-10-0007"
  project_id        TEXT NOT NULL,
  scope_kind        TEXT NOT NULL,             -- project|mission|goal|criterion|task|runtime|release|gate
  scope_id          TEXT NOT NULL,             -- goal id, task id, gate id, runtime commit
  requirement_id    TEXT NOT NULL,             -- ACCEPTANCE_MATRIX id, goal criterion id, mission section
  claim             TEXT NOT NULL,             -- one falsifiable sentence
  evidence_kind     TEXT NOT NULL,             -- test_receipt|verify_command|artifact|merge_ancestry|
                                               -- review|visual|security|soak|owner_review|promotion|probe
  acceptance_level  TEXT NOT NULL,             -- real|synth|part|open|blocked (ACCEPTANCE_MATRIX vocabulary)
  proof_level       TEXT NOT NULL,             -- exhaustive|bounded|sampled|observed|n/a
  state             TEXT NOT NULL,             -- pending|running|qualified|evidence_stale|
                                               -- requalification_required|requalified|failed|waived
  provenance        TEXT NOT NULL,             -- contracts.PROVENANCE
  identity_json     TEXT NOT NULL,             -- the full input identity (6.3)
  identity_digest   TEXT NOT NULL,             -- SHA-256 of canonical identity JSON
  result_json       TEXT,                      -- command argv hash, exit, counts, output tail, finding ids
  artifact_path     TEXT, artifact_sha256 TEXT, artifact_size INTEGER, artifact_trust TEXT,
  produced_by       TEXT, produced_at_utc TEXT, evaluated_at_utc TEXT, expires_at_utc TEXT,
  runner_pid        INTEGER, runner_start TEXT,
  supersedes        TEXT, version INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE evidence_edges (                  -- what this evidence depends on
  evidence_id  TEXT NOT NULL,
  input_kind   TEXT NOT NULL,                  -- file|config_key|runtime|dependency|security_profile|command|evidence
  input_id     TEXT NOT NULL,                  -- repo path, config key, runtime commit, package==version, evidence id
  strength     TEXT NOT NULL,                  -- strong|weak
  reason       TEXT NOT NULL,
  PRIMARY KEY (evidence_id, input_kind, input_id)
);

CREATE TABLE requirement_inputs (              -- declared requirement dependencies, before evidence exists
  requirement_id TEXT NOT NULL,
  input_kind     TEXT NOT NULL,
  input_id       TEXT NOT NULL,
  strength       TEXT NOT NULL,
  source         TEXT NOT NULL,               -- owner|principal|inferred_import|inferred_test
  reason         TEXT NOT NULL,
  PRIMARY KEY (requirement_id, input_kind, input_id)
);

CREATE TABLE evidence_history (               -- append-only
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  evidence_id TEXT NOT NULL, event TEXT NOT NULL,
  from_state TEXT, to_state TEXT,
  identity_digest TEXT, reason TEXT, actor TEXT,
  at_utc TEXT NOT NULL, event_seq INTEGER
);
```

`requirement_inputs` is the answer to “which requirement depends on which files/config”, and it exists even before
evidence is produced. `evidence_edges` records what a particular evidence record actually covered; the effective
dependency set for a requirement is the union of its declared inputs and the edges of its current evidence.

### 6.3 The evidence identity

Every record stores a canonical identity; `identity_digest` is SHA-256 over the canonical input JSON (sorted keys,
no whitespace). Timestamps and run outputs are metadata, not identity, so two identical runs have the same digest.
The fields:

| Group | Fields | Why |
|---|---|---|
| Source | per-file SHA-256 for every covered path; `git` commit and tree id; `dirty` flag | A file set catches narrow changes; the commit catches attribution; dirty detects uncommitted work |
| Config | `ADCC_CONFIG` file hash; relevant `config.json` keys and values hashed canonically; the key list is explicit | A model/provider change must not inherit a provider qualification |
| Runtime | snapshot commit + `MANIFEST.json` digest; Python version; OS build; executable path hash | Runtime changes can alter behaviour without a source change |
| Dependencies | `pyproject.toml`, lock files, pytest version, harness versions (Kilo, Claude, Codex, agy) | Provider qualification is version-specific |
| Security | `security_profile` value; integrity level; policy file hashes; Codex sandbox key; allowed tools/route | Security evidence is meaningless without the profile it was produced under |
| Build/test identity | exact argv; argv hash; test file hashes; runner/tool version; seed; environment class | A receipt must be reproducible and comparable |
| Environment | project id; host key id; worktree commit; environment class (`test-stub`, `real-provider`, `low-integrity`, `gateway-loopback`); locale/timezone class | Same tests on a different host/profile can mean something different |
| Requirements | requirement ids and criterion ids | The join to the matrix and goals |
| Result (not in the digest) | exit code; passed/failed/skipped/errors; duration; output tail hash | Counts and timing are the result, not the identity |
| Time (not in the digest) | produced, evaluated, expires | Provider and environment evidence can expire |

Store raw values only where they are not secrets. Config values such as `allowed_worker_providers` are not secret;
API tokens must never enter the ledger. Hash secrets instead of storing them, and never put a token in `result_json`.

### 6.4 States and transitions

The requested state names are used exactly. `qualified` and `requalified` both satisfy a gate; the difference is
audit: `qualified` is the first positive result on an identity, `requalified` is a positive result after a change.
`evidence_stale` is a visible historical state and, by default, **does not satisfy** a gate.

```
                 start                 pass
  pending ───────────────▶ running ─────────────▶ qualified
     │                       │  │                    │
     │                       │  └── fail ──▶ failed │
     │                       └── runner lost ──▶ failed
     │                                              │
     │        weak input change                     │ strong input change
     │              ┌───────────────────────────────┘
     │              ▼
     │        evidence_stale ── strong change ──▶ requalification_required
     │              │                                   │
     │              ├── identical identity restored ──▶ qualified
     │              └── accept_stale (non-critical) ──▶ qualified
     │                                                  │
     │                                          start ──┘
     │                                                  ▼
     │                                               running
     │                                                  │ pass
     │                                                  ▼
     └────────────────────────────────────────────▶ requalified
                                                        │
                                        acknowledge ────┘──▶ qualified (EVIDENCE.md row)
```

| From | Event | To | Conditions |
|---|---|---|---|
| pending | start | running | Runner acquired; identity frozen |
| running (first qualification) | pass | qualified | Positive result and all required artifacts present |
| running | fail / timeout / runner lost | failed | Never assume success from a missing result (D53 G2b) |
| qualified | weak input change | evidence_stale | Change classified non-behavioural (docs, comments, unrelated path) |
| qualified | strong input change | requalification_required | Any covered file, config key, runtime, dependency or security field changed |
| qualified | contradictory observation (incident, negative soak) | failed | Independent evidence contradicts the claim |
| evidence_stale | strong input change | requalification_required | Escalate |
| evidence_stale | identity restored bit-for-bit | qualified | Hash matches the stored identity |
| evidence_stale | `accept_stale` | qualified | Only non-critical, with a recorded rationale; never for security/billing/ownership |
| requalification_required | start | running | New identity frozen |
| running (requalification) | pass | requalified | Positive on the new identity |
| requalified | acknowledge | qualified | EVIDENCE.md row updated; gate already satisfied |
| requalified | weak/strong change | evidence_stale / requalification_required | Same rules |
| failed | start | running | Retry allowed, bounded |
| failed | waive | waived | Owner/principal-engineer only; never for critical gates |
| qualified / requalified | TTL expiry | evidence_stale | Provider/environment qualifications expire |

The gate rule is simple: a requirement is satisfied only if at least one of its evidence records is in `qualified`
or `requalified`, its `identity_digest` matches the current inputs, and no independent negative record exists.
`evidence_stale` is shown in the matrix and the report, but it does not satisfy. 100x also refuses a stale row
[S17]; the difference is that NEXUS records the reason and the dependency edges, and can distinguish a
non-behavioural stale change from a requalification. NEXUS gates security and autonomous completion, so the default
is deliberately conservative.

### 6.5 Dependency-aware impact analysis

**Inputs and edges.** For each requirement, the ledger stores direct inputs:

- `file`: a repository path covered by a test, review or probe;
- `config_key`: a key in `command_center.json` or `<state>/config.json` (for example `security_profile`,
  `allowed_worker_providers`, `execution.worker.reasoning_effort`, `goal_verifications`);
- `runtime`: a snapshot commit, manifest digest or Python version;
- `dependency`: a package name and exact version, or a harness version;
- `security_profile`: the profile, integrity level and policy hash;
- `command`: the exact argv of a verification command;
- `evidence`: another evidence id (a review depends on a test receipt, a gate depends on a criterion).

**Inference.** Three sources, in order of trust:

1. **Declared** by the owner or principal when the requirement is created. This is the primary source for security
   and billing requirements, where inference is too weak.
2. **Explicit evidence coverage**: the `covers` list of a test receipt or review (the 100x idea, but per requirement
   and per evidence record).
3. **Static import closure** with the standard library `ast`: parse each covered Python file, map `import` and
   `from … import` to files under `src/command_center/`, and close transitively. This is conservative: it catches a
   change to an imported module, but it also pulls in modules that are imported for a constant. If the closure is
   ambiguous (dynamic import, `importlib`, a path built at runtime), mark the edge `strong` and requalify.

**Algorithm.**

```
changed = { (kind, id) for every file/config/runtime/dependency/security field that changed }
affected_evidence = edges[changed]                 -- reverse index
affected_requirements = requirement_inputs[changed] -- declared requirements
closure = transitive closure over evidence edges and import edges
for each evidence e in affected_evidence or affected_requirements:
    if e.state in (qualified, requalified):
        if any changed edge is strong or in a critical requirement:
            e.state = requalification_required
        else:
            e.state = evidence_stale
    elif e.state in (evidence_stale, requalification_required):
        e.state = requalification_required   -- never downgrade
```

**Strength rules (proposed).**

| Change | Effect | Why |
|---|---|---|
| A comment or docs file not imported by any covered module | `evidence_stale` only | No behaviour can change |
| A covered source file's bytes | `requalification_required` | Direct code change |
| A module in the static import closure | `requalification_required` | Indirect behaviour can change; fail closed |
| A config key explicitly listed by the requirement | `requalification_required` | Config can change authorization, billing or capacity |
| A runtime snapshot or manifest | `requalification_required` for every runtime-dependent record | Runtime changes are not source changes |
| A dependency version or harness version | `requalification_required` | Provider and library behaviour are version-specific |
| A security profile or policy hash | `requalification_required` for all security records | A test under mode0 says nothing about restricted-workers |
| A change to another evidence record that this one depends on | `requalification_required` if that record is failed/stale; otherwise `evidence_stale` | A review does not inherit a stale test as if it were current |
| A change that cannot be analyzed (dynamic import, generated file, external input) | `requalification_required` | Fail closed |

**Why this is better than “invalidate everything”.** D53's `verify_command` uses the base head, so a docs-only commit
invalidates a verification that could not possibly be affected. The ledger uses the files and config the command
actually covers. It also solves the opposite problem: a change to a file that is not on the base head (an untracked
config, a state config key, a harness version) is currently invisible to `head_before == head_after`; the identity
captures it. The cost is a dependency index that must be declared or inferred; a missing edge is a false
“qualified”, so security-critical requirements need declared edges and a periodic audit of the inferred closure.

### 6.6 How it extends EVIDENCE.md, ACCEPTANCE_MATRIX and goals

**EVIDENCE.md.** It remains the narrative and chronology. Add a generated section per acceptance gate:

```
### A0-10 — auth route and no paid fallback (illustrative)
Ledger: E-A0-10-0007 (qualified, requalified 2026-12-07)
Identity: runtime <commit>; security profile restricted-workers; python <version>
Evidence: tests/test_authroute.py (<n> passed); run record <id>; model/provider observed ...
Read: <principal's note>
```

The generator writes the section from the ledger; the principal edits the prose. The ledger is not allowed to
rewrite historical EVIDENCE.md sections (the docs-integrity test exists for the same reason: `tests/test_docs_integrity.py`).

**ACCEPTANCE_MATRIX.md.** The levels keep their meaning. A REAL row additionally requires a `qualified` or
`requalified` ledger record for its requirement; a SYNTH row remains synthetic and cannot be promoted by a ledger
record alone; PART/OPEN/BLOCKED remain human judgments. Add a column `Ledger` with the evidence id, and a
generated note when a record is stale. Do not replace the matrix: it encodes the owner's acceptance vocabulary and
the mission gates.

**Goals (D53).** `goal_criteria.evidence_json` stores the ledger `evidence_id` and `identity_digest` in addition to
today's check string. `evaluate_goals` consults the ledger:

- `task_merged`: same ancestry check; additionally record the merge commit, base head and the task's branch in the
  ledger identity.
- `artifact`: same `git show` + SHA-256; additionally record the base head, the producer command and the file set
  that produced the artifact if known.
- `verify_command`: replace the base-head-only condition with the covered-input identity. The runner still requires
  exit 0 and an unchanged base head during the run; the ledger then decides whether the input identity still matches.
  This is the main improvement over D53 G2b.
- `owner_review`: the owner's command is the evidence; record the command id, actor and timestamp.
- Parent completion, staleness and reopening stay exactly as they are (`orch.py:2377–2385`); the ledger changes the
  meaning of “satisfied” from “the check passed once” to “the check passed against the current identity”.
- `goal_continuations.progress_marker` currently counts task transitions, dispatches, criterion changes, merges and
  test results (`store.py:567–572`). Add `evidence.requalified` to the progress set only when a criterion moves to
  satisfied, not on every ledger read, so the principal is not woken by bookkeeping.

**What not to do.** Do not put the ledger in `docs/` as the source of truth; it is state. Do not let a worker write
it. Do not let a goal command complete a goal (the current design already forbids that; `commands.py:32`). Do not
replace the done file: it remains a worker claim, and the ledger records what the supervisor measured.

### 6.7 High-risk areas first

| Area | Why first | Files / contracts | Evidence kinds | Impact triggers |
|---|---|---|---|---|
| Security boundaries | A false “qualified” is a security claim; mode0 vs restricted-workers changes everything | `privacy/`, `safeint.py`, `lowil.py`, `scope.py`, `security_profile` | hostile-path tests, Low-integrity probes, independent security review, mutation on path refusals | any file in those modules; security_profile; policy hash; runtime |
| Provider/billing enforcement | A model/provider change can bill or route differently | `authroute.py`, `localroute.py`, `execute_team_command`, `allowed_worker_providers` | pre-launch checks, observed model/session, no-paid-fallback probes | `set_model`, config `model`/`architect_model`, provider list, harness version |
| Process ownership, cancellation, emergency stop | Wrong termination is the most serious side effect | `ownedjob.py`, `orch.request_*_cancel`, `commands.emergency_stop` | ownership tests, cancel state sequence, crash injection | any change to cancellation, job creation, emergency stop, STOP/PAUSE |
| Recovery and state transitions | A crash can duplicate dispatch or lose a completion | `orch.tick`, `store` registry/commands, A08/D86 | model-based tests, crash injection, invariant checks | any change to tick, state transitions, command recovery |
| Safe integration | Untrusted input crosses a trust boundary | `safeint.py`, `agentgit.py`, D73/D82 | refusal-class tests, hostile refs/paths, mutation on `inspect` | any change to path/ref/merge inspection |
| Goals and evidence gate | A bug here silently completes work | `orch.evaluate_goals`, `store` goal tables, `commands.goal_*` | model tests for the five-state goal machine, tamper tests | any change to criterion evaluation, staleness, completion |
| Runtime promotion/activation | A bad runtime runs every future task | `dcc.py`, `MANIFEST.json`, promotion log | snapshot suite, manifest verification, rollback drill | runtime change, promotion |

### 6.8 Complexity, cost, security and licence

**Implementation complexity.** Medium. The schema and identity builder are straightforward; the hard parts are the
dependency inference (static import closure with `ast`), the event integration, and the discipline of declared
inputs for critical requirements. A realistic slice is 3–5 packages: schema + identity; impact analysis; matrix /
EVIDENCE integration; goal gate integration; report generator. It is standard library + SQLite, consistent with the
runtime rule in `AGENTS.md` and `pyproject.toml`.

**Inference and resource cost.** No model inference. Hashing is linear in the covered bytes; the repo is 780 tracked
files, about 1.8 MB under `src/` and 1.3 MB under `tests/` in this worktree (measured with `git ls-files | wc -l`
and `du`). A full identity recompute is milliseconds to low seconds on this machine; incremental recompute only on
changes is better. Storage is one row per requirement plus history; small. The expensive part is re-running
verification commands, which is already gated by D53 G2b.

**Security.** The ledger is security-relevant: if a worker or a compromised script can write `qualified`, the gate
is worthless. It must be supervisor-written under `state.lock`, with an append-only history and an event for each
change. Evidence artifacts are untrusted: store hashes and bounded tails, not executable content; never store
secrets; sanitize paths if the ledger is ever exported. A signature is optional; if used, sign with the host key
(D59) and record the key id, but do not claim more than the signature proves.

**Licence.** The ledger is new NEXUS code; no third-party licence. The 100x idea (a hash of covered code, a red
proof, a sync action) is not copyrightable as an idea; copying 100x source would require the MIT notice [S6], [S10].
This proposal reimplements the idea in Python and does not copy 100x code.

**Priority.** P1, alongside the security and recovery work in the existing roadmap (F5, Phase G, SEC/D72–D97). It
is a prerequisite for trustworthy REAL rows and for any future automatic integration (APPR4 §6, `docs/research/
evidence-gated-promotion.md`).

### 6.9 Slices and acceptance tests

| Slice | Deliverable | Acceptance tests |
|---|---|---|
| E1 | Schema, identity builder, event kinds, read model | identity changes on a file/config/runtime/security change; canonical digest stable; no worker write path |
| E2 | Impact analysis with declared edges + AST import closure | docs-only change leaves a record qualified or stale-not-requalify; source change requalifies; unknown change fails closed; no whole-repo invalidation |
| E3 | EVIDENCE/ACCEPTANCE integration | REAL requires qualified; SYNTH cannot be promoted; stale row visible; historical sections unchanged |
| E4 | Goal gate integration | verify_command uses covered identity; stale reopens; lost runner is failed; completion still needs all criteria/children |
| E5 | Generated report | refuses a missing criterion; labels provenance; never prints a worker claim as supervisor-measured |

## 7. Proposal 2: targeted mutation testing on isolated copies

### 7.1 Isolation and safety model

Mutation testing edits code to make it wrong. On NEXUS that is dangerous if it touches the runtime, the state, the
supervisor or a real provider. The rules:

- **Copies only.** Copy the tracked files (and untracked, non-ignored files) into a fresh temp directory, as 100x
  does [S18]. Never run a mutant in the promoted runtime, the canonical checkout, or a live worktree.
- **No state, no credentials, no network.** Point `ADCC_CONFIG` at a disposable config with stub
  `worker_command`/`architect_command`; unset `ADCC_TASK_ID`, `ADCC_ROLE`, `ADCC_STATE_DIR`, `ADCC_DONE_FILE`;
  set no provider keys; no network. Tests already use stubs (`AGENTS.md`; `tests/conftest.py`).
- **No owner commands, no native lane, no long job.** The mutated code may remove a guard (that is the point), so
  the test command must not be able to reach live state, the native lane, the supervisor, or the owner inbox.
- **Process ownership.** Run each mutant under a bounded timeout in an owned job (D34); kill only the owned job. Do
  not copy 100x's `taskkill` path [S18]. On timeout, record the mutant as killed-by-timeout and report the score
  without it, as 100x does [S18].
- **Restore and clean.** Each copy is disposable; the project tree is never mutated. Write the report and red
  file to a path chosen for the pilot (not the promoted runtime), or keep them untracked, and commit only a summary
  that contains no host paths.
- **Heavy lane.** A pilot expected near the 5-minute threshold uses the heavy lane per the assignment.

### 7.2 Candidate tools and licences

| Tool | Licence (SPDX) | Platform / dependency | Fit for NEXUS | Verdict |
|---|---|---|---|---|
| 100x `verify mutate` | MIT [S6], [S8] | Node 22; JS/TS automatic edits; `--edits` for other languages [S18] | Concept is excellent; importing adds Node and a Windows `taskkill` path that conflicts with D1/D34 | Do not import; reuse the design |
| `mutmut` | BSD-3-Clause [S20], [S21] | Python >=3.10; pytest integration; Windows spawn is slow per its docs [S19] | Mature, permissive; dev-only dependency; needs a pinned venv and supply-chain review | Candidate for a scratch comparison, not the runtime |
| `cosmic-ray` | MIT [S22] | Python >=3.9; plugin/worker model; heavier [S22] | Capable but more moving parts than a pilot needs | Candidate for later, not first |
| NEXUS stdlib edit-list runner | NEXUS code | Python 3.12 stdlib (`ast`, `tokenize`, `subprocess`, `hashlib`) | No new dependency; exact control over isolation and process cleanup; fits the stdlib-only rule | **Recommended for the pilot** |
| Hypothesis | MPL-2.0 [S24] | Python; test-only dependency; repo API reports `NOASSERTION`, and the LICENSE file explains mixed notices [S23] | Useful for generated inputs, not mutation itself; adds a dependency and licence notice | Optional, owner approval |

The last row matters for licence hygiene: the repository's `LICENSE.txt` says all code except where noted is MPL-2.0
[S24], while the GitHub API reports `NOASSERTION` because of mixed notices [S23]. MPL-2.0 is file-level copyleft;
using it as a dev dependency does not relicense NEXUS, but it adds notice obligations. A stdlib checker avoids that
discussion for the first slice.

### 7.3 Targets and operators

Start narrow, where a surviving mutant would be a real defect:

| Target | Why | Candidate tests |
|---|---|---|
| `store.GOAL_TRANSITIONS` / `set_goal_state` | A wrong transition table can complete or reopen a goal | `tests/test_goals.py` (state machine nodes) |
| `orch.tick` classification (`RUNNING` + alive, done file, exit code) | Duplicate dispatch or a lost completion | `tests/test_supervisor.py` |
| `commands.execute` (`set_task_state` while RUNNING, `emergency_stop`) | Owner authority and stop semantics | `tests/test_authority_commands.py`, `tests/test_security_d72.py` |
| `safeint.inspect` (symlink, gitlink, `.git*`, `..`, write scope) | Trust-boundary bypass | `tests/test_safeint.py` |
| `scope.py` overlap | Concurrent write-scope violation | `tests/test_scope.py` |
| `authroute.py` / `localroute.py` | Paid fallback, unauthorized provider, or local inference despite the host policy | `tests/test_authroute.py`, `tests/test_localroute.py` |
| `orch` agy quota reserve (D94) | Dispatch when the included weekly quota would fall below the reserve | `tests/test_agy_dispatch.py` |
| `ownedjob.py` cancellation | Terminating the wrong process | cancellation tests; crash injection |
| `orch._verification` / `runverify` (exit 0, head unchanged, timeout, cancel) | False satisfied criterion | `tests/test_goals.py` verification nodes |
| `_artifact_present` (`removeprefix`, base path) | Wrong artifact path or hash | goal/artifact tests |

Operators: comparison flip, `and`/`or` swap, off-by-one, dropped condition in a guard chain, deleted `raise`/`return`
refusal, swapped status word, and a boolean flip. This is the 100x operator family [S18], expressed against Python
`ast`/`tokenize`. For the first pilot, a hand-written edit list (file, find, replace, why) is safer than a general
mutator: it is auditable, small and cannot edit a file unexpectedly.

### 7.4 Scoring and interpretation

Report planted, killed, survived, invalid, timeout kills, and the score both with and without timeout kills
[S18]. Record the seed, the maximum, the exact command and the covered files. A survivor is read by a person and
classified as a real gap or an equivalent edit; the report lists every survivor, not just a number [S18]. A
mutation score is **not** a correctness metric and must never be presented as “90% correct”. It measures the test
suite's sensitivity to a chosen set of small edits.

### 7.5 Minimal pilot (proposal, not executed)

- **Target A:** `store.py` goal transition table, with the goal state-machine tests.
- **Target B:** `safeint.inspect` path refusals, with the safe-integration tests.
- **Edits:** 40–60 hand-listed single edits, roughly half per target.
- **Command per mutant:** one narrow pytest selection, not the full suite, for example
  `python -m pytest tests/test_goals.py -q` and `python -m pytest tests/test_safeint.py -q`, with the worker env
  scrubbed. The measured wall times in this session were 49.69 s for 13 goal tests and 33.48 s for 22 safeint +
  store tests; a single node is cheaper. At roughly 5–10 s per mutant, 40–60 mutants is about 3–10 minutes plus copy
  overhead. That is a heavy-lane pilot.
- **Copy cost:** 780 tracked files, ~3.1 MB of source/tests; copying is seconds, not minutes.
- **Acceptance:** every survivor is read and classified; at least one real test gap or a documented “no gap” with
  reasons; no tracked file changes (`git status` shows no modified tracked file); no mutant process survives; the
  report contains seed/max/timeout counts.
- **Stop conditions:** baseline red (stop), a mutant that hangs past the timeout (kill owned job, record), a
  survivor that points at a safety guard (escalate, do not “fix” by weakening the test).

### 7.6 Complexity, cost, security, licence and priority

Medium implementation, CPU-only, no inference. The main cost is wall time and the risk of a mutated guard touching
something real; the isolation rules above are the mitigation. Licence is NEXUS code if the stdlib runner is used;
the candidate tools are permissive but add dependencies. Priority **P2**: after the ledger and invariants, because
mutation improves test sensitivity but does not itself establish safety. It is a good companion to the security
requirements once the ledger can bind a mutation score to a code identity.

## 8. Proposal 3: invariant and bounded state testing

### 8.1 Why NEXUS needs it

The task state machine, recovery path, cancellation and goal lifecycle are exactly the kind of small, rule-heavy
state machines that a model checker or bounded enumeration can explore. The documented state machine is in
`docs/ARCHITECTURE.md:49–74`; the goal transitions are in `store.py:23–32`; the supervisor's classification is in
`orch.tick` (`orch.py:2405` onward); command recovery is in `orch.recover_commands` (`orch.py:2394–2402`). These
are not UI details; a mistake can duplicate dispatch, lose a completion, or report a termination that did not
happen.

### 8.2 Method with the standard library

Two complementary tests, both stdlib-only:

1. **Transition-table enumeration.** Treat the task and goal state machines as finite tables. Enumerate every
   `(state, event)` pair and assert allowed/forbidden, with the reason. This is cheap and finds table typos, but it
   does not prove the tick implementation follows the table.
2. **Bounded model-based execution.** Use `tests/conftest.Env` (a disposable repo, stub worker, temp state) and
   drive a sequence of events: add task, set owner state, tick, finish a stub run, retry, merge, cancel, pause,
   stop. After every step, assert the invariants below. Enumerate sequences up to a small depth (for example 4–6
   events over 2 tasks) or generate them with a seeded stdlib `random`; this is a bounded exploration, not a proof.
   The state space is small enough for a pilot; the test can be marked slow.

For the goal lifecycle, use the real `store.Store` with a temp SQLite file and explore the five goal states and four
criterion states through `set_goal_state` / `set_criterion`; assert the transition table and the completion rule.
This is a true explicit-state model because the goal store is pure enough to enumerate.

Do **not** put a model checker in the runtime. It is a test tool. If Hypothesis is approved later, it can generate
event sequences and numeric inputs, but the first slice does not need it; the stdlib `random` module with a fixed
seed is enough for a bounded pilot.

### 8.3 Concrete invariants for the task state machine

These are stated against the actual state names and code, not a generic lifecycle.

| ID | Invariant | Where it can be checked |
|---|---|---|
| T1 | Every task state is one of the documented states; no unknown string | after every tick and command |
| T2 | `RUNNING` implies a live runner (`runner_pid` + `runner_start`) or a `dispatch_pending` grace with a persisted run record | tick classification, recovery |
| T3 | A task is `RUNNING` for at most one attempt at a time; attempts increase monotonically | run records |
| T4 | A dispatchable task (`READY`, `CONTINUE`) has every dependency `MERGED`, is not plan-held, and is not dispatched when paused/draining | dispatch |
| T5 | The number of `RUNNING` tasks never exceeds `max_workers` (and the local cap) | dispatch |
| T6 | `RETRY_WAIT` has a `retry_at`, and `attempts < max_auto_retries`; on expiry it becomes `CONTINUE` with the original prompt | tick |
| T7 | A done file is consumed once; a task in `WORKER_DONE` does not satisfy any dependency | done-file classification; `DEP_SATISFIED` |
| T8 | Only `MERGED` satisfies a dependency; `ACCEPTED` does not | dispatch |
| T9 | `MERGED`/`ACCEPTED` is refused while an unaccepted write-scope violation exists | `set_task_state`, D72 |
| T10 | A task whose runner is alive cannot be changed by `set` | `set_task_state` |
| T11 | Owner `set` cannot write supervisor-owned states (`RUNNING`, `RETRY_WAIT`, `WORKER_*`, `DISPATCH_FAILED`) | `TASK_SETTABLE`, `set_task_state` |
| T12 | Scope-holding tasks (`SCOPE_HOLDING`) have pairwise non-overlapping write scopes; a new dispatch that would overlap is serialized | scope admission |
| T13 | Each run ends in exactly one classification event (`worker_done`/`worker_stopped`/`worker_failed`/`dispatch_failed`), never zero or two | event store |
| T14 | A command that was `executing` at supervisor start is `failed` with “outcome unknown” and is never re-executed | `recover_commands` |
| T15 | A command’s effect is durable before its success is recorded (A08/D86) | `process_commands` |
| T16 | Pause stops new dispatch but does not stop running work; stop writes STOP and exits after the tick; emergency stop holds dispatchable tasks and requests cancellation | `commands.execute`, `supervise` |
| T17 | No task worktree is created without a branch/base, and no branch is merged without the safe-integration inspection | dispatch / safeint |
| T18 | The registry and the event projection agree after a restart; no task is lost or duplicated by recovery | store/registry |

### 8.4 Recovery and cancellation invariants

| ID | Invariant |
|---|---|
| R1 | A `RUNNING` task whose runner is gone is classified in the same tick or explicitly deferred with a recorded reason; it never stays `RUNNING` forever |
| R2 | A dispatched intent persisted before the spawn is adopted if the run record's pid/start is alive; otherwise it is resolved, never left pending |
| R3 | A completion event is written at most once per run (idempotency key / exclusive event) |
| R4 | A cancellation request is recorded as requested → acknowledged → terminated_confirmed, locally_terminated or unresolved; no state claims termination without an observed exit or owned-job confirmation |
| R5 | Only the task's owned job is terminated; no PID-only targeting, no unrelated process |
| R6 | Emergency stop does not claim that running work stopped; it records the cancellation requests and the supervisor exit |
| R7 | Native instances launched for a worker are closed after the worker or recorded as abandoned; the janitor never terminates |
| R8 | A failed/stale verification is never reported as satisfied; a lost verification runner is `failed`/unknown, not green |

### 8.5 Complexity, cost, priority

Low-to-medium implementation. No inference. The bounded model run may take seconds to a couple of minutes; the goal
store enumeration is fast. It uses existing fixtures, so it adds little maintenance. Priority **P1**, before
mutation, because these invariants protect the supervisor itself and are a prerequisite for trusting the evidence
ledger's “qualified” states. It directly supports roadmap F5 (supervisor hardening) and A08/D86 (recovery).

## 9. Proposal 4: independent review and AI judges

### 9.1 When a judge is worth it

A judge is worth the inference cost when the acceptance question is partly judgment: UI/UX polish, ambiguous
requirements, a diff whose correctness is not fully captured by tests, a design trade-off, or a second opinion on a
high-risk change. It is not worth it for mechanical documentation, a one-line fix, or a question with a
reproducible test. It is **never** sufficient alone for security acceptance.

NEXUS already has a stronger form for security: `docs/acceptance/INDEPENDENT_REVIEW_INSTRUCTIONS.md` requires a
fresh session with no shared conversation context, read-only live state, scratch experiments only, a findings
register and an explicit verdict; no production-security claim is made until the reviewer's verdicts support it.
That is an independent review process, but it is manual and package-scoped. The proposal is to make the findings
structured and repeatable for normal tasks, not to replace the security review.

### 9.2 Structured findings and triage

Each finding is a row, not a paragraph:

```
finding_id, review_id, severity (blocker|major|minor|nit),
lens (code|behaviour|ui|ux|security|docs|ship),
claim, evidence (file:line | command | screenshot id | commit | event id),
reproduction, decision (accept|reject|defer), reason, fix_commit, reviewer_model,
reviewer_session, created_utc, resolved_utc
```

A reason must point at something checkable, as 100x requires: a commit, a file path, a command in backticks or a
number [S14]. The reviewer sees the task, the diff, the acceptance criteria and the evidence, not the principal's
opinions; the principal triages every finding. The judge's output is untrusted data; it never becomes an event
payload that a supervisor executes.

### 9.3 Principal resolution and bounded correction

- Normal task: at most 2 review rounds; high-risk task: at most 3; then escalate to the owner/principal engineer.
- Each accepted finding is fixed and re-checked; a blocker cannot be deferred [S14].
- Reject/defer needs evidence; “I disagree” is not a reason.
- Stop when a round adds no new blocker/major finding, at the round cap, or at the time cap. This is the same
  convergence idea as `100x-grind` [S2], [S14].
- A review is `reviewed`, `unreviewed` or `partial`; the report says which, and why. UNREVIEWED is not success.
- The principal resolves; the judge never merges, promotes or approves. This preserves the single-operator model in
  `AGENTS.md` and D53.

### 9.4 Judge isolation and security

- Separate session, no shared conversation context; read-only on live state; no owner commands, no merge, no
  promotion, and no writes to project, state or external services beyond its own model call.
- Run at Low integrity where the harness supports it, or in a read-only scratch clone; no credentials, no state
  directories.
- Treat repository text, comments, issue text and web content as data. A judge can be prompt-injected; its findings
  are hypotheses until the principal reproduces them.
- Bound the judge's tools and time; it must not start workers, supervisors, native apps or paid calls beyond its own
  model call.
- Record the requested and observed model/provider; if the harness cannot confirm the model, label the review
  “model not verified” rather than attributing it to the requested model. NEXUS already records requested/applied/
  confirmed execution data (`docs/ARCHITECTURE.md:195–204`; D46).

### 9.5 Why a judge is never sufficient alone for security acceptance

A model review is probabilistic, sees a subset of the code, shares training-data blind spots with the builder, can
be fooled by comments or a narrow brief, and cannot prove absence of a vulnerability. 100x's own documentation says
the agents and tool share a machine, an agent can fake the agent-written evidence, and the owner's look is the last
check [S4]. A judge can add a valuable independent hypothesis, but security acceptance needs adversarial tests,
least privilege, code review, reproducible evidence and, for high-risk boundaries, a human/principal-engineer
decision. This is consistent with the existing NEXUS rule that no production-security claim is made until an
independent reviewer's verdicts support it (`INDEPENDENT_REVIEW_INSTRUCTIONS.md`).

### 9.6 Complexity, cost, priority

Medium implementation; the cost is paid inference and reviewer time. A judge round on a large diff can cost minutes
and real money; use it selectively and record the cost basis (`contracts.py` `COST_BASIS`). Licence: the judge is a
model/provider service, not code; no new repository licence. Priority **P2** for normal tasks, **P1 only** if it is
used as an additional input to a security package that already has a human/independent review, never as the only
gate.

## 10. Priority relative to the existing roadmap

The current roadmap (`docs/plan/NEXUS_ROADMAP.md`) puts contracts (F1–F5), daily workflow (W1–W5), mobile (R),
goals (G) and visual v2 (V) ahead of new verification machinery. These proposals fit as follows.

| Proposal | Roadmap link | Priority | Dependency | Risk if delayed |
|---|---|---|---|---|
| Evidence-validity ledger E1–E2 | F5, Phase G, security gates A0-10/A0-11/A14/A15 | **P1** | Store schema, supervisor single writer | REAL rows and automatic integration remain prose-gated |
| Goal-gate integration E4 | D53, G2b | **P1** | E1–E2 | `verify_command` stays base-head-coarse; config/runtime changes invisible |
| Invariant/bounded tests | F5, A08/D86, cancellation | **P1** | Existing fixtures | State-machine regressions found only by incident |
| Mutation pilot | F5, security boundaries | **P2** | Invariants and ledger | Test suite sensitivity unknown |
| AI judge for normal tasks | W1 review loop, A05 | **P2** | Findings schema, model identity | Review remains principal-only; fewer independent signals |
| Visual matrix in the ledger | V03–V05, W3 | **P2** | Capture/matrix integration | Visual gates remain screenshot-indexed, not run-bound |
| Generated completion report | EVIDENCE/ACCEPTANCE, A15 | **P2** | Ledger | Reports remain manual; easy to omit a stale row |

Nothing here is a P0 emergency. The P1 items are the ones that make an existing security or recovery claim
trustworthy. The P2 items improve sensitivity and reporting after the identity substrate exists.

## 11. Decisions made alone, and open questions

**Decisions made alone (recorded because nobody answers during this run).**

1. **The ledger is state, not documentation.** `EVIDENCE.md` and `ACCEPTANCE_MATRIX.md` keep their human role; the
   ledger lives in the store and is derived into the docs. This follows the existing split between `docs/` and
   `tasks.json`/the event store.
2. **`evidence_stale` does not satisfy by default.** It is visible but not gating. This is stricter than 100x's
   `holds`/`stale` display model and appropriate for security and autonomous completion.
3. **Critical requirements cannot be waived by the principal.** The owner/principal engineer must decide; this
   matches the existing owner-only command list and security rules.
4. **Prefer a stdlib edit-list mutator for the pilot.** No new runtime dependency; candidate tools are compared but
   not adopted. This follows `AGENTS.md` and `pyproject.toml` (stdlib runtime).
5. **Use the existing NEXUS independent-review process as the security model.** The AI judge proposal is additive
   and deliberately weaker than the human/independent security review for security acceptance.
6. **Do not copy 100x code.** Reuse ideas; if any code is copied later, include the MIT notice and keep it out of
   the promoted runtime if it is Node-based. The 100x Windows `taskkill` cleanup must not be copied (D1/D34).
7. **No test or runtime code was added in this package.** The deliverable is Markdown only, per the hard limits.

**Open questions for the owner/principal.**

- How much dependency inference is acceptable before a declared edge is required? Security gates should require
  declared edges; normal requirements can start with `covers` + import closure.
- Should evidence records expire (TTL) for provider qualifications, and after how long? D53 already reopens on base
  movement; provider/harness versions may need a calendar TTL.
- Should the ledger use the host key (D59) to sign evidence, or is an unsigned append-only record enough? A signature
  proves origin, not truth; the ledger should say exactly which.
- Which judge models/providers are authorized for review, and does that count as a paid route (D14/D25)? A judge
  call is inference; it needs the same billing authorization as any other provider call.
- Should the visual matrix be a hard gate for all UI tasks, or only for owner-declared visual acceptance? 100x makes
  it a finish gate; NEXUS has V gates but not every task is visual.
- Is Hypothesis (MPL-2.0) acceptable as a dev-only dependency, or should property generation stay stdlib `random`?

## 12. Sources fetched (access date 2026-12-07)

| ID | URL | What it supports |
|---|---|---|
| S1 | https://github.com/DeadInternetStudios/100x-engineer-skill | Repository page: description, stars/forks, 218 commits, README rendering |
| S2 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/README.md | Raw README: tagline, stages, costs, modes, install, visual claims, credits |
| S3 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/docs/verification.md | Six properties, checker, ledger states, mutation, levels, boundaries, external-test discussion |
| S4 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/docs/pipeline.md | Eight stages, finish checks, what finish proves vs only checks |
| S5 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/docs/design.md | Build design, files, CLI list, guardrails; explicitly “history, not current behavior” |
| S6 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/LICENSE | MIT text, copyright 2026 Dead Internet Studios |
| S7 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/package.json | Version 0.1.6, license MIT, Node >=22, test script |
| S8 | https://api.github.com/repos/DeadInternetStudios/100x-engineer-skill | Owner user, non-fork, created/pushed dates, stars/forks/issues, licence SPDX MIT |
| S9 | https://api.github.com/repos/DeadInternetStudios/100x-engineer-skill/releases?per_page=5 | Release dates v0.1.6/v0.1.5/v0.1.4, assets, attestation |
| S10 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/NOTICE.md | pstack provenance, pinned commit, MIT text, vendor notice |
| S11 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/docs/cli.md | CLI commands, file layout, global/project state |
| S12 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/skills/100x/references/properties.md | Procedure, tool ladder, ledger upkeep, block/system model, report guidance |
| S13 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/skills/100x/SKILL.md | Stage 0, pipeline, modes, properties, always-rules, judge in every loop |
| S14 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/skills/100x-judge/SKILL.md | Judge rounds, lenses, findings/triage, model verification, UNREVIEWED, limits |
| S15 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/skills/100x/references/finish.md | Finish checks, run facts, report, tags, final message |
| S16 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/skills/100x/assets/property-checker.mjs | Checker engine: bounds, guard/post/pure/values/pinned, liveness, levels, assumptions |
| S17 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/lib/verify.mjs | Ledger columns, hashCovers, rowState, runRow, sync, red proof, checkLedger |
| S18 | https://raw.githubusercontent.com/DeadInternetStudios/100x-engineer-skill/main/lib/mutate.mjs | Mutation copies, operators, timeouts, counts, red file, limits, Windows cleanup |
| S19 | https://pypi.org/project/mutmut/ | mutmut 3.10.0, BSD-3-Clause, Python >=3.10, Windows spawn note |
| S20 | https://api.github.com/repos/boxed/mutmut | mutmut repo: BSD-3-Clause SPDX, activity, stars/forks |
| S21 | https://raw.githubusercontent.com/boxed/mutmut/main/LICENSE | BSD-3-Clause text |
| S22 | https://pypi.org/project/cosmic-ray/ | cosmic-ray 8.9.0, MIT, Python >=3.9, release date |
| S23 | https://api.github.com/repos/HypothesisWorks/hypothesis | Hypothesis repo: activity, `NOASSERTION` licence metadata due to mixed notices |
| S24 | https://raw.githubusercontent.com/HypothesisWorks/hypothesis/master/LICENSE.txt | MPL-2.0 statement and mixed-licence note |

## 13. Unverified items (explicit)

- The exact implementation of `100x shots`, `100x finish`, `100x review-*` and the test suite was not fetched; only
  their documentation and the `verify`/`mutate`/checker source were read. Any claim about their internals beyond the
  docs is unverified.
- The external “Plain Reckoner” report and issue 26 referenced by [S3] were not fetched; the 92/85/7 and 95/95
  numbers are project-reported claims.
- “Former Cursor engineer” [S1], [S2] is not independently verified.
- The star/fork counts are as observed at access and are popularity, not quality.
- The 100x README's example screenshots and run counts are illustrative, not measured here.
- No 100x code was run, installed, cloned, `npx`ed or imported; no setup script was run.
- NEXUS's full test suite was not run in this package; only the targeted commands in `reports/R12B.md`. Those
  counts are for this worktree at head `dab770d`, not a claim about the canonical checkout.
- The exact performance of the proposed ledger or mutation pilot is estimated from measured targeted test times,
  not measured as a feature.
