import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logi_mx_switch as m
from logi_mx_switch import (
    build_hidpp_report,
    report_to_arg,
    parse_read_blocks,
    match_response,
    keyboard_watcher,
    software_id,
    validate_target_host,
    classify_open_output,
    extract_error_lines,
    push_mouse,
    default_config,
)


class test_build_hidpp_report:
    def test_matches_windows_script_shape(self):
        # Windows original: 0x11,0x00,0x0a,0x1b,0x01,zeros = setCurrentHost(1)
        # with swid 0xb; ours uses swid 0x0D but the same layout
        report = build_hidpp_report(0x00, 0x0A, 0x1, [0x01])
        assert report[0] == 0x11
        assert report[1] == 0x00
        assert report[2] == 0x0A
        assert report[3] == (0x1 << 4) | software_id
        assert report[4] == 0x01
        assert report[5:] == [0x00] * 15
        assert len(report) == 20

    def test_iroot_get_feature(self):
        report = build_hidpp_report(0xFF, 0x00, 0x0, [0x18, 0x14])
        assert report[:6] == [0x11, 0xFF, 0x00, software_id, 0x18, 0x14]

    def test_too_many_params_rejected(self):
        try:
            build_hidpp_report(0xFF, 0x00, 0x0, [0] * 17)
            assert False, "expected ValueError"
        except ValueError:
            pass


class test_report_to_arg:
    def test_format(self):
        assert report_to_arg([0x11, 0xFF, 0x0A]) == "0x11,0xFF,0x0A"


class test_parse_read_blocks:
    def test_real_output_from_device(self):
        # verbatim hidapitester v0.6 output captured live on 02/07/2026
        out = (
            "Opening device, vid/pid:0x046D/0xB023, usagePage/usage: FF43/202\n"
            "Device opened\n"
            "Writing output report of 20-bytes...wrote 20 bytes:\n"
            " 11 FF 00 0D 18 14 00 00 00 00 00 00 00 00 00 00 00 00 00 00\n"
            "Reading up to 20-byte input report, 2000 msec timeout..."
            "read 20 bytes:\n"
            " 11 FF 00 0D 0A 00 01 00 00 00 00 00 00 00 00 00 00 00 00 00\n"
            "Reading up to 20-byte input report, 2000 msec timeout..."
            "read 0 bytes:\n"
            " 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00\n"
            "Closing device\n"
        )
        blocks = parse_read_blocks(out)
        assert len(blocks) == 1
        assert blocks[0][:5] == [0x11, 0xFF, 0x00, 0x0D, 0x0A]
        assert len(blocks[0]) == 20

    def test_write_echo_not_parsed_as_read(self):
        out = (
            "Writing output report of 20-bytes...wrote 20 bytes:\n"
            " 11 FF 0A 1D 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00\n"
            "Closing device\n"
        )
        assert parse_read_blocks(out) == []

    def test_two_blocks(self):
        out = (
            "...read 20 bytes:\n"
            " 11 FF 05 00 01 00\n"
            "...read 20 bytes:\n"
            " 11 FF 00 0D 0A 03\n"
            "Closing device\n"
        )
        blocks = parse_read_blocks(out)
        assert len(blocks) == 2
        assert blocks[0][2] == 0x05
        assert blocks[1][2] == 0x00

    def test_no_read(self):
        assert parse_read_blocks("Device opened\nClosing device\n") == []

    def test_zero_bytes_read_drops_zero_buffer(self):
        out = (
            "...read 0 bytes:\n"
            " 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00\n"
            "Closing device\n"
        )
        assert parse_read_blocks(out) == []


