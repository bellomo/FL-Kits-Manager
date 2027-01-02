"""Running Claude Code for a task (claude -p, stream-json): what it answered, the tokens it used, the usage limits it
reported; the log of the app's runs, the estimates made from it. The real CLI is never run: the events below have the
shape Claude Code 2.1.330 prints."""

import datetime
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from flkm import claude_run
from fake_claude import LIMITS_EVENT, RESET_5H, RESET_7D, FakeClaude, lines, raw_popen, result_event
from flkm.claude_run import Limits, Task, Window

ACCOUNT, RUN_TASK = claude_run.account, claude_run.run_task  # the real ones: conftest's no_claude replaces them

T0 = datetime.datetime(2026, 11, 23, 15, 0, tzinfo=datetime.timezone.utc)


class FakeRun:
    def __init__(self, stdout="", code=0, stderr="", fail=None):
        self.stdout, self.code, self.stderr, self.fail, self.calls = stdout, code, stderr, fail, []

    def __call__(self, args, **kw):
        self.calls.append((args, kw))
        if self.fail:
            raise self.fail
        return subprocess.CompletedProcess(args, self.code, self.stdout, self.stderr)


TASK = Task("check", "Check the usage limits", "Reply with the single word ok.", "haiku", (), 5000)
WEB = Task("logo", "Find a logo", "find it", "sonnet", ("WebSearch", "WebFetch"), 40000)


# --- account ---------------------------------------------------------------------------------------------------------


def test_account_signed_in():
    status = {"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro", "email": "someone@example.com"}
    run = FakeRun(json.dumps(status))
    acct = ACCOUNT(Path("c.exe"), run=run)
    assert acct == claude_run.Account(True, "Pro")  # nothing personal is kept
    assert run.calls[0][0] == ["c.exe", "auth", "status", "--json"]


def test_account_not_signed_in_or_unknown():
    assert ACCOUNT("c", run=FakeRun(json.dumps({"loggedIn": False}))) == claude_run.Account(False, None)
    assert ACCOUNT("c", run=FakeRun("not json")) is None
    assert ACCOUNT("c", run=FakeRun("{}", code=1)) is None
    assert ACCOUNT("c", run=FakeRun(fail=OSError("gone"))) is None
    assert ACCOUNT("c", run=FakeRun(json.dumps(["x"]))) is None


def test_account_text():
    assert claude_run.Account(True, "Max").text() == "Max"
    assert claude_run.Account(True, None).text() == "signed in"
    assert claude_run.Account(False, None).text() == "not signed in"


# --- a run -----------------------------------------------------------------------------------------------------------


def test_run_a_task(tmp_path):
    popen = raw_popen(lines({"type": "system", "subtype": "init"}, LIMITS_EVENT, result_event("ok")))
    done = RUN_TASK(Path("c.exe"), TASK, tmp_path, popen=popen, now=lambda: T0)
    assert done.text == "ok" and done.model == "claude-haiku-5-5" and done.tokens == 4696
    assert done.cost_usd == 0.00082 and done.when == T0
    assert done.limits == Limits(
        Window(0.24, datetime.datetime.fromtimestamp(RESET_5H, datetime.timezone.utc), "allowed"),
        Window(0.25, datetime.datetime.fromtimestamp(RESET_7D, datetime.timezone.utc), "allowed"),
        T0,
    )
    args, kw = popen.calls[0]
    assert args[:2] == ["c.exe", "-p"] and kw["cwd"] == tmp_path and popen.processes[0].prompt == TASK.prompt
    assert kw["stdin"] == kw["stdout"] == subprocess.PIPE and kw["stderr"] == subprocess.STDOUT
    for pair in (["--model", "haiku"], ["--output-format", "stream-json"], ["--tools", ""]):
        i = args.index(pair[0])
        assert args[i : i + 2] == pair
    assert "--verbose" in args and "--no-session-persistence" in args
    assert "--allowedTools" not in args  # no tools, nothing to allow
    assert "--max-budget-usd" not in args and "timeout" not in kw  # no spending cap, no time limit: Cancel stops it


