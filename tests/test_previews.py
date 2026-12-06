"""R1A (WS4): per-task previews backend — configuration, loopback lifecycle, readiness and bounds.

Hermetic: no real subprocess is started. The launcher is a stub; the legitimate-path test starts a
stdlib HTTP server in a thread inside that stub, exactly the way R1E's production launcher will start
the real application (the principal binds it to the owned-job path, D81).
"""
from __future__ import annotations

import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import previews as pv


# --------------------------------------------------------------------------- helpers
class _Handle:
    """Inert stub handle; ``code`` can be changed to simulate the process ending."""

    def __init__(self, pid: int = 4242, code: int | None = None):
        self.pid = pid
        self.code = code
        self.terminated = 0

    def poll(self) -> int | None:
        return self.code

    def terminate(self) -> None:
        self.terminated += 1


def _raw(**over) -> dict:
    spec = {"argv": ["app", "serve"], "port_env": "PREVIEW_PORT", "ready_path": "/ready", "timeout_s": 5}
    spec.update(over)
    return spec


def _named(name: str = "web", **over) -> dict:
    return {name: _raw(**over)}


def _spec(name: str = "web", **over) -> pv.PreviewSpec:
    return pv.parse_previews(_named(name, **over))[name]


def _ok_get(status: int = 200, seen: list | None = None):
    def get(url: str, timeout: float = 0.0) -> int:
        if seen is not None:
            seen.append((url, timeout))
        return status
    return get


def _free_range(width: int = 40) -> tuple[int, int]:
    for _ in range(100):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((pv.HOST, 0))
            base = sock.getsockname()[1]
        finally:
            sock.close()
        if base + width <= 65535:
            return base, base + width
    raise RuntimeError("no free port range")


def _one_free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((pv.HOST, 0))
        return sock.getsockname()[1]
    finally:
        sock.close()


def _manager(launcher, *, http_get=None, **kw) -> pv.PreviewManager:
    return pv.PreviewManager(launcher, port_range=kw.pop("port_range", _free_range()),
                             http_get=http_get or _ok_get(), **kw)


# --------------------------------------------------------------------------- configuration
def test_parse_previews_accepts_a_legitimate_config():
    specs = pv.parse_previews({
        "web": {"argv": ["python", "-m", "http.server"], "port_env": "PREVIEW_PORT",
                "ready_path": "/", "timeout_s": 10},
        "api": {"argv": ["node", "server.js"], "port_env": "API_PORT", "ready_path": "/health"},
    })
    assert list(specs) == ["web", "api"]
    web = specs["web"]
    assert web.argv == ("python", "-m", "http.server")     # an argument list, never a shell string
    assert web.port_env == "PREVIEW_PORT"
    assert web.ready_path == "/"
    assert web.timeout_s == 10.0
    assert specs["api"].timeout_s == 30.0                  # documented default
    assert isinstance(web.argv, tuple)


BAD_CONFIGS = [
    pytest.param(_named(argv="python -m http.server"), id="argv-shell-string"),
    pytest.param(_named(argv=[]), id="argv-empty"),
    pytest.param(_named(argv=[""]), id="argv-empty-item"),
    pytest.param(_named(argv=["app", 3]), id="argv-non-string"),
    pytest.param(_named(argv=["x"] * 65), id="argv-too-many"),
    pytest.param(_named(argv=["x" * 1025]), id="argv-item-too-long"),
    pytest.param(_named(argv=["a\x00b"]), id="argv-nul"),
    pytest.param(_named(name="Web"), id="name-uppercase"),
    pytest.param(_named(name="-web"), id="name-leading-hyphen"),
    pytest.param(_named(name="a" * 33), id="name-too-long"),
    pytest.param(_named(name="web\n"), id="name-trailing-newline"),
    pytest.param(_named(port_env="port"), id="port-env-lowercase"),
    pytest.param(_named(port_env="1PORT"), id="port-env-leading-digit"),
    pytest.param(_named(port_env="A-B"), id="port-env-hyphen"),
    pytest.param(_named(port_env=""), id="port-env-empty"),
    pytest.param(_named(port_env="A" * 65), id="port-env-too-long"),
    pytest.param(_named(ready_path="ready"), id="ready-path-no-slash"),
    pytest.param(_named(ready_path="http://127.0.0.1/ready"), id="ready-path-scheme-and-host"),
    pytest.param(_named(ready_path="//evil.test/ready"), id="ready-path-protocol-relative"),
    pytest.param(_named(ready_path="/a//b"), id="ready-path-double-slash"),
    pytest.param(_named(ready_path="/a b"), id="ready-path-space"),
    pytest.param(_named(ready_path="/a\tb"), id="ready-path-tab"),
    pytest.param(_named(ready_path="/a\x00b"), id="ready-path-control"),
    pytest.param(_named(ready_path="/" + "a" * 512), id="ready-path-too-long"),
    pytest.param(_named(timeout_s=0), id="timeout-zero"),
    pytest.param(_named(timeout_s=301), id="timeout-too-high"),
    pytest.param(_named(timeout_s="30"), id="timeout-string"),
    pytest.param(_named(timeout_s=True), id="timeout-bool"),
    pytest.param(_named(timeout_s=float("nan")), id="timeout-nan"),
    pytest.param(_named(extra="x"), id="unknown-field"),
    pytest.param(["not", "a", "dict"], id="previews-not-object"),
    pytest.param({"web": ["not", "a", "dict"]}, id="spec-not-object"),
    pytest.param({"web": {"port_env": "P", "ready_path": "/"}}, id="missing-argv"),
    pytest.param({"web": {"argv": ["a"], "ready_path": "/"}}, id="missing-port-env"),
    pytest.param({"web": {"argv": ["a"], "port_env": "P"}}, id="missing-ready-path"),
    pytest.param({f"p{i}": _raw() for i in range(17)}, id="more-than-16-previews"),
]


