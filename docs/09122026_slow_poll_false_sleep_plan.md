# slow poll false sleep fix plan (09/12/2026)

Status: code and plist priority fix deployed on both Macs (10/12/2026). Live Easy-Switch round trip and a check under heavy load are open. Branch `fix/slow-poll-false-sleep`.

## problem
On 09/12/2026 the MX Keys keyboard moved from itspare-mb08 (slot 1) to the Mac Studio (slot 0). The mouse stayed on slot 1. The itspare watcher did not push the mouse.

## evidence (itspare logs/logi_mx_switch.log)
- 22:37:30: last good poll, keyboard present (logged as a time-jump resync to present=True).
- 22:37:46 and 22:38:03: `hidapitester timed out: --vidpid 046D:B35B --list` (8 s timeout), presence unknown.
- 22:38:06: first good poll after the timeouts saw the keyboard absent. The watcher logged `time jump detected (sleep/wake), resyncing state to present=False without firing`. No push.
- itspare load average was 66 on 8 cores (a `genai_images` Python job at 100% CPU). `pmset` shows `SleepDisabled 1`, so no time jump on itspare was a real sleep.
- Time-jump lines per day on itspare: 8 to 22 (5 to 7 Dec), 221 (8 Dec), 422 (9 Dec).

## root cause
`keyboard_watcher.feed()` treats any wall-clock gap between two polls above `time_jump_factor * poll_interval_s` (2.5 s with the live config) as a sleep/wake. The gap includes the duration of the `hidapitester --list` call. Under CPU load that call takes seconds or times out at 8 s. Unknown polls do not update `last_poll_time`, so the first good poll after a timeout always looks like a sleep. If the keyboard leaves inside that slow window, the watcher resyncs to absent and never fires.

## fix
1. Give `keyboard_watcher.feed()` a second clock value: an awake clock that stops while the Mac sleeps (`time.clock_gettime(time.CLOCK_UPTIME_RAW)` on macOS, `time.monotonic()` elsewhere).
2. Sleep time = wall-clock gap minus awake-clock gap. A slow poll adds the same time to both clocks, so the sleep time stays near 0. A real sleep adds time only to the wall clock.
3. Resync without a fire only when the sleep time is above `time_jump_factor * poll_interval_s`. Keep the current resync behavior for real sleeps.
4. Log a slow poll (large awake gap, no sleep) at INFO with both gaps, so the logs show load problems. Log a real sleep with both gaps.
5. `cmd_watch` passes `time.time()` and the awake clock to `feed()`.
6. Do not change `push_mouse`. Its two logged aborts (597 s, 915 s) were real sleeps.

## tests (write first, they must fail on the old code)
- slow poll then keyboard absent for `absent_polls_required` polls: fires.
- slow polls with a timeout gap (wall and awake both +20 s): no resync, debounce counts on.
- real sleep (wall +100 s, awake +0.5 s): resyncs without a fire (update the current test to pass both clocks).
- awake clock helper returns a float and does not go backwards.

## deploy
1. Codex review of plan and of the diff.
2. PR to `main`, merge after the owner agrees.
3. Copy `logi_mx_switch.py` to both live folders. Do not change their `config.json`.
4. Restart the daemons: `sudo launchctl kickstart -k system/com.omar.logi_mx_switch` on both Macs.
5. Verify: daemon running, start log line, a live Easy-Switch in both directions, the mouse follows.

## not in scope
- `push_mouse` sleep guard (no false aborts found).
- The load on itspare (owner workload).
- The stale working tree in the Mac Studio live folder (`/Users/macmini/projects/logi_mx_auto_switch`).

## progress log
- 09/12/2026: codex plan review (`/Users/macmini/projects/codex/logi_mx_slow_poll_plan_review.txt`). Applied: clamp a negative slept time to 0, resync when the awake clock goes back, tests at the threshold edges, a forward NTP step (known limit), an absent poll then unknown polls then an absent poll, and a real sleep during a push.
- 09/12/2026: old code reproduced the bug: a 20 s timeout gap and then 4 absent polls gave no fire.
- 09/12/2026: implemented `awake_clock()` and the two-clock `keyboard_watcher.feed(present, wall_now, awake_now)`. 66 tests pass.
- 09/12/2026: codex diff review (`/Users/macmini/projects/codex/logi_mx_slow_poll_diff_review.txt`): no blocking issues. Added tests for the macOS `CLOCK_UPTIME_RAW` path and the `time.monotonic` fallback.
- Deviation: `uv.lock` changed by one line (project version) only. A full `uv lock` with local uv 0.13.12 rewrote the lock format (revision 3 to 5), which can break CI on an older uv.
- 09/12/2026 22:56: deployed 0.2.1 code by file copy, restarted both daemons (owner typed the sudo passwords in a tmux pane). Mac Studio: new start line at 22:56:28. itspare: new process 65200 at 22:56:48, but no log line after 5 minutes.
- 09/12/2026 23:01: second root cause. Both live plists set `ProcessType` = `Background` (`spawn type = background`, PRI 4). itspare load average 156 to 192, swap 5.9 of 7 GB, pressure level 2. The process got 0.06 s CPU in 5 minutes. Fix: `ProcessType` = `Interactive`, `Nice` = -5 in the template and the live plists, plus a plist test. Plan: `/Users/macmini/.claude/plans/problem-still-not-solved-humming-wirth.md`.
- 09/12/2026: macOS Universal Control is on for both Macs. It adds no Logitech HID device (checked with `hidapitester --list`), so presence detection is not affected.
- 09/12/2026 23:07: more evidence (codex asked for it): 6 samples over 6 s at 10 minutes after start, STAT `Rs` (ready to run, not waiting for disk), 0.13 s CPU, PRI 4. The xpcproxy launch alone took 51 s. Process 65200 wrote its first log line at 23:21:22, 24.5 minutes after its start.
- Kept `Nice` = -5 (codex suggested to add it only if needed): each redeploy needs the owner's sudo passwords on two Macs, and the poller sleeps between polls.
- 10/12/2026 08:35: deployed with `/tmp/claude-501/lmx_deploy.sh` (root, owner typed the passwords): temp plist copy, lint, bootout, wait for exit, install root:wheel 644, bootstrap, backup restore on failure. Both Macs: `spawn type = interactive (4)`, PRI 31, NI -5. itspare start line at 08:35:53.371, the same second as the bootstrap.
- 10/12/2026 08:35:59: one-shot push as a temporary LaunchDaemon (same Python, so the same Input Monitoring grant): `mouse pushed to host channel 0 (confirmed gone from this Mac)`, exit 0. Mac Studio now has the keyboard and the mouse.
- Open: the itspare load fell to 3 before the deploy, so the new priority is not yet measured under heavy load. Compare timeout counts on the next heavy `genai_images` run (before: 70 timeouts and 44 time jumps from 00:00 to 08:35 on 10/12).
- Not tested live: a real macOS sleep with the new guard. Both Macs did not sleep since boot (`CLOCK_UPTIME_RAW` is equal to wall time since boot).