def test_run_with_tools_and_another_model(tmp_path):
    popen = raw_popen(lines(result_event("found")))
    done = RUN_TASK("c", WEB, tmp_path, model="opus", popen=popen, now=lambda: T0)
    args = popen.calls[0][0]
    assert args[args.index("--tools") + 1] == "WebSearch,WebFetch" and args[args.index("--model") + 1] == "opus"
    assert args[args.index("--allowedTools") + 1] == "WebSearch,WebFetch"  # -p has no one to ask: allowed beforehand
    assert done.limits is None  # no limits event


def test_run_errors(tmp_path):
    def fails(popen):
        with pytest.raises(claude_run.ClaudeError) as e:
            RUN_TASK("c", TASK, tmp_path, popen=popen, now=lambda: T0)
        return str(e.value)

    assert fails(raw_popen(fail=OSError("gone"))) == "Claude Code could not be started: gone"
    assert fails(raw_popen("boom\nlast line\n", code=1)) == "Claude Code stopped: last line"
    assert fails(raw_popen("", code=1)) == "Claude Code stopped without saying why."
    assert fails(raw_popen(lines(result_event("Budget exceeded", error=True)))) == "Claude stopped: Budget exceeded"
    assert fails(raw_popen("garbage\n" + lines(LIMITS_EVENT))) == "Claude Code stopped: garbage"
    # it stopped before reading the prompt: what it printed says why
    assert fails(raw_popen("error: bad option\n", code=1, dead_stdin=True)) == "Claude Code stopped: error: bad option"


def test_a_limit_reached_says_when_it_resets(tmp_path):
    reached = json.loads(json.dumps(LIMITS_EVENT))
    reached["rate_limit_info"]["unifiedWindows"]["five_hour"] = {
        "utilization": 1.0,
        "resetsAt": RESET_5H,
        "status": "rejected",
    }
    popen = raw_popen(lines(reached, result_event("limit", error=True)), code=1)
    with pytest.raises(claude_run.ClaudeError) as e:
        RUN_TASK("c", TASK, tmp_path, popen=popen, now=lambda: T0)
    reset = datetime.datetime.fromtimestamp(RESET_5H).strftime("%d/%m %H:%M")
    assert str(e.value) == f"Your Claude usage limit (5 hours) is reached: it resets on {reset}."
    assert e.value.limits.five_hour.status == "rejected"
    assert claude_run.limit_reached(e.value.limits)
    assert not claude_run.limit_reached(None) and not claude_run.limit_reached(Limits(None, None, T0))


# --- what Claude is doing, and Cancel --------------------------------------------------------------------------------


def tool(name, given):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": given}]}}