@pytest.mark.parametrize("cfg", BAD_CONFIGS)
def test_parse_previews_refuses_each_bad_field(cfg):
    with pytest.raises(ValueError):
        pv.parse_previews(cfg)


def test_manager_refuses_a_non_loopback_host():
    def launcher(argv, cwd, env):
        return _Handle()

    for host in ("0.0.0.0", "localhost", "192.168.1.5", "::1", ""):
        with pytest.raises(ValueError):
            pv.PreviewManager(launcher, host=host)
    pv.PreviewManager(launcher).status() == []


def test_default_http_get_refuses_a_readiness_url_that_leaves_loopback():
    for url in ("http://example.com/", "https://127.0.0.1:1234/",
                "http://192.168.1.5:8000/ready", "http://127.0.0.1.evil.test:8000/"):
        with pytest.raises(ValueError):
            pv.default_http_get(url, timeout=0.1)  # refused before any connection is opened


# --------------------------------------------------------------------------- legitimate path (D26)
class _ReadyHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ready":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class _ServerHandle:
    def __init__(self, server: _Server, thread: threading.Thread):
        self.pid = os.getpid()
        self.server = server
        self.thread = thread
        self.terminated = 0

    def poll(self) -> int | None:
        return None if self.thread.is_alive() else 0

    def terminate(self) -> None:
        self.terminated += 1
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def test_legitimate_preview_server_reaches_ready_status_and_stop(tmp_path):
    handles: list[_ServerHandle] = []
    calls: list[dict] = []

    def launcher(argv, cwd, env):
        calls.append({"argv": argv, "cwd": Path(cwd), "env": dict(env)})
        port = int(env["PREVIEW_PORT"])
        server = _Server((pv.HOST, port), _ReadyHandler)
        thread = threading.Thread(target=server.serve_forever, name="r1a-preview", daemon=True)
        thread.start()
        handle = _ServerHandle(server, thread)
        handles.append(handle)
        return handle

    manager = pv.PreviewManager(launcher, port_range=_free_range())
    try:
        record = manager.start("T-1", "web", _spec(timeout_s=10), tmp_path)
        assert record["state"] == "ready", record["detail"]
        assert record["url"] == f"http://127.0.0.1:{record['port']}/"
        assert record["pid"] == os.getpid()
        assert record["ready_at"] is not None and record["ended_at"] is None
        assert calls[0]["argv"] == ["app", "serve"]
        assert calls[0]["cwd"] == tmp_path
        assert calls[0]["env"]["PREVIEW_PORT"] == str(record["port"])

        status = manager.status("T-1")
        assert len(status) == 1 and status[0]["state"] == "ready"
        assert status[0]["url"] == record["url"]

        stopped = manager.stop("T-1", "web")
        assert stopped["state"] == "stopped"
        assert stopped["url"] is None and stopped["ended_at"] is not None
        assert handles[0].terminated == 1
        assert not handles[0].thread.is_alive()
    finally:
        for handle in handles:
            if handle.thread.is_alive():
                handle.terminate()