class test_classify_open_output:
    # both denial outputs below were captured live on this Mac (02/07/2026)
    def test_not_permitted_denial(self):
        out = (
            "Opening device, vid/pid:0x046D/0xB023, usagePage/usage: FF43/202\n"
            "Error: could not open device at path: DevSrvsID:4301589615\n"
            "Error: hid_open_path: failed to open IOHIDDevice from mach "
            "entry: (0xE00002E2) (iokit/common) not permitted\n"
        )
        assert classify_open_output(out) == "denied"

    def test_privilege_violation_denial(self):
        out = (
            "Opening device, vid/pid:0x046D/0xB023, usagePage/usage: FF43/202\n"
            "Error: could not open device at path: DevSrvsID:4294974283\n"
            "Error: hid_open_path: failed to open IOHIDDevice from mach "
            "entry: (0xE00002C1) (iokit/common) privilege violation\n"
        )
        assert classify_open_output(out) == "denied"

    def test_denial_wins_over_could_not_open(self):
        out = "Error: could not open device\nError: Not Permitted\n"
        assert classify_open_output(out) == "denied"

    def test_absent(self):
        assert classify_open_output(
            "Error: no HID devices found for given vid/pid\n") == "absent"

    def test_no_device_code_is_absent(self):
        assert classify_open_output(
            "Error: open failed: (0xE00002C0) no device\n") == "absent"

    def test_unknown_open_error(self):
        out = (
            "Error: could not open device at path: DevSrvsID:1\n"
            "Error: hid_open_path: (0xE0000345) (iokit/common) mystery\n"
        )
        assert classify_open_output(out) == "open_failed"

    def test_success(self):
        out = "Device opened\nRead 20 bytes:\n 11 FF 00\nClosing device\n"
        assert classify_open_output(out) == "ok"


class test_extract_error_lines:
    def test_joins_error_lines(self):
        out = "Device opening\nError: one\nsomething\nError: two\n"
        assert extract_error_lines(out) == "Error: one | Error: two"

    def test_fallback_without_error_lines(self):
        assert extract_error_lines("weird output\n") == "weird output"


class test_validate_target_host:
    def test_valid(self):
        assert validate_target_host(0) == 0
        assert validate_target_host(2) == 2

    def test_rejects_out_of_range(self):
        for bad in (-1, 3, 255, 300):
            try:
                validate_target_host(bad)
                assert False, f"expected ValueError for {bad}"
            except ValueError:
                pass

    def test_rejects_non_int(self):
        for bad in ("1", 1.0, None, True):
            try:
                validate_target_host(bad)
                assert False, f"expected ValueError for {bad!r}"
            except ValueError:
                pass


class test_match_response:
    def make(self, b):
        return b + [0] * (20 - len(b))

    def test_ok(self):
        fn_sw = (0x0 << 4) | software_id
        resp = self.make([0x11, 0xFF, 0x00, fn_sw, 0x0A, 0x03])
        result = match_response(resp, 0xFF, 0x00, 0x0)
        assert result["kind"] == "ok"
        assert result["params"][0] == 0x0A

    def test_hidpp2_error(self):
        fn_sw = (0x1 << 4) | software_id
        resp = self.make([0x11, 0xFF, 0xFF, 0x0A, fn_sw, 0x02])
        result = match_response(resp, 0xFF, 0x0A, 0x1)
        assert result["kind"] == "error"
        assert result["error_code"] == 0x02

    def test_unrelated_event(self):
        resp = self.make([0x11, 0xFF, 0x05, 0x00, 0x01])
        assert match_response(resp, 0xFF, 0x0A, 0x1)["kind"] == "unrelated"

    def test_empty(self):
        assert match_response([], 0xFF, 0x0A, 0x1)["kind"] == "empty"

    def test_wrong_device_index(self):
        fn_sw = (0x0 << 4) | software_id
        resp = self.make([0x11, 0x00, 0x00, fn_sw, 0x0A])
        assert match_response(resp, 0xFF, 0x00, 0x0)["kind"] == "unrelated"

    def test_error_with_wrong_device_index_is_unrelated(self):
        fn_sw = (0x1 << 4) | software_id
        resp = self.make([0x11, 0x00, 0xFF, 0x0A, fn_sw, 0x02])
        assert match_response(resp, 0xFF, 0x0A, 0x1)["kind"] == "unrelated"


class two_clocks:
    """Wall clock plus an awake clock that stops while the Mac sleeps.
    tick(d) = d seconds pass while awake (both clocks move, e.g. a slow poll);
    sleep(d) = the Mac sleeps d seconds (only the wall clock moves);
    step_wall(d) = an NTP-style wall clock step (only the wall clock moves)."""

    def __init__(self):
        self.wall = 1_000.0
        self.awake = 50.0

    def tick(self, d):
        self.wall += d
        self.awake += d

    def sleep(self, d):
        self.wall += d

    def step_wall(self, d):
        self.wall += d


