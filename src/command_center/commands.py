"""Owner command contract v1 and the supervisor's executor (DCC-07; DECISIONS D35).

Commands arrive in the project database's `commands` inbox (from the local API or `orch command`), identified by a
client-chosen `command_id` (idempotency). Only the supervisor executes them, inside its tick under `state.lock`:
`accepted → executing → succeeded | failed | rejected`, each step recorded with a `command.state` event. A command
found `executing` at supervisor start was interrupted with an unknown outcome: it is marked `failed` and never
re-executed silently. Accepted is not executed: clients must show the difference.
"""
from __future__ import annotations

import json
import re

TASK_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
OWNER_STATES = {"HOLD", "READY", "PARKED", "CANCELLED"}
MAX_TEXT = 20000

#: kind -> {arg: (type, required)}
KINDS: dict[str, dict[str, tuple[type, bool]]] = {
    "pause": {}, "resume": {}, "drain": {}, "stop": {}, "emergency_stop": {"reason": (str, False)},
    "set_priority": {"task": (str, True), "priority": (int, True)},
    "set_task_state": {"task": (str, True), "state": (str, True), "note": (str, False)},
    "cancel_task": {"task": (str, True), "reason": (str, False)},
    "cancel_principal": {"reason": (str, False)},
    "owner_message": {"text": (str, True), "mode": (str, False), "attachments": (list, False)},
    "approve": {"scope": (str, True), "detail": (str, False), "files": (list, False), "record": (str, False)},
    # D129 (DECIDE8 §5): the PRINCIPAL's own acceptance of a write-scope violation, recorded as such (never the owner
    # channel under general permission). Needs the exact files and a numbered DECISIONS record.
    "accept_scope_principal": {"task": (str, True), "files": (list, True), "record": (str, True),
                               "detail": (str, True)},
    "new_principal_session": {"reason": (str, False)},
    # D50: project-level execution override per role; no "value" = Model default (the harness's own default)
    "set_execution": {"role": (str, True), "control": (str, True), "value": (str, False)},
    # D62 Team Builder: a role's model (authorized routes only) and the team's capacity
    "set_model": {"role": (str, True), "model": (str, True)},
    "set_capacity": {"max_workers": (int, False), "local_max_workers": (int, False)},
    # D106 (ACT100/SETUI): the principal's daily activation allowance. `daily` = the project's permanent default;
    # `today` = a temporary limit for the current local date only (it expires by itself); `paused` stops autonomous
    # principal activations until resumed (owner messages still reach the principal through the inbox).
    # D107: an anchor checkpoint of a task's conversation and worktree (metadata only; restore/fork not yet offered)
    "checkpoint_create": {"task": (str, True), "label": (str, False)},
    # D121 (R19A wired): continue the recorded session as a new attempt with the owner's instruction (non-destructive),
    # and reset a worktree to a checkpoint (destructive: confirm + discard acknowledgement; a rescue ref first)
    "checkpoint_resume": {"checkpoint": (str, True), "prompt": (str, True)},
    "checkpoint_worktree_restore": {"checkpoint": (str, True), "confirm": (bool, True),
                                    "discard_worktree_changes": (bool, True), "reason": (str, False)},
    "set_activation_allowance": {"daily": (int, False), "today": (int, False), "paused": (bool, False),
                                 "reason": (str, False)},
    # D117 (SETUI): owner-adjustable runtime settings from runtime_settings.REGISTRY; applied on the next tick
    "set_runtime_settings": {"settings": (dict, True), "reason": (str, False)},
    "resume_principal": {"reason": (str, False)},
    # D184: the owner dismisses an info alert (alerts.dismiss refuses warning/action/stopped: they clear with their cause)
    "dismiss_alert": {"id": (str, True)},
    # D188: an Autopilot run (one mission + a run limit the supervisor enforces for "hours"); "I'm back" ends it
    "autopilot_start": {"mission": (str, True), "run_until": (str, True), "hours": (int, False),
                        "budget_cents": (int, False), "max_activations": (int, False)},
    "autopilot_end": {"reason": (str, False)},
    # D190: the "While I'm working" profile for N hours ("away" restores now); the owner's problem report (CP9)
    "set_work_profile": {"profile": (str, True), "hours": (int, False)},
    "report_problem": {"text": (str, True)},
    # D192 (CP13): NEXUS's trusted code signs a built APK with the owner's debug key; owner or principal, never a worker
    "android_sign": {"apk": (str, True), "label": (str, True)},
    # D113 (BILLMODES): a provider's usage policy (mode, billing mechanism, models, limits, pricing, budgets) in
    # <data root>/providers.json. Owner-only and desktop-only (not in any gateway tier): enabling paid inference is the
    # owner's financial decision (D14); principals and workers are refused.
    "set_provider_policy": {"provider": (str, True), "entry": (dict, True), "reason": (str, False)},
    # D53 goals (G1). Completion is never a command: the supervisor's evidence gate decides it.
    "goal_create": {"goal_id": (str, True), "title": (str, True), "outcome": (str, True), "level": (str, True),
                    "parent": (str, False), "priority": (int, False), "criteria": (list, True),
                    "depends_on": (list, False), "limits": (dict, False), "responsible": (str, False),
                    "mandate": (str, False)},
    "goal_pause": {"goal": (str, True), "reason": (str, False)},
    "goal_resume": {"goal": (str, True)},
    "goal_cancel": {"goal": (str, True), "reason": (str, False)},
    "goal_edit": {"goal": (str, True), "version": (int, True), "title": (str, False), "outcome": (str, False),
                  "priority": (int, False), "limits": (dict, False)},
    "goal_review": {"goal": (str, True), "criterion": (str, True), "decision": (str, True), "note": (str, False)},
    # D58 visual feedback (W3): capture only windows of instances this project's native lane launched
    "visual_capture": {"instance": (str, False), "task": (str, False), "label": (str, False)},
    "visual_feedback": {"capture": (str, True), "annotations": (list, True), "note": (str, False),
                        "task": (str, False), "compare_to": (str, False)},
    "visual_review": {"capture": (str, True), "decision": (str, True), "note": (str, False)},
}
CAPTURE_RE = re.compile(r"^V-\d{8}T\d{6}-[0-9a-f]{4}$")
MAX_ANNOTATIONS = 30