# --------------------------------------------------------------------------- readiness outcomes
class _AdvancingClock:
    """Each call advances half a second, so a 1 s timeout ends after one failed readiness attempt."""

    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 0.5
        return self.now


def test_readiness_timeout_terminates_the_process(tmp_path):
    handle = _Handle()
    seen: list[str] = []

    def never(url, timeout=0.0):
        seen.append(url)
        raise ConnectionRefusedError("nothing is listening yet")

    manager = pv.PreviewManager(lambda argv, cwd, env: handle, port_range=_free_range(),
                                clock=_AdvancingClock(), http_get=never)
    record = manager.start("T-1", "web", _spec(timeout_s=1), tmp_path)

    assert record["state"] == "timeout"
    assert record["url"] is None and record["ended_at"] is not None
    assert "timed out" in record["detail"]
    assert len(record["detail"]) <= pv.MAX_DETAIL_CHARS
    assert seen and seen[0].startswith("http://127.0.0.1:")
    assert handle.terminated == 1


def test_process_exit_before_ready_is_exited(tmp_path):
    handle = _Handle(code=3)
    seen: list[str] = []

    def get(url, timeout=0.0):
        seen.append(url)
        return 200

    manager = pv.PreviewManager(lambda argv, cwd, env: handle, port_range=_free_range(), http_get=get)
    record = manager.start("T-1", "web", _spec(), tmp_path)

    assert record["state"] == "exited"
    assert "code 3" in record["detail"]
    assert record["url"] is None
    assert handle.terminated == 0        # the process already ended; nothing is killed
    assert seen == []                    # exit is checked before the HTTP probe


def test_launcher_raise_is_failed_with_a_bounded_detail(tmp_path):
    created = []

    def launcher(argv, cwd, env):
        if not created:
            created.append(object())
            raise RuntimeError("boom " + "x" * 1000)
        return _Handle()

    manager = _manager(launcher)
    failed = manager.start("T-1", "web", _spec(), tmp_path)

    assert failed["state"] == "failed"
    assert "launcher failed" in failed["detail"]
    assert len(failed["detail"]) <= pv.MAX_DETAIL_CHARS
    assert failed["url"] is None

    # The failed attempt released its port and its (task, name), so a retry is allowed.
    retry = manager.start("T-1", "web", _spec(), tmp_path)
    assert retry["state"] == "ready"


def test_a_3xx_readiness_response_is_accepted(tmp_path):
    handle = _Handle()
    manager = _manager(lambda argv, cwd, env: handle, http_get=_ok_get(302))
    record = manager.start("T-1", "web", _spec(), tmp_path)
    assert record["state"] == "ready"


# --------------------------------------------------------------------------- ports
def test_two_live_previews_get_distinct_ports_and_the_declared_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("BASE", "from-os")
    monkeypatch.setenv("PREVIEW_PORT", "9999")
    handles: list[_Handle] = []
    seen: list[tuple[list[str], Path, dict]] = []

    def launcher(argv, cwd, env):
        handles.append(_Handle(pid=5000 + len(handles)))
        seen.append((argv, Path(cwd), dict(env)))
        return handles[-1]

    manager = _manager(launcher, base_env={"BASE": "base"})
    first = manager.start("T-1", "alpha", _spec(), tmp_path)
    second = manager.start("T-1", "beta", _spec(), tmp_path)

    assert first["state"] == second["state"] == "ready"
    assert first["port"] != second["port"]
    assert first["pid"] != second["pid"]
    for (argv, cwd, env), record in zip(seen, (first, second)):
        assert argv == ["app", "serve"]
        assert cwd == tmp_path
        assert env == {"BASE": "base", "PREVIEW_PORT": str(record["port"])}  # os.environ is not read
    assert manager.teardown_task("T-1") == 2


def test_a_port_held_by_a_live_preview_is_not_handed_out_again(tmp_path):
    port = _one_free_port()
    manager = pv.PreviewManager(lambda argv, cwd, env: _Handle(), port_range=(port, port),
                                http_get=_ok_get())
    first = manager.start("T-1", "alpha", _spec(), tmp_path)
    assert first["port"] == port

    with pytest.raises(RuntimeError):
        manager.start("T-1", "beta", _spec(), tmp_path)   # the only port is held by a live preview

    manager.stop("T-1", "alpha")
    second = manager.start("T-1", "beta", _spec(), tmp_path)  # released only after stop
    assert second["state"] == "ready" and second["port"] == port


