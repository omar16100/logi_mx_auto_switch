# todo

## done (02/07/2026) - COMPLETE, verified live both directions
- [x] cloned upstream repo, analyzed Windows PowerShell scripts
- [x] probed hardware: MX Keys 046D:B35B, MX Master 3 046D:B023, both BLE direct, HID++ vendor interface 0xFF43/0x0202
- [x] hidapitester v0.6 macOS universal in bin/
- [x] logi_mx_switch.py: watch/discover/switch/status, runtime feature discovery, debounce, sleep/wake guard
- [x] codex review round 1 (code) + round 2 (plan) + round 3 (TCC issue) applied
- [x] TCC findings: enumeration free; HID open needs Input Monitoring grant AND root (kernel IOHIDFamily privilegedClient gate on macOS 26, TCC allow alone insufficient, verified via unified log)
- [x] parser fix: hidapitester prints lowercase mid-line "read N bytes" and zero-filled buffers for 0-byte reads; tests now use verbatim captured output
- [x] 32 unit tests passing (uv run --with pytest pytest tests/)
- [x] hosts identified via keyboard 0x1815 friendly names (slots map to machines' Bluetooth names)
- [x] root LaunchDaemon installed on both Macs (slot 0: target_host 1, slot 1: target_host 0)
- [x] live verified: one-shot switch, watch auto-fire, full bidirectional round trip (logs both sides)

## deferred
- [ ] third pairing (slot 2) has no watcher; switching to it needs manual mouse switch back
- [ ] verify daemons after next reboot of each Mac (RunAtLoad set, expected fine)

## done (15/07/2026 and 17/07/2026) - released as 0.1.1 and 0.2.0
- [x] push_mouse always attempts the active HID++ path, wall-clock budget with backoff, sleep abort
- [x] cached ChangeHost indices fast path; hidpp_call tracks whether the device opened
- [x] 52 unit tests passing

## 09/12/2026 - slow poll false sleep fix, 0.2.1 (docs/09122026_slow_poll_false_sleep_plan.md)
- [x] root cause: wall-clock-only sleep guard read slow `--list` polls (CPU load, 8 s timeouts) as sleep/wake and swallowed a keyboard departure on itspare-mb08
- [x] fix: slept time = wall gap - awake gap (awake_clock = CLOCK_UPTIME_RAW); slow polls logged with both gaps
- [x] 12 new or updated keyboard_watcher tests (slow polls, timeout gap, push block, threshold edges, NTP steps, awake clock back, sleep during push); 66 tests pass
- [x] codex review of plan
- [x] codex review of diff (no blocking issues; added macOS clock path tests)
- [ ] PR, merge after owner agrees
- [ ] deploy to Mac Studio and itspare-mb08, live Easy-Switch check in both directions
- [ ] not tested live: a real macOS sleep with the new guard (both Macs do not sleep)

## 27/09/2026 - CI and hygiene (docs/27092026_ci_and_license_hygiene_plan.md)
- [x] GitHub Actions CI (ubuntu, setup-uv, uv run --locked pytest)
- [x] pytest in a uv dev dependency group; uv.lock refreshed
- [x] pytest >= 9.0.3 (GHSA-6w46-j5rx-g56g), dev-only and Python 3.10+; the watcher keeps Python 3.9 support
- [x] .gitignore: *.bak-*, .pytest_cache/
- [x] push reliability plan doc tracked as docs/10072026_push_mouse_reliability_plan.md (covers the 17 Jul fast path), registered in docs/index.md
- [x] c4model: push_mouse, index cache, CI, change log
- [x] README test count 32 -> 52
- [x] third_party/hidapitester: GPL-3.0 text, notice, HIDAPI notices, exact corresponding source (upstream commit 171aaf2 + hidapi-0.15.0), README License section