def _validate_annotations(anns) -> list[str]:
    if not 1 <= len(anns) <= MAX_ANNOTATIONS:
        return [f"1..{MAX_ANNOTATIONS} annotations"]
    errs = []
    need = {"box": ("x", "y", "w", "h"), "arrow": ("x", "y", "x2", "y2"), "note": ("x", "y")}
    for i, a in enumerate(anns, 1):
        if not isinstance(a, dict) or a.get("kind") not in need:
            errs.append(f"annotation {i}: kind must be box, arrow or note")
            continue
        extra = set(a) - set(need[a["kind"]]) - {"kind", "text"}
        if extra:
            errs.append(f"annotation {i}: unexpected {sorted(extra)}")
        for k in need[a["kind"]]:
            v = a.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
                errs.append(f"annotation {i}: {k} must be a number 0..1 (fraction of the image)")
        if a["kind"] == "box" and not errs and (a["x"] + a["w"] > 1.0001 or a["y"] + a["h"] > 1.0001):
            errs.append(f"annotation {i}: box extends outside the image")
        if not isinstance(a.get("text", ""), str) or len(a.get("text", "")) > 1000:
            errs.append(f"annotation {i}: text must be a string of at most 1000 characters")
    return errs

#: D192: commands a managed worker may never submit (the keystore and signing stay with NEXUS's trusted code).
WORKER_REFUSED = frozenset({"android_sign"})
GOAL_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{2,64}$")
#: D72: decisions only the owner makes (desktop, the owner's own CLI, or a paired device within its tier).
OWNER_ONLY = frozenset({"resume_principal", "dismiss_alert", "autopilot_start", "autopilot_end", "set_work_profile", "report_problem", "approve", "set_model", "set_capacity", "set_activation_allowance", "checkpoint_create",
                        "set_runtime_settings", "set_provider_policy", "checkpoint_resume",
                        "checkpoint_worktree_restore",
                        "set_execution",
                        "goal_review", "goal_edit",
                        "goal_cancel", "new_principal_session"})
LIMIT_KEYS = {"max_continuations", "max_activations", "max_worker_runs", "max_tokens", "max_wall_hours", "deadline_utc",
              "max_correction_cycles"}