def test_what_claude_is_doing():
    assert claude_run.activity({"type": "system", "subtype": "init"}) == "Claude started"
    said = claude_run.activity(tool("WebSearch", {"query": "Bologna  home\nkit"}))
    assert said == "Searching the web: Bologna home kit"
    long = "x" * 200
    assert claude_run.activity(tool("WebSearch", {"query": long})) == "Searching the web: " + "x" * 89 + "…"
    assert claude_run.activity(tool("WebFetch", {"url": "https://store.bfc.it/a?b"})) == "Reading store.bfc.it"
    assert claude_run.activity(tool("WebFetch", {})) == "Reading a page"
    assert claude_run.activity(tool("Read", {"file_path": "C:/w/c03.jpg"})) == "Looking at c03.jpg"
    assert claude_run.activity(tool("Read", {})) == "Looking at a file"
    assert claude_run.activity(tool("Glob", {"pattern": "*"})) == "Using Glob"
    text = {"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}, "odd"]}}
    assert claude_run.activity(text) is None
    assert claude_run.activity({"type": "assistant"}) is None
    assert claude_run.activity({"type": "result"}) is None


def test_a_run_says_what_claude_does(tmp_path):
    said = []
    fake = FakeClaude(answer="found it")
    RUN_TASK("c", WEB, tmp_path, popen=fake.popen, now=lambda: T0, on_event=said.append)
    assert said == [
        "Claude started",
        "Searching the web: Bologna FC home kit 2026-27 official store",
        "Reading store.example.com",
    ]


def test_cancel_stops_a_run(tmp_path):
    fake = FakeClaude(answer="found it", hold=True)
    cancel = claude_run.Cancel()
    said = []

    def on_event(text):
        said.append(text)
        if text.startswith("Searching"):
            cancel.cancel()  # the user presses Cancel while Claude searches

    with pytest.raises(claude_run.Cancelled) as e:
        RUN_TASK("c", WEB, tmp_path, popen=fake.popen, now=lambda: T0, on_event=on_event, cancel=cancel)
    assert str(e.value) == "Cancelled." and fake.processes[0].killed and said[-1].startswith("Searching")


def test_cancel_from_another_thread(tmp_path):
    fake = FakeClaude(hold=True)
    cancel = claude_run.Cancel()
    out = []
    worker = threading.Thread(
        target=lambda: out.append(
            pytest.raises(claude_run.Cancelled, RUN_TASK, "c", WEB, tmp_path, popen=fake.popen, cancel=cancel)
        )
    )
    worker.start()
    for _ in range(500):
        if fake.processes and fake.processes[0].held.is_set():
            break
        time.sleep(0.01)
    cancel.cancel()  # the window's thread
    worker.join(5)
    assert out and fake.processes[0].killed


def test_cancelled_before_the_start_or_before_attaching(tmp_path):
    cancel = claude_run.Cancel()
    cancel.cancel()
    popen = raw_popen(lines(result_event("ok")))
    with pytest.raises(claude_run.Cancelled):
        RUN_TASK("c", TASK, tmp_path, popen=popen, cancel=cancel)
    assert popen.calls == []  # not even started
    late = claude_run.Cancel()
    process = raw_popen()([])
    late.cancelled = True
    late.attach(process)  # cancelled while it was starting: ended as soon as it is known
    assert process.killed


def test_cancel_when_the_process_already_ended():
    class Gone:
        def kill(self):
            raise ProcessLookupError("already ended")

    cancel = claude_run.Cancel()
    cancel.attach(Gone())
    cancel.cancel()
    assert cancel.cancelled
    with pytest.raises(claude_run.Cancelled):
        cancel.check()
    claude_run.Cancel().check()  # not cancelled: nothing happens


# --- the log of runs -------------------------------------------------------------------------------------------------


def done(when, tokens, kind="check", limits=None):
    return claude_run.Done(kind, "ok", "claude-haiku-5-5", tokens, 0.001, when, limits)


def test_the_runs_are_logged_and_read_back(home):
    lim = Limits(Window(0.24, T0, "allowed"), None, T0)
    claude_run.log_run(home, done(T0, 4696, limits=lim))
    claude_run.log_run(home, done(T0 + datetime.timedelta(hours=1), 5000, kind="logo"))
    runs = claude_run.runs(home)
    assert [(r.kind, r.tokens) for r in runs] == [("check", 4696), ("logo", 5000)]
    assert runs[0].limits == lim and runs[1].limits is None and runs[0].text == ""  # answers are not kept
    (home / "claude_runs.jsonl").write_text("not json\n" + (home / "claude_runs.jsonl").read_text(), encoding="utf-8")
    assert len(claude_run.runs(home)) == 2  # a damaged line is skipped
    assert claude_run.runs(home / "nowhere") == []


def test_estimate_from_past_runs():
    assert claude_run.estimate([], TASK) == 5000  # the task's own guess
    runs = [done(T0, n) for n in (4000, 9000, 6000)] + [done(T0, 99999, kind="logo")]
    assert claude_run.estimate(runs[:2], TASK) == 5000  # fewer than 3 runs of the kind
    assert claude_run.estimate(runs, TASK) == 6000  # their median


def test_tokens_used_in_a_window():
    runs = [done(T0 - datetime.timedelta(hours=h), 1000) for h in (1, 4, 30, 200)]
    assert claude_run.used_since(runs, T0, hours=5) == 2000
    assert claude_run.used_since(runs, T0, hours=24 * 7) == 3000


def test_last_limits_known():
    lim = Limits(Window(0.3, T0, "allowed"), None, T0)
    assert claude_run.last_limits([done(T0, 1, limits=lim), done(T0, 1)]) == lim
    assert claude_run.last_limits([done(T0, 1)]) is None


def test_limit_warning():
    soon = T0 + datetime.timedelta(hours=2)
    assert claude_run.limit_warning(None, T0) is None
    low = Limits(Window(0.24, soon, "allowed"), Window(0.25, soon, "allowed"), T0)
    assert claude_run.limit_warning(low, T0) is None
    high = Limits(Window(0.85, soon, "allowed"), Window(0.25, soon, "allowed"), T0)
    assert claude_run.limit_warning(high, T0) == "The 5-hour limit was 85% used: this run could reach it."
    gone = Limits(Window(1.0, soon, "rejected"), None, T0)
    assert claude_run.limit_warning(gone, T0).startswith("The 5-hour limit was reached")
    past = Limits(Window(1.0, T0 - datetime.timedelta(minutes=1), "rejected"), None, T0)
    assert claude_run.limit_warning(past, T0) is None  # reset since


def test_now_is_utc():
    assert claude_run._now().tzinfo is datetime.timezone.utc


def test_events_that_are_not_objects_and_a_window_missing(tmp_path):
    only_week = json.loads(json.dumps(LIMITS_EVENT))
    del only_week["rate_limit_info"]["unifiedWindows"]["five_hour"]
    popen = raw_popen("[1, 2]\n" + lines(only_week, result_event("ok")))
    done = RUN_TASK("c", TASK, tmp_path, popen=popen, now=lambda: T0)
    assert done.limits.five_hour is None and done.limits.seven_day.utilization == 0.25


def test_a_run_on_the_fake_claude_code(tmp_path):
    """the whole stream the fake Claude Code prints, with its tool calls, read as the real one"""
    fake = FakeClaude(answer="found it")
    done = RUN_TASK("c", WEB, tmp_path, popen=fake.popen, now=lambda: T0)
    assert done.text == "found it" and done.model == "claude-sonnet-5-5" and done.tokens == 4696 + 18000 + 800
    assert done.limits.five_hour.utilization == 0.24 and fake.runs[0]["tools"] == ["WebSearch", "WebFetch"]
    assert fake.runs[0]["allowed"] == ["WebSearch", "WebFetch"]
    assert ACCOUNT("c", run=fake) == claude_run.Account(True, "Pro")
    assert ACCOUNT("c", run=FakeClaude(knows_auth=False)) is None
    assert FakeClaude()(["c", "--nope"]).returncode == 1


def test_tools_denied_stop_the_run(tmp_path):
    """when Claude Code denies the task's tools (the user's own settings), the run says so instead of answering"""
    with pytest.raises(claude_run.ClaudeError) as e:
        RUN_TASK("c", WEB, tmp_path, popen=FakeClaude(deny=("WebFetch",)).popen, now=lambda: T0)
    assert str(e.value) == (
        "Claude Code did not let Claude use WebFetch (permission denied), so the task could not be done. "
        "Check the permissions in your Claude Code settings."
    )
    assert e.value.limits.five_hour.utilization == 0.24


def test_account_with_a_name_the_windows_code_page_cannot_read():
    """ "Á" in UTF-8 has the byte 0x81, which the Windows code page does not have"""
    said = '{"loggedIn": true, "subscriptionType": "max", "orgName": "Ángel"}'.encode()

    def run(args, **kw):
        return subprocess.run([sys.executable, "-c", f"import sys; sys.stdout.buffer.write({said!r})"], **kw)

    assert ACCOUNT("claude", run=run) == claude_run.Account(True, "Max")