def _feed(w, present, c):
    return w.feed(present, c.wall, c.awake)


class test_keyboard_watcher:
    def test_fires_after_debounce(self):
        w = keyboard_watcher(1.0, 2)
        c = two_clocks()
        assert _feed(w, True, c) is False  # first poll, learns state
        c.tick(1)
        assert _feed(w, True, c) is False
        c.tick(1)
        assert _feed(w, False, c) is False  # absent 1/2
        c.tick(1)
        assert _feed(w, False, c) is True  # absent 2/2 -> fire
        c.tick(1)
        assert _feed(w, False, c) is False  # already fired, no repeat

    def test_blip_does_not_fire(self):
        w = keyboard_watcher(1.0, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(1)
        assert _feed(w, False, c) is False  # blip
        c.tick(1)
        assert _feed(w, True, c) is False  # back, counter reset
        c.tick(1)
        assert _feed(w, False, c) is False  # absent 1/2 again
        c.tick(1)
        assert _feed(w, False, c) is True

    def test_starts_absent_never_fires_until_seen_present(self):
        w = keyboard_watcher(1.0, 2)
        c = two_clocks()
        for _ in range(5):
            assert _feed(w, False, c) is False
            c.tick(1)
        _feed(w, True, c)
        c.tick(1)
        _feed(w, False, c)
        c.tick(1)
        assert _feed(w, False, c) is True

    def test_real_sleep_resyncs_without_firing(self):
        # Mac slept while keyboard was present, wakes with keyboard absent:
        # must NOT fire (the user long since switched and maybe came back)
        w = keyboard_watcher(1.0, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.sleep(100.0)  # wall clock moves, awake clock does not
        c.tick(1)
        assert _feed(w, False, c) is False
        c.tick(1)
        assert _feed(w, False, c) is False  # resynced to absent, no firing
        # keyboard returns then leaves again: normal behavior resumes
        c.tick(1)
        _feed(w, True, c)
        c.tick(1)
        _feed(w, False, c)
        c.tick(1)
        assert _feed(w, False, c) is True

    def test_debounce_of_one(self):
        w = keyboard_watcher(1.0, 1)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(1)
        assert _feed(w, False, c) is True

    def test_slow_polls_then_departure_fires(self):
        # Live bug 09/12/2026 on itspare: under CPU load each `--list` took
        # seconds, so every poll gap exceeded 5 * poll interval and the old
        # wall-clock guard resynced to absent without firing. A slow poll moves
        # both clocks, so it is not a sleep and the debounce must count on.
        w = keyboard_watcher(0.5, 4)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(3.5)
        assert _feed(w, True, c) is False  # slow poll, still present
        fired = []
        for _ in range(4):
            c.tick(3.5)
            fired.append(_feed(w, False, c))
        assert fired == [False, False, False, True]

    def test_timeout_gap_does_not_swallow_departure(self):
        # Two `--list` timeouts (8 s each, presence unknown, not fed) sit
        # between the last present poll and the first absent poll. The ~20 s
        # awake gap is load, not sleep: the absent poll must count.
        w = keyboard_watcher(0.5, 4)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(0.5)
        _feed(w, True, c)
        c.tick(20.0)
        assert _feed(w, False, c) is False  # absent 1/4, not a resync
        fired = []
        for _ in range(3):
            c.tick(0.5)
            fired.append(_feed(w, False, c))
        assert fired == [False, False, True]

    def test_push_blocking_loop_is_not_a_sleep(self):
        # push_mouse blocks the loop for up to ~35 s while awake. The keyboard
        # coming back and leaving again afterwards must still fire.
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(0.5)
        _feed(w, False, c)
        c.tick(0.5)
        assert _feed(w, False, c) is True  # fire, push starts
        c.tick(35.0)  # push blocks the loop
        assert _feed(w, True, c) is False  # keyboard came back during push
        c.tick(0.5)
        _feed(w, False, c)
        c.tick(0.5)
        assert _feed(w, False, c) is True

    def test_wall_clock_step_back_is_not_a_sleep(self):
        # An NTP step moves only the wall clock, backwards here: not a sleep,
        # the debounce goes on as normal.
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.step_wall(-3600.0)
        c.tick(0.5)
        assert _feed(w, False, c) is False  # absent 1/2
        c.tick(0.5)
        assert _feed(w, False, c) is True

    def test_sleep_just_below_threshold_does_not_resync(self):
        # threshold = 5 * 0.5 = 2.5 s of slept time
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.sleep(2.4)
        c.tick(0.5)
        assert _feed(w, False, c) is False  # absent 1/2, no resync
        c.tick(0.5)
        assert _feed(w, False, c) is True

    def test_sleep_just_above_threshold_resyncs(self):
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.sleep(2.6)
        c.tick(0.5)
        assert _feed(w, False, c) is False  # resync to absent
        c.tick(0.5)
        assert _feed(w, False, c) is False  # no fire after a resync

    def test_forward_wall_step_reads_as_sleep_known_limit(self):
        # Documented limit: a forward NTP step above the threshold looks like
        # a sleep (only the wall clock moves), so the watcher resyncs.
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.step_wall(3600.0)
        c.tick(0.5)
        assert _feed(w, False, c) is False
        c.tick(0.5)
        assert _feed(w, False, c) is False

    def test_awake_clock_going_back_resyncs(self):
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(0.5)
        c.awake -= 10.0
        assert _feed(w, False, c) is False  # resync, baseline reset
        c.tick(0.5)
        assert _feed(w, False, c) is False  # already absent, no fire
        c.tick(0.5)
        _feed(w, True, c)
        c.tick(0.5)
        _feed(w, False, c)
        c.tick(0.5)
        assert _feed(w, False, c) is True  # normal behavior resumes

    def test_absent_count_spans_unknown_polls(self):
        # Unknown polls (transport timeouts) are not fed: the debounce counts
        # known absent samples since the last present sample.
        w = keyboard_watcher(0.5, 3)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(0.5)
        assert _feed(w, False, c) is False  # absent 1/3
        c.tick(16.0)  # two 8 s timeouts, not fed
        assert _feed(w, False, c) is False  # absent 2/3
        c.tick(0.5)
        assert _feed(w, False, c) is True

    def test_real_sleep_during_push_resyncs_after_push(self):
        w = keyboard_watcher(0.5, 2)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(0.5)
        _feed(w, False, c)
        c.tick(0.5)
        assert _feed(w, False, c) is True  # fire, push starts
        c.tick(10.0)
        c.sleep(300.0)  # the Mac sleeps mid-push
        c.tick(5.0)
        assert _feed(w, True, c) is False  # resync to present, no fire
        c.tick(0.5)
        _feed(w, False, c)
        c.tick(0.5)
        assert _feed(w, False, c) is True

    def test_slow_poll_and_sleep_are_logged_with_both_gaps(self, caplog):
        caplog.set_level(logging.INFO, logger="logi_mx_switch")
        w = keyboard_watcher(0.5, 4)
        c = two_clocks()
        _feed(w, True, c)
        c.tick(9.0)
        _feed(w, True, c)
        c.sleep(600.0)
        c.tick(0.5)
        _feed(w, True, c)
        text = caplog.text
        assert "slow poll" in text and "awake gap 9.0s" in text
        assert "sleep/wake detected" in text and "slept ~600s" in text


class test_awake_clock:
    def test_returns_float_and_does_not_go_back(self):
        a = m.awake_clock()
        b = m.awake_clock()
        assert isinstance(a, float)
        assert b >= a

    def test_uses_clock_uptime_raw_when_available(self, monkeypatch):
        # macOS path: CLOCK_UPTIME_RAW (stops during sleep), not monotonic
        calls = []
        monkeypatch.setattr(m.time, "CLOCK_UPTIME_RAW", 8, raising=False)
        monkeypatch.setattr(m.time, "clock_gettime",
                            lambda clk: calls.append(clk) or 123)
        monkeypatch.setattr(m.time, "monotonic", lambda: 999.0)
        assert m.awake_clock() == 123.0
        assert calls == [8]

    def test_falls_back_to_monotonic_without_uptime_raw(self, monkeypatch):
        monkeypatch.delattr(m.time, "CLOCK_UPTIME_RAW", raising=False)
        monkeypatch.setattr(m.time, "monotonic", lambda: 42)
        assert m.awake_clock() == 42.0


class fake_transport:
    """Minimal transport double: is_present returns values from a queue (or the
    last value once exhausted), records how it was called, and can advance an
    injected clock on a chosen is_present call to simulate the machine sleeping
    mid-enumeration."""

    def __init__(self, present, clk=None, jump_on_present_call=None, jump=0.0):
        self._present = list(present) if isinstance(present, list) else [present]
        self.present_calls = 0
        self._clk = clk
        self._jump_on = jump_on_present_call  # 1-based is_present call index
        self._jump = jump

    def is_present(self, vidpid):
        self.present_calls += 1
        if self._clk is not None and self.present_calls == self._jump_on:
            self._clk.advance(self._jump)
        if len(self._present) > 1:
            return self._present.pop(0)
        return self._present[0]


class clock:
    """Injectable wall clock. sleep_fn(delay) advances it by `delay` unless a
    jump is scheduled, letting a test simulate the machine sleeping mid-loop."""

    def __init__(self):
        self.t = 0.0
        self.jump_on_next_sleep = None

    def now(self):
        return self.t

    def advance(self, d):  # simulate the machine sleeping during a blocking call
        self.t += d

    def sleep(self, delay):
        if self.jump_on_next_sleep is not None:
            self.t += self.jump_on_next_sleep
            self.jump_on_next_sleep = None
        else:
            self.t += delay


def _config(**over):
    cfg = dict(default_config)
    cfg["mouse_vidpid"] = "046D:B023"
    cfg["target_host"] = 0
    cfg.update(over)
    return cfg


def _patch_active_path(monkeypatch, *, discover=(0xFF, 0x0A),
                       host_info=(2, 1), set_ok=True, counter=None,
                       on_discover=None):
    def fake_discover(transport, vidpid):
        if counter is not None:
            counter["discover"] = counter.get("discover", 0) + 1
        if on_discover is not None:
            on_discover()
        return discover
    def fake_set(*a):
        if counter is not None:
            counter["set"] = counter.get("set", 0) + 1
        return set_ok
    monkeypatch.setattr(m, "discover_device_index", fake_discover)
    monkeypatch.setattr(m, "get_host_info", lambda *a: host_info)
    monkeypatch.setattr(m, "set_current_host", fake_set)


class test_push_mouse:
    def test_active_probe_even_when_mouse_not_listed(self, monkeypatch):
        # Mode A: the idle mouse is absent from `--list` (False), but the push
        # must still reach the active HID++ path and actually send the switch.
        counter = {}
        _patch_active_path(monkeypatch, counter=counter)
        c = clock()
        transport = fake_transport(False)  # never listed, before and after
        ok = push_mouse(transport, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert counter["discover"] >= 1
        assert counter["set"] == 1          # the switch was actually sent
        assert ok is True

    def test_active_probe_even_when_enumeration_unknown(self, monkeypatch):
        # None (transport timeout) must also reach the active probe and send.
        counter = {}
        _patch_active_path(monkeypatch, counter=counter)
        c = clock()
        # None while probing/deciding, then False to confirm departure
        transport = fake_transport([None, False])
        ok = push_mouse(transport, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert counter["discover"] >= 1
        assert counter["set"] == 1
        assert ok is True

    def test_none_and_false_take_distinct_log_paths(self, monkeypatch, caplog):
        _patch_active_path(monkeypatch, discover=(None, None))  # never reachable
        c = clock()
        with caplog.at_level(logging.INFO, logger="logi_mx_switch"):
            push_mouse(fake_transport([False]), _config(send_budget_s=1.0), 0,
                       now_fn=c.now, sleep_fn=c.sleep)
        false_log = caplog.text.lower()
        caplog.clear()
        c2 = clock()
        with caplog.at_level(logging.INFO, logger="logi_mx_switch"):
            push_mouse(fake_transport([None]), _config(send_budget_s=1.0), 0,
                       now_fn=c2.now, sleep_fn=c2.sleep)
        none_log = caplog.text.lower()
        # the two conditions must not be logged identically
        assert "not listed" in false_log
        assert "unknown" in none_log or "timeout" in none_log
        assert false_log != none_log

    def test_aborts_on_wall_clock_jump_during_backoff(self, monkeypatch):
        # Mode B: the Mac sleeps during a backoff sleep; abort, don't grind on.
        counter = {}
        _patch_active_path(monkeypatch, discover=(None, None), counter=counter)
        c = clock()
        c.jump_on_next_sleep = 700.0  # first backoff sleep straddles a sleep/wake
        transport = fake_transport(False)
        ok = push_mouse(transport, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert ok is False
        assert counter["discover"] == 1  # aborted right after the jump

    def test_does_not_send_after_sleep_during_discovery(self, monkeypatch):
        # If the Mac sleeps while discovering, the trigger is stale: must NOT
        # send a switch (would yank the mouse away after the user came back).
        counter = {}
        c = clock()
        _patch_active_path(monkeypatch, counter=counter,
                           on_discover=lambda: c.advance(700.0))
        ok = push_mouse(fake_transport(False), _config(), 0,
                        now_fn=c.now, sleep_fn=c.sleep)
        assert ok is False
        assert counter.get("set", 0) == 0  # no setCurrentHost sent

    def test_does_not_confirm_after_sleep_during_confirmation_delay(self, monkeypatch):
        # A sleep during the confirmation *delay* must not be read as "mouse gone".
        counter = {}
        _patch_active_path(monkeypatch, counter=counter)
        c = clock()
        c.jump_on_next_sleep = 700.0  # the first (confirmation) sleep straddles it
        # is_present would say False (=confirmed gone) without the sleep guard
        ok = push_mouse(fake_transport(False), _config(), 0,
                        now_fn=c.now, sleep_fn=c.sleep)
        assert counter["set"] == 1  # the send happened
        assert ok is False          # but departure was NOT falsely confirmed

    def test_does_not_confirm_after_sleep_during_confirmation_read(self, monkeypatch):
        # A sleep during the confirmation is_present *read* (not the delay) must
        # also not be accepted as a confirmed departure.
        counter = {}
        _patch_active_path(monkeypatch, counter=counter)
        c = clock()
        # is_present calls: 1 = top-of-loop probe, 2 = the confirmation read.
        transport = fake_transport(False, clk=c, jump_on_present_call=2, jump=700.0)
        ok = push_mouse(transport, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert counter["set"] == 1
        assert ok is False

    def test_does_not_trust_outcome_after_sleep_during_send(self, monkeypatch):
        # The Mac sleeps while setCurrentHost is in flight: don't confirm.
        c = clock()
        calls = {"set": 0}
        def fake_set(*a):
            calls["set"] += 1
            c.advance(700.0)  # sleep straddles the send itself
            return True
        monkeypatch.setattr(m, "discover_device_index", lambda *a: (0xFF, 0x0A))
        monkeypatch.setattr(m, "get_host_info", lambda *a: (2, 1))
        monkeypatch.setattr(m, "set_current_host", fake_set)
        ok = push_mouse(fake_transport(False), _config(), 0,
                        now_fn=c.now, sleep_fn=c.sleep)
        assert calls["set"] == 1  # the send was issued
        assert ok is False        # but departure was not falsely confirmed

    def test_no_attempt_starts_past_deadline(self, monkeypatch):
        # The loop-head budget guard: every attempt begins strictly before the
        # deadline, and the first attempt always runs.
        starts = []
        c = clock()
        def fake_discover(transport, vidpid):
            starts.append(c.now())
            return (None, None)
        monkeypatch.setattr(m, "discover_device_index", fake_discover)
        push_mouse(fake_transport(False), _config(send_budget_s=10.0), 0,
                   now_fn=c.now, sleep_fn=c.sleep)
        assert starts and starts[0] == 0.0
        assert all(s < 10.0 for s in starts)

    def test_gives_up_within_budget_when_mouse_unreachable(self, monkeypatch):
        # No sleep jump, mouse never answers: bounded by send_budget_s.
        counter = {}
        _patch_active_path(monkeypatch, discover=(None, None), counter=counter)
        c = clock()
        ok = push_mouse(fake_transport(False), _config(send_budget_s=10.0), 0,
                        now_fn=c.now, sleep_fn=c.sleep)
        assert ok is False
        assert 9.0 <= c.now() <= 12.0   # spent ~the budget, didn't run away
        assert counter["discover"] <= 9  # bounded number of attempts

    def test_bad_budget_falls_back_to_default(self, monkeypatch):
        # NaN/inf/negative/zero/garbage budgets must fall back to the 35s default
        # (finite spend), never loop forever nor exit immediately.
        _patch_active_path(monkeypatch, discover=(None, None))
        for bad in (float("nan"), float("inf"), -5.0, 0.0, "oops", None):
            c = clock()
            ok = push_mouse(fake_transport(False), _config(send_budget_s=bad), 0,
                            now_fn=c.now, sleep_fn=c.sleep)
            assert ok is False, f"budget={bad!r}"
            assert 30.0 <= c.now() <= 40.0, f"budget={bad!r} spent {c.now()}"

    def test_fast_path_uses_cache_and_skips_discovery(self, monkeypatch):
        # Mouse present at trigger + cached indices -> skip discovery, send
        # straight from the cache, confirm the present->absent departure.
        def boom(*a):
            raise AssertionError("discovery must be skipped on the fast path")
        monkeypatch.setattr(m, "discover_device_index", boom)
        monkeypatch.setattr(m, "get_host_info", boom)
        sent = {}
        def fake_set(transport, vidpid, di, fi, target):
            sent["idx"] = (di, fi); sent["target"] = target
            return True
        monkeypatch.setattr(m, "set_current_host", fake_set)
        c = clock()
        t = fake_transport([True, False])  # present at trigger, gone after send
        t.cached_change_host = (0xFF, 0x0A)
        ok = push_mouse(t, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert ok is True
        assert sent == {"idx": (0xFF, 0x0A), "target": 0}

    def test_slow_path_populates_cache(self, monkeypatch):
        # A successful full discover must cache the indices for next time.
        _patch_active_path(monkeypatch)   # discover=(0xFF,0x0A), host=(2,1), set ok
        c = clock()
        t = fake_transport(False)
        assert getattr(t, "cached_change_host", None) is None
        ok = push_mouse(t, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert ok is True
        assert t.cached_change_host == (0xFF, 0x0A)

    def test_stale_cache_invalidates_and_falls_back(self, monkeypatch):
        # A cached send that is NOT confirmed gone must invalidate the cache and
        # fall back to a full rediscovery within the same push.
        calls = {"discover": 0, "set": 0}
        def fake_discover(transport, vidpid):
            calls["discover"] += 1
            return (0x00, 0x0A)            # rediscovery finds a different index
        monkeypatch.setattr(m, "discover_device_index", fake_discover)
        monkeypatch.setattr(m, "get_host_info", lambda *a: (2, 1))
        def fake_set(*a):
            calls["set"] += 1
            return True
        monkeypatch.setattr(m, "set_current_host", fake_set)
        c = clock()
        # is_present: present at both triggers; attempt1 (fast) stays present
        # through confirmation so it is NOT confirmed and the cache is dropped;
        # attempt2 (slow) confirms gone (False).
        t = fake_transport([True, True, True, True, True, False])
        t.cached_change_host = (0xFF, 0x0A)
        ok = push_mouse(t, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert ok is True
        assert calls["discover"] == 1          # fell back to discovery
        assert calls["set"] == 2               # fast send + slow send
        assert t.cached_change_host == (0x00, 0x0A)  # refreshed from rediscovery

    def test_fast_path_send_error_invalidates_cache(self, monkeypatch):
        # A cached send that returns False (e.g. stale-index HID++ error) must
        # invalidate the cache and rediscover within the same push (regression:
        # invalidation must not sit behind `if sent:`).
        calls = {"discover": 0, "set": 0}
        def fake_discover(transport, vidpid):
            calls["discover"] += 1
            return (0x00, 0x0A)
        monkeypatch.setattr(m, "discover_device_index", fake_discover)
        monkeypatch.setattr(m, "get_host_info", lambda *a: (2, 1))
        def fake_set(*a):
            calls["set"] += 1
            return calls["set"] > 1        # 1st (cached) send fails, 2nd succeeds
        monkeypatch.setattr(m, "set_current_host", fake_set)
        c = clock()
        t = fake_transport([True, True, False])  # present at triggers, then gone
        t.cached_change_host = (0xFF, 0x0A)
        ok = push_mouse(t, _config(), 0, now_fn=c.now, sleep_fn=c.sleep)
        assert ok is True
        assert calls["set"] == 2
        assert calls["discover"] == 1              # cache invalidated -> rediscover
        assert t.cached_change_host == (0x00, 0x0A)

    def test_absent_mouse_does_not_false_confirm_from_cache(self, monkeypatch):
        # The false-success guard: cache present but mouse ABSENT (asleep) must NOT
        # blind-send and read the already-absent mouse as a confirmed switch; it
        # must fall back to real discovery (which fails honestly here).
        calls = {"discover": 0}
        def fake_discover(transport, vidpid):
            calls["discover"] += 1
            return (None, None)            # asleep: cannot be opened
        monkeypatch.setattr(m, "discover_device_index", fake_discover)
        def boom(*a):
            raise AssertionError("must not blind-send to an absent mouse")
        monkeypatch.setattr(m, "set_current_host", boom)
        monkeypatch.setattr(m, "get_host_info", lambda *a: (2, 1))
        c = clock()
        t = fake_transport(False)          # absent everywhere (asleep)
        t.cached_change_host = (0xFF, 0x0A)
        ok = push_mouse(t, _config(send_budget_s=3.0), 0,
                        now_fn=c.now, sleep_fn=c.sleep)
        assert ok is False                 # honest failure, not a false success
        assert calls["discover"] >= 1      # fell back to real discovery

    def test_fast_path_open_failure_not_confirmed_as_success(self, monkeypatch):
        # Mouse present in --list but the vendor open FAILS -> set_current_host
        # returns False (nothing sent). Even if the mouse then drops from
        # enumeration, the fast path must NOT read that as a confirmed switch; it
        # invalidates the cache and falls back to discovery (which also fails).
        monkeypatch.setattr(m, "set_current_host", lambda *a: False)  # open failed
        calls = {"discover": 0}
        def fake_discover(transport, vidpid):
            calls["discover"] += 1
            return (None, None)
        monkeypatch.setattr(m, "discover_device_index", fake_discover)
        monkeypatch.setattr(m, "get_host_info", lambda *a: (2, 1))
        c = clock()
        t = fake_transport([True, False, False])  # present at trigger, then gone
        t.cached_change_host = (0xFF, 0x0A)
        ok = push_mouse(t, _config(send_budget_s=3.0), 0,
                        now_fn=c.now, sleep_fn=c.sleep)
        assert ok is False                        # not falsely confirmed
        assert calls["discover"] >= 1             # cache dropped -> rediscovery
        assert t.cached_change_host is None


class test_set_current_host_open_status:
    """setCurrentHost must treat an unopened device (asleep/absent/denied) as NOT
    sent, so a later 'mouse absent' reading can't be mistaken for a real switch."""

    class _tx:
        def __init__(self, status):
            self._status = status
        def send_and_read(self, vidpid, report, read_timeout_ms=2000, reads=1):
            return self._status, []   # no reply blocks

    def test_opened_but_no_reply_counts_as_sent(self):
        # the expected success shape: open ok, link drops, no reply
        assert m.set_current_host(self._tx("ok"), "046D:B023", 0xFF, 0x0A, 0) is True

    def test_open_failed_is_not_sent(self):
        assert m.set_current_host(self._tx("failed"), "046D:B023", 0xFF, 0x0A, 0) is False

    def test_denied_is_not_sent(self):
        assert m.set_current_host(self._tx("denied"), "046D:B023", 0xFF, 0x0A, 0) is False


class test_launchd_plist:
    def test_daemon_runs_at_interactive_priority(self):
        # Background ProcessType starved the daemon on a loaded Mac
        # (09/12/2026: PRI 4, 0.06 s CPU in 5 minutes, a missed departure).
        import plistlib
        path = Path(__file__).resolve().parent.parent / "local.logi_mx_switch.plist"
        with open(path, "rb") as f:
            plist = plistlib.load(f)
        assert plist["ProcessType"] == "Interactive"
        assert plist["Nice"] < 0
        assert plist.get("LowPriorityIO", False) is False
        assert plist["KeepAlive"] is True and plist["RunAtLoad"] is True