def _validate_criteria(criteria) -> list[str]:
    errs = []
    if not criteria:
        return ["a goal needs at least one criterion (completion is evidence-gated, D53)"]
    if len(criteria) > 50:
        return ["at most 50 criteria"]
    for i, c in enumerate(criteria):
        if not isinstance(c, dict) or not isinstance(c.get("spec", {}), dict):
            errs.append(f"criterion {i + 1}: must be an object with kind and spec")
            continue
        kind, spec = c.get("kind"), c.get("spec") or {}
        if kind == "task_merged":
            if not isinstance(spec.get("task"), str) or not TASK_RE.match(spec["task"]):
                errs.append(f"criterion {i + 1}: task_merged needs spec.task")
        elif kind == "owner_review":
            if not isinstance(spec.get("question"), str) or not spec["question"].strip():
                errs.append(f"criterion {i + 1}: owner_review needs spec.question")
        elif kind == "verify_command":
            if not isinstance(spec.get("name"), str):
                errs.append(f"criterion {i + 1}: verify_command needs spec.name (an allow-listed verification)")
        elif kind == "artifact":
            if not isinstance(spec.get("path"), str) or ".." in spec["path"] or spec["path"].startswith(("/", "\\")):
                errs.append(f"criterion {i + 1}: artifact needs a relative spec.path inside the repository")
        else:
            errs.append(f"criterion {i + 1}: unknown kind {kind!r}")
    return errs


