# docs index

Naming: DDMMYYYY_topic.md for dated docs, topic.md for evergreen.

| doc | type | summary |
|---|---|---|
| [../README.md](../README.md) | evergreen, overview | what this is, how it works, commands, config, deployment table |
| [c4model.md](c4model.md) | evergreen, architecture | source of truth for containers, components, data flows |
| [hidpp_reference.md](hidpp_reference.md) | evergreen, protocol | HID++ 2.0 message layout, IRoot/0x1814/0x1815, verbatim byte captures, hidapitester quirks |
| [troubleshooting.md](troubleshooting.md) | evergreen, ops | two-gate permission model (TCC + kernel root), error decoder, tccd/IOHID debug recipes, uninstall |
| [setup_new_machine.md](setup_new_machine.md) | evergreen, runbook | add the watcher to another Mac, step by step |
| [02072026_macos_port_plan.md](02072026_macos_port_plan.md) | dated, plan | original port plan, decisions, live bring-up history |
| [10072026_push_mouse_reliability_plan.md](10072026_push_mouse_reliability_plan.md) | dated, plan | push_mouse reliability (idle mouse, system sleep) and the 17 Jul fast switch path |
| [27092026_ci_and_license_hygiene_plan.md](27092026_ci_and_license_hygiene_plan.md) | dated, plan | CI workflow, repo hygiene, vendored hidapitester license material |
| [09122026_slow_poll_false_sleep_plan.md](09122026_slow_poll_false_sleep_plan.md) | dated, plan | slow polls under CPU load read as sleep/wake and swallowed a keyboard departure; wall vs awake clock fix |
| [../CHANGELOG.md](../CHANGELOG.md) | evergreen, releases | release notes per version |
| [../third_party/hidapitester/NOTICE.md](../third_party/hidapitester/NOTICE.md) | evergreen, license | vendored hidapitester: GPL-3.0, provenance (upstream commit, CI run), build steps, HIDAPI notices, exact source archives |
