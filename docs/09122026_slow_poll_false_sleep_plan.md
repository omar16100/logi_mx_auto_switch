# slow poll false sleep fix plan (09/12/2026)

Status: implemented and reviewed, deploy pending. Branch `fix/slow-poll-false-sleep`.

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
- Not tested live: a real macOS sleep with the new guard. Both Macs did not sleep since boot (`CLOCK_UPTIME_RAW` is equal to wall time since boot).