def test_an_externally_occupied_port_is_skipped(tmp_path):
    holder = None
    base = high = 0
    for _ in range(50):
        base, high = _free_range(30)
        candidate = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            candidate.bind((pv.HOST, base))
        except OSError:
            candidate.close()
            continue
        holder = candidate
        break
    assert holder is not None
    try:
        manager = pv.PreviewManager(lambda argv, cwd, env: _Handle(), port_range=(base, high),
                                    http_get=_ok_get())
        record = manager.start("T-1", "web", _spec(), tmp_path)
        assert record["state"] == "ready"
        assert record["port"] != base
        assert base < record["port"] <= high
    finally:
        holder.close()


# --------------------------------------------------------------------------- duplicate / teardown / bounds
def test_duplicate_task_and_name_refused_while_live_and_allowed_after_stop(tmp_path):
    manager = _manager(lambda argv, cwd, env: _Handle())
    first = manager.start("T-1", "web", _spec(), tmp_path)
    assert first["state"] == "ready"

    with pytest.raises(ValueError):
        manager.start("T-1", "web", _spec(), tmp_path)

    manager.stop("T-1", "web")
    again = manager.start("T-1", "web", _spec(), tmp_path)
    assert again["state"] == "ready"
    assert again["port"] == first["port"]           # ended previews released the port


def test_teardown_task_stops_all_of_its_previews_and_leaves_other_tasks_running(tmp_path):
    handles: dict[int, _Handle] = {}

    def launcher(argv, cwd, env):
        handle = _Handle()
        handles[int(env["PREVIEW_PORT"])] = handle
        return handle

    manager = _manager(launcher)
    alpha = manager.start("T-1", "alpha", _spec(), tmp_path)
    beta = manager.start("T-1", "beta", _spec(), tmp_path)
    other = manager.start("T-2", "alpha", _spec(), tmp_path)

    assert manager.teardown_task("T-1") == 2
    t1 = manager.status("T-1")
    assert [record["state"] for record in t1] == ["stopped", "stopped"]
    assert all(record["url"] is None for record in t1)
    assert handles[alpha["port"]].terminated == 1
    assert handles[beta["port"]].terminated == 1

    still = manager.status("T-2")
    assert len(still) == 1 and still[0]["state"] == "ready"
    assert still[0]["url"] is not None
    assert handles[other["port"]].terminated == 0

    assert manager.teardown_task("T-2") == 1
    assert manager.teardown_task("no-such-task") == 0


def test_status_records_are_bounded_and_oldest_ended_records_are_evicted(tmp_path):
    manager = _manager(lambda argv, cwd, env: _Handle(), max_records=2)
    for name in ("alpha", "beta", "gamma"):
        record = manager.start("T-1", name, _spec(), tmp_path)
        assert record["state"] == "ready"
        manager.stop("T-1", name)

    records = manager.status()
    assert len(records) == 2
    assert [record["name"] for record in records] == ["beta", "gamma"]
    assert all(record["state"] == "stopped" for record in records)


def test_status_filters_by_task_and_stop_of_an_unknown_preview_raises(tmp_path):
    manager = _manager(lambda argv, cwd, env: _Handle())
    manager.start("T-1", "web", _spec(), tmp_path)
    manager.start("T-2", "web", _spec(), tmp_path)
    assert [record["task_id"] for record in manager.status("T-1")] == ["T-1"]
    assert len(manager.status()) == 2
    with pytest.raises(KeyError):
        manager.stop("T-1", "no-such-preview")


def test_reap_marks_an_ended_process_exited_and_releases_its_port(tmp_path):
    port = _one_free_port()
    handle = _Handle(code=None)
    manager = pv.PreviewManager(lambda argv, cwd, env: handle, port_range=(port, port),
                                http_get=_ok_get())
    record = manager.start("T-1", "web", _spec(), tmp_path)
    assert record["state"] == "ready" and record["port"] == port

    handle.code = 7
    manager.reap()
    reaped = manager.status()[0]
    assert reaped["state"] == "exited"
    assert "code 7" in reaped["detail"]
    assert reaped["url"] is None

    handle.code = None                  # the next launch is a fresh, running process
    again = manager.start("T-1", "web", _spec(), tmp_path)
    assert again["state"] == "ready" and again["port"] == port   # the port was released by reap