def validate(kind: str, args: dict) -> list[str]:
    """Contract check of a command before it is accepted into the inbox."""
    if kind not in KINDS:
        return [f"unknown command kind {kind!r}"]
    if not isinstance(args, dict):
        return ["args must be an object"]
    spec, errs = KINDS[kind], []
    for name in args:
        if name not in spec:
            errs.append(f"unexpected argument {name!r}")
    for name, (typ, required) in spec.items():
        if name not in args:
            if required:
                errs.append(f"missing argument {name!r}")
            continue
        v = args[name]
        if typ is int and (isinstance(v, bool) or not isinstance(v, int)):
            errs.append(f"{name} must be an integer")
        elif typ in (list, dict) and not isinstance(v, typ):
            errs.append(f"{name} must be a {typ.__name__}")
        elif typ is str and not isinstance(v, str):
            errs.append(f"{name} must be a string")
    if errs:
        return errs
    if "task" in args and not TASK_RE.match(args["task"]):
        errs.append("invalid task id")
    if kind == "set_priority" and not 0 <= args["priority"] <= 1000:
        errs.append("priority must be 0..1000")
    if kind == "set_task_state" and args["state"] not in OWNER_STATES:
        errs.append(f"state must be one of {sorted(OWNER_STATES)}")
    if kind == "owner_message":
        if not args["text"].strip() or len(args["text"]) > MAX_TEXT:
            errs.append(f"text must be 1..{MAX_TEXT} characters")
        if args.get("mode", "message") not in ("message", "mission", "plan"):
            errs.append("mode must be 'message', 'mission' or 'plan'")
        att = args.get("attachments") or []
        if len(att) > 4 or not all(isinstance(a, str) and re.fullmatch(r"[0-9a-f]{32}\.(png|jpg)", a) for a in att):
            errs.append("attachments: at most 4 ids from the attachment upload")
    if kind == "set_work_profile":
        if args["profile"] not in ("working", "away"):
            errs.append("profile must be 'working' or 'away'")
        if args["profile"] == "working" and not 1 <= args.get("hours", 8) <= 12:
            errs.append("hours must be 1..12")
    if kind == "report_problem" and not 1 <= len(args["text"].strip()) <= 4000:
        errs.append("text must be 1..4000 characters")
    if kind == "autopilot_start":
        if not args["mission"].strip() or len(args["mission"]) > MAX_TEXT:
            errs.append(f"mission must be 1..{MAX_TEXT} characters")
        if args["run_until"] not in ("back", "hours", "budget", "done"):  # orch.AUTOPILOT_KINDS
            errs.append("run_until must be 'back', 'hours', 'budget' or 'done'")
        if args["run_until"] == "hours" and not 1 <= args.get("hours", 0) <= 24:
            errs.append("hours must be 1..24 for a timed run")
        if args["run_until"] == "budget":  # D191: at least one limit, both bounded
            if "budget_cents" not in args and "max_activations" not in args:
                errs.append("a budget run needs budget_cents and/or max_activations")
            if "budget_cents" in args and not 50 <= args["budget_cents"] <= 1500:
                errs.append("budget_cents must be 50..1500 (USD 0.50..15.00)")
            if "max_activations" in args and not 1 <= args["max_activations"] <= 100:
                errs.append("max_activations must be 1..100")
    if kind == "set_execution":
        if args["role"] not in ("principal", "worker"):
            errs.append("role must be 'principal' or 'worker'")
        if args["control"] != "reasoning_effort":
            errs.append("control must be 'reasoning_effort'")
        if "value" in args and not re.fullmatch(r"[a-z0-9_-]{1,32}", args["value"]):
            errs.append("value must be a provider token")
    if kind == "set_model":
        if args["role"] not in ("principal", "worker"):
            errs.append("role must be 'principal' or 'worker'")
        if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,100}", args["model"]):
            errs.append("model must be a provider model id")
    if kind == "set_activation_allowance":
        if not {"daily", "today", "paused"} & set(args):
            errs.append("set daily, today and/or paused")
        for k in ("daily", "today"):
            if k in args and (isinstance(args[k], bool) or not 1 <= args[k] <= 500):
                errs.append(f"{k} must be 1..500 activations")
    if kind == "set_runtime_settings":
        import runtime_settings
        errs.extend(runtime_settings.validate(args["settings"], allow_expiring=True))  # D186: temporary settings
    if kind == "set_provider_policy":
        import provider_policy
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", args["provider"]):
            errs.append("provider must be a provider id")
        entry = args["entry"]
        errs.extend(provider_policy.validate(entry))
        flat = json.dumps(entry).lower()
        if re.search(r'"(api_?key|key|token|secret|password|authorization)"\s*:', flat):
            errs.append("a provider policy never carries credentials (store keys with `dcc credentials set`)")
    if kind == "set_capacity":
        if not args:
            errs.append("set max_workers and/or local_max_workers")
        if "max_workers" in args and not 1 <= args["max_workers"] <= 16:
            errs.append("max_workers must be 1..16")
        if "local_max_workers" in args and not 0 <= args["local_max_workers"] <= 4:
            errs.append("local_max_workers must be 0..4")
    if kind.startswith("goal_"):
        gid = args.get("goal_id") or args.get("goal")
        if not isinstance(gid, str) or not GOAL_ID_RE.match(gid):
            errs.append("invalid goal id")
        if kind == "goal_create":
            if args["level"] not in ("project", "mission", "worker", "task"):
                errs.append("level must be project, mission, worker or task")
            errs += _validate_criteria(args["criteria"])
            if any(not isinstance(d, str) or not GOAL_ID_RE.match(d) for d in args.get("depends_on", [])):
                errs.append("depends_on must be goal ids")
            for k in ("title", "outcome"):
                if not args[k].strip() or len(args[k]) > 4000:
                    errs.append(f"{k} must be 1..4000 characters")
            if "mandate" in args and not re.fullmatch(r"[A-Z][A-Z0-9-]{0,31}", args["mandate"]):
                errs.append("mandate must be a mandate id from docs/product/MANDATES.md (e.g. PERSIST)")
        if "limits" in args:
            bad = set(args["limits"]) - LIMIT_KEYS
            if bad:
                errs.append(f"unknown limits {sorted(bad)}")
        if kind == "goal_review" and args["decision"] not in ("accept", "reject"):
            errs.append("decision must be accept or reject")
    if kind.startswith("visual_"):
        for k in ("capture", "compare_to"):
            if k in args and not CAPTURE_RE.match(args[k]):
                errs.append(f"invalid {k} id")
        if "instance" in args and not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", args["instance"]):
            errs.append("invalid instance")
        if len(args.get("label", "")) > 200:
            errs.append("label too long")
        if kind == "visual_feedback":
            errs += _validate_annotations(args["annotations"])
            if len(args.get("note", "")) > 4000:
                errs.append("note must be at most 4000 characters")
        if kind == "visual_review" and args["decision"] not in ("accept", "reject"):
            errs.append("decision must be accept or reject")
        return errs
    for name in ("reason", "note", "detail", "scope"):
        if isinstance(args.get(name), str) and len(args[name]) > 2000:
            errs.append(f"{name} too long")
    return errs


