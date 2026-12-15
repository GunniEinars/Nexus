"""D182 (R01/R03 lesson): a task's declared inputs are checked before dispatch; it waits READY with a recorded reason
while they are missing and dispatches as soon as they exist."""
import time

import orch


def test_a_task_waits_for_missing_inputs_and_dispatches_once_they_exist(env):
    need = "docs/required-input.md"
    env.add(env.task("Q1", "done", requires=[need]))
    for _ in range(3):
        orch.tick(orch.config())
        time.sleep(0.1)
    t = env.tasks()["Q1"]
    assert t["state"] == "READY" and "required-input.md" in t.get("precondition_wait", "")
    assert env.events("precondition_missing", "Q1")
    (env.repo / need).parent.mkdir(parents=True, exist_ok=True)
    (env.repo / need).write_text("present\n", encoding="utf-8")
    env.drive(lambda: env.state_of("Q1") not in ("READY",))
    assert "precondition_wait" not in env.tasks()["Q1"]


def test_legitimate_path_a_task_without_requirements_dispatches_as_before(env):
    """D26: nothing changes for tasks that declare no inputs."""
    env.add(env.task("Q2", "done"))
    env.drive(lambda: env.state_of("Q2") not in ("READY",))