def execute(orch, cmd: dict, tasks: dict) -> tuple[str, dict]:
    """Execute one validated command against the in-memory registry (caller holds state.lock and saves).
    Returns (final_state, result)."""
    kind, a = cmd["kind"], cmd["args"]
    state_dir = orch.STATE
    if kind in ("pause", "drain"):
        (state_dir / "PAUSE").write_text(orch.now())
        running = sorted(t for t, r in tasks.items() if r.get("state") == "RUNNING")
        if kind == "drain":
            (state_dir / "DRAIN").write_text(orch.now())
        return "succeeded", {"dispatch": "paused", "still_running": running}
    if kind == "resume":  # R13C defect 1 (D103): the same effect as `orch resume`, which also clears STOP
        (state_dir / "PAUSE").unlink(missing_ok=True)
        (state_dir / "DRAIN").unlink(missing_ok=True)
        (state_dir / "STOP").unlink(missing_ok=True)
        return "succeeded", {"dispatch": "resumed"}
    if kind == "stop":
        (state_dir / "PAUSE").write_text(orch.now())
        (state_dir / "STOP").write_text(orch.now())
        return "succeeded", {"supervisor": "stopping after this tick; running workers continue"}
    if kind == "emergency_stop":
        (state_dir / "PAUSE").write_text(orch.now())
        cancelled = []
        for tid, t in tasks.items():
            if t.get("state") == "RUNNING":
                cancelled.append({"task": tid, "result": orch.request_task_cancel(tasks, tid, a.get("reason", "emergency stop"))})
            elif t.get("state") in orch.DISPATCHABLE or t.get("state") == "RETRY_WAIT":
                t["state"] = "HOLD"
                orch.history(t, "held by emergency stop")
        principal = orch.request_principal_cancel(a.get("reason", "emergency stop"))
        (state_dir / "STOP").write_text(orch.now())
        return "succeeded", {"dispatch": "paused", "running_cancel": cancelled, "principal": principal,
                             "supervisor": "stopping after this tick"}
    if kind in ("set_priority", "set_task_state", "cancel_task"):
        t = tasks.get(a["task"])
        if t is None:
            return "rejected", {"error": f"unknown task {a['task']}"}
        if kind == "set_priority":
            old = t.get("priority", 50)
            t["priority"] = a["priority"]
            orch.history(t, f"owner priority {old} -> {a['priority']}")
            return "succeeded", {"task": a["task"], "priority": a["priority"], "previous": old}
        if kind == "set_task_state":
            if t.get("state") == "RUNNING":
                return "rejected", {"error": "task is running; cancel it first"}
            old = t.get("state")
            t["state"] = a["state"]
            orch.history(t, f"owner -> {a['state']} {a.get('note', '')}".strip())
            return "succeeded", {"task": a["task"], "from": old, "to": a["state"]}
        res = orch.request_task_cancel(tasks, a["task"], a.get("reason", "owner request"))
        return ("succeeded" if res.get("accepted") else "rejected"), res
    if kind == "cancel_principal":
        res = orch.request_principal_cancel(a.get("reason", "owner request"))
        return ("succeeded" if res.get("accepted") else "rejected"), res
    if kind == "owner_message":
        mid = orch.deliver_owner_text(a["text"], a.get("mode", "message"), cmd["command_id"],
                                      attachments=a.get("attachments") or [])
        return "succeeded", {"message_id": mid, "delivery": "queued for the principal"}
    if kind == "autopilot_start":
        rec = orch.start_autopilot(a["mission"], a["run_until"], a.get("hours"), cmd["command_id"],
                                   cmd.get("issued_by") or "owner", a.get("budget_cents"), a.get("max_activations"))
        return "succeeded", {"message_id": rec["message_id"], "until_epoch": rec["until_epoch"]}
    if kind == "set_work_profile":
        try:
            rec = orch.apply_work_profile(a["profile"], a.get("hours"), cmd.get("issued_by") or "owner")
        except ValueError as exc:
            return "rejected", {"error": str(exc)}
        return "succeeded", rec
    if kind == "android_sign":
        if cmd.get("issued_by") == "worker":  # D192: defence in depth behind the submit-time refusal
            return "rejected", {"error": "a worker may not sign builds"}
        return orch.execute_android_sign(a["apk"], a["label"], cmd.get("issued_by") or "owner")
    if kind == "report_problem":
        return "succeeded", {"report_id": orch.record_problem(a["text"].strip(), cmd.get("issued_by") or "owner"),
                             "note": "kept for the principal and listed in the Handback report"}
    if kind == "autopilot_end":
        rec = orch.end_autopilot((a.get("reason") or "you are back")[:200], cmd.get("issued_by") or "owner")
        return "succeeded", {"ended": rec is not None}
    if kind == "new_principal_session":
        cfg_file = orch.CONFIG
        data = orch.json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.exists() else {}
        previous = data.pop("architect_session", None)
        cfg_file.write_text(orch.json.dumps(data, indent=2), encoding="utf-8")
        return "succeeded", {"previous_session": previous, "next": "the next activation starts a new principal session"}
    if kind == "set_execution":
        import profiles
        role, control, value = a["role"], a["control"], a.get("value")
        cfg = orch.config()
        command = orch.S.architect_command if role == "principal" else orch.S.worker_command
        model = cfg.get("architect_model") if role == "principal" else cfg.get("model")
        if value is not None:  # validated against the manifest before anything is stored; never translated
            try:
                profiles.apply(profiles.harness_id(command), model, {control: {"value": value, "level": "project",
                                                                               "origin": "owner"}})
            except profiles.Unsupported as exc:
                return "rejected", {"error": str(exc)}
        cfg_file = orch.CONFIG
        data = orch.json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.exists() else {}
        ex = data.get("execution") or {}
        role_cfg = dict(ex.get(role) or {})
        previous = role_cfg.get(control)
        if value is None:
            role_cfg.pop(control, None)
        else:
            role_cfg[control] = value
        ex[role] = role_cfg
        data["execution"] = ex
        orch.write_json_atomic(cfg_file, data)
        applies = "from the next principal activation (the session is preserved)" if role == "principal"             else "to tasks dispatched from now on (running work keeps its frozen configuration)"
        return "succeeded", {"role": role, "control": control, "value": value or "model default",
                             "previous": previous or "model default", "applies": applies}
    if kind in ("set_model", "set_capacity"):
        return orch.execute_team_command(cmd)
    if kind == "set_activation_allowance":
        return orch.execute_allowance_command(cmd)
    if kind == "set_provider_policy":  # D113: global <data root>/providers.json, audited per project command
        import provider_policy
        root = orch._data_root()
        if root is None:
            return "rejected", {"error": "no NEXUS data root in this supervisor's environment"}
        data = provider_policy.load(root)
        provs = data.setdefault("providers", {})
        before = provs.get(a["provider"])
        provs[a["provider"]] = {**a["entry"], "changed_by": cmd.get("issued_by") or "owner",
                                "changed_utc": orch.now(), "change_reason": (a.get("reason") or "")[:300]}
        provider_policy.save(root, data)
        orch.emit("provider_policy_changed", "OWNER", provider=a["provider"],
                  before=provider_policy.effective_mode(before), after=provider_policy.effective_mode(provs[a["provider"]]),
                  mechanism=a["entry"].get("mechanism"), by=cmd.get("issued_by"))
        return "succeeded", {"provider": a["provider"], "before": provider_policy.effective_mode(before),
                             "after": provider_policy.effective_mode(provs[a["provider"]]),
                             "note": "budgets are estimates; provider billing is authoritative"}
    if kind == "set_runtime_settings":  # D117: re-validated at execution; config.json is re-read every tick
        import runtime_settings
        errs = runtime_settings.validate(a["settings"], allow_expiring=True)
        if errs:
            return "rejected", {"error": "; ".join(errs)}
        plain, expiring = runtime_settings.split_expiring(a["settings"])
        before, after = runtime_settings.apply(orch.CONFIG, plain, orch.config())
        orch.record_expiring_settings(plain, expiring)  # D186: reverted by the supervisor when due
        orch.emit("runtime_settings_changed", "OWNER", keys=",".join(sorted(after))[:400],
                  by=cmd.get("issued_by"), reason=(a.get("reason") or "")[:300])
        lifted = orch.recheck_reserve_park(orch.config())  # D173: a raised reserve re-checks an existing park
        return "succeeded", {"before": before, "after": after, "applies": "next supervisor tick (no restart)",
                             "park_lifted": bool(lifted)}
    if kind == "resume_principal":  # D173: the owner's Resume; nobody edits supervisor state by hand
        lifted = orch.lift_principal_limit((a.get("reason") or "owner resume")[:200], cmd.get("issued_by") or "owner")
        return "succeeded", {"resumed": bool(lifted), "was": (lifted or {}).get("type"),
                             "note": "the principal wakes on the next tick if work is waiting" if lifted
                             else "the principal was not parked"}
    if kind == "dismiss_alert":
        import alerts
        try:
            ok = alerts.dismiss(orch._data_root(), a["id"])
        except ValueError:
            ok = False
        return ("succeeded", {"dismissed": True}) if ok else (
            "rejected", {"error": "only an information alert can be dismissed; the others clear when their cause is gone"})
    if kind == "checkpoint_create":
        return orch.execute_checkpoint_command(cmd, tasks)
    if kind in ("checkpoint_resume", "checkpoint_worktree_restore"):
        return orch.execute_checkpoint_op_command(cmd, tasks)
    if kind.startswith("goal_"):
        return orch.execute_goal_command(cmd)
    if kind.startswith("visual_"):
        return orch.execute_visual_command(cmd, tasks)
    if kind == "accept_scope_principal":  # D129: the principal's own, recorded channel
        if cmd.get("issued_by") != "principal":
            return "rejected", {"error": "accept_scope_principal is the principal's command; the owner uses approve"}
        t = tasks.get(a["task"])
        if t is None or not t.get("scope_violation"):
            return "rejected", {"error": "no recorded write-scope violation for that task"}
        if {str(f) for f in a["files"]} != {str(f) for f in t["scope_violation"]}:
            return "rejected", {"error": "files must be exactly the flagged files", "flagged": t["scope_violation"]}
        if not re.fullmatch(r"D\d{1,4}", a["record"]):
            return "rejected", {"error": "record must be a numbered DECISIONS entry (D###)"}
        t["scope_violation_accepted"] = {"by": "principal", "role": "principal", "command_id": cmd["command_id"],
                                         "files": list(a["files"]), "record": a["record"], "detail": a["detail"][:500]}
        orch.history(t, f"write-scope violation accepted by the PRINCIPAL ({a['record']}): {', '.join(a['files'])}")
        return "succeeded", {"task": a["task"], "accepted_files": len(a["files"]), "by": "principal",
                             "record": a["record"]}
    if kind == "approve":
        if a["scope"].startswith("scope:"):  # D72 (G3): the owner accepts a write-scope violation explicitly
            if cmd.get("issued_by") in ("principal", "worker"):
                return "rejected", {"error": "only the owner can accept a write-scope violation (D72)"}
            t = tasks.get(a["scope"][6:])
            if t is None or not t.get("scope_violation"):
                return "rejected", {"error": "no recorded write-scope violation for that task"}
            t["scope_violation_accepted"] = {"by": cmd.get("issued_by"), "role": "owner", "command_id": cmd["command_id"],
                                             "files": list(a.get("files") or t["scope_violation"]),
                                             "record": a.get("record"), "detail": (a.get("detail") or "")[:500]}
            orch.history(t, f"write-scope violation accepted by the owner ({cmd.get('issued_by')})")
            return "succeeded", {"task": a["scope"][6:], "accepted_files": len(t["scope_violation"])}
        if a["scope"].startswith("plan:") and cmd.get("issued_by") in ("principal", "worker"):
            return "rejected", {"error": "a plan can only be approved by the owner (D72)"}
        if a["scope"].startswith("plan:"):  # D66: the owner's plan approval releases the held work
            res = orch.release_plan_hold(tasks, a["scope"][5:], cmd.get("issued_by") or "owner")
            return ("succeeded" if res.get("accepted") else "rejected"), res
        return "succeeded", {"approval_id": cmd["command_id"], "scope": a["scope"]}
    return "rejected", {"error": f"no executor for {kind}"}
