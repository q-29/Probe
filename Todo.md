# Probe review follow-up

## Open runtime validation (needs a live Roblox client)

- [ ] In an authorized Roblox test place, verify Live attaches only after clicking, pauses by detaching, and handles a changed `__namecall` entry without overwriting it.
- [ ] In an authorized test place, confirm each temporary character property is restored when unchanged, left untouched if independently changed, and cleaned up when Close is clicked mid-probe.
- [ ] Verify save/load, schema-7 migration, Wipe behavior, and clipboard export using an executor that supports those APIs.
- [ ] In an authorized test place, exercise Live pause, Wipe, Close, GUI removal, respawn, and a place change; confirm the metatable is restored or a detach-failed warning is visible and the observer cannot be installed again.
- [ ] In an authorized test place, check the title bar, warnings, Live remote list, and wrapped rows at the smallest supported window size.

## Completed

### Eleventh-round fixes (safety invariants, README numbers, readability)

- [x] Added a short safety invariant list to README, with one named source-contract test for each invariant and a note that runtime behavior still needs a live Roblox client.
- [x] Audited README numbers against `main.lua`: score bands (0–14, 15–34, 35–59, 60–84, 85–100), caps, probe amounts and timings, file limits, and schema 7/8; added a source-contract check for these numbers.
- [x] Read `main.lua` for section order and helper order, forward-declared section 7 state and `findingKey` before section 5 fingerprint evidence used them, marked other forward declarations, and added comments for the restore rule, detach rule, no-network rule, and explicit clipboard rule.
- [x] Checked `main` history, repository files, branch cleanup, and the overnight-run note in README's development section.

### Tenth-round fixes (no-network, no-execution, file writes, clipboard audit)

- [x] Audited every network and loader name: no request, `http_request`, `syn.request`, `loadstring`, `require`, `import`, `getasset`, `firesignal`, `queue_on_teleport`, or `queueonteleport` call exists; `request`, `http_request`, `loadstring`, `getcustomasset`, `getscriptbytecode`, `getreg`, `getgc`, `getloadedmodules`, and `firesignal` appear only as sUNC presence-list names checked with `type()`. `HttpService` is used only for local `JSONEncode`/`JSONDecode`, with no HTTP request method.
- [x] Confirmed saved snapshot text and decompiled source are never executed: saved files only pass through `JSONDecode` and field validation; `decompile` output is only length-checked or keyword-matched; `getscriptclosure` only returns a closure for `decompile` and that closure is never called.
- [x] Moved the compatibility temporary file into `ACProbeV7/` when folder APIs are available (documented flat fallback), tracked any leftover temp path, and made Wipe delete it and report failures alongside the saved snapshot; documented every write path, file name, size, and Wipe cleanup.
- [x] Confirmed clipboard calls only happen in the explicit JSON button handler with the JSON report; compatibility only checks function presence and no startup, scan, Live, Probe, or Wipe action copies to the clipboard.
- [x] Added round-10 source-contract tests for banned calls and loaders, JSON-only `HttpService` use, read-only script closure/decompile use, write paths/Wipe cleanup, and explicit JSON-only clipboard use; updated README network, execution, file, and clipboard notes.

### Ninth-round fixes (read-only scan safety, bounds, reporting, Luau syntax)

- [x] Keep scan probes read-only: remove temporary `Instance.new` objects from `probe_hooks`, inspect existing `game`, `Workspace`, `Player`, and current `Humanoid` objects only, and keep remotes/attributes/connections/scripts as read-only lookups.
- [x] Bound scans and waits: cap probe scans at 5,000 items or 2 seconds, bound compatibility decompile checks, global fingerprint keys, recorded call arguments, outcome monitors, and Close/startup cleanup waits (10-second timeout with attempt cap).
- [x] Stop scans clearly on place change or GUI/game shutdown; stop Live when the GUI parent is gone; report Close timeout and let the user retry; make the Heartbeat compatibility check always attempt disconnect.
- [x] Report only observed evidence: hook rows say non-C Lua function with source/upvalue evidence and qualified owner guesses, behavioral rows state co-occurrence with cause not established, character rows include observed values/paths, and skips include counts and first errors.
- [x] Add per-instance and per-container `pcall` handling across probes so one bad Instance or property logs a skip row and the scan continues; report failed container reads with what was skipped.
- [x] Fix Luau/executor syntax: use `type` for functions/plain values and `typeof` for Instances, replace `debug.info` with guarded `debug.getinfo`, and keep deprecated globals and Roblox-only local names out.
- [x] Add round-9 source-contract tests for read-only scan calls, bounds and stop conditions, observed-evidence wording, per-item skip reporting, and Luau/executor syntax rules; update README runtime and close notes.

### Eighth-round fixes (first-run guide and honest tabs)

- [x] Add a first-run README section that states what to do before the first scan, what all 10 tabs show after the scan, and that the scan does not change the character while Probe changes WalkSpeed, JumpPower, and HipHeight for 2 seconds each (about 7 seconds total).
- [x] Add troubleshooting entries for hook unavailable, detach failed, file I/O unavailable, save too large, clipboard unavailable, and GUI parent missing, each with a next step and no safety promise.
- [x] Replace vague armed prompts: Probe shows **Confirm probe** and states the exact property changes, timing, and restore rule; Wipe shows **Confirm wipe** and states what it stops, clears, and deletes. Both reset stale title text when the arm expires.
- [x] Make the Detections tab skip click instructions when empty, add a remainder row when more than 60 rows exist so the header count matches the list, and make the Outcomes empty-state text list the changes the monitor actually records, including HipHeight emphasis.
- [x] Expand `.gitignore` for temporary files, add a README repository file list checked against the real files, and move open runtime validation items above completed rounds in Todo.
- [x] Add round-8 source-contract tests for the first-run claims, troubleshooting entries and wording, two-click prompts, tab count/empty/label rules, repository files, `.gitignore`, and Todo order.

- [x] Require a two-click confirmation before running character probes; cancel them on Close and wait for cleanup.
- [x] Restore WalkSpeed, JumpPower, and HipHeight only when the same character is still active and the value still matches the probe's change. Removed automatic position and noclip probes to avoid disruptive movement/collision changes.
- [x] Report remote traffic during probe windows as observation only; do not score or attribute temporal coincidences as causes.
- [x] Install the Live observer only after explicit opt-in, detach it on pause/close, and report failed cleanup without silently stacking another hook.
- [x] Use a checked, unique temporary filename for the file-I/O compatibility test and only remove the file Probe created.
- [x] Protect executor identity detection, recover a stale legacy guard when its UI is absent, and clear the new guard after startup failure or successful shutdown.
- [x] Validate persisted schema, place, size, and field shapes; preserve raw finding state and restore valid saved outcomes.
- [x] Make baseline toggling and reputation cycling functional, persisted, and consistent with the score and severity display.
- [x] Make Wipe clear the current-session index and invalidate pending outcome monitors; report when disk deletion is unavailable.
- [x] Align fingerprint confidence labels with equal-weight marker thresholds and describe matches as heuristic candidates.
- [x] Expand the README with usage boundaries, side effects, data handling, limitations, and local development checks.
- [x] Add dependency-free source-contract regression tests for the reviewed invariants.
- [x] Fix `safe()` so successful `false` return values are preserved rather than converted to `nil`.

## Follow-up fixes (source review)

- [x] Make the Wipe confirmation use one handler with an arm token so repeated clicks do not stack connections; report "Memory only" when file I/O or deletion is unavailable.
- [x] Have Probe turn Live on only for its own sequence and attempt to detach it when the sequence ends; leave a user-enabled Live session alone.
- [x] Give each Live session a generation token so a quick pause/resume cannot stack render loops; refuse to install while detach is failed.
- [x] Refuse to install the Live observer without `getnamecallmethod`, and handle a failed metatable relock by rolling back or reporting detach failure instead of leaving it silent.
- [x] Verify restored character properties by reading them back, and mark a probe change as applied only after the assignment succeeds.
- [x] Wrap snapshot building in `saveNow` and JSON export so a snapshot error cannot abort Close or the export button; keep all network APIs out of the script.
- [x] Tighten schema 7 to 8 merging: limit and dedupe saved sessions, cap restored outcomes, merge saved session/account provenance, and keep raw finding fallbacks.
- [x] Mark the current session closed on successful Close, after detach and before the final save.
- [x] Require a real GUI parent before using the `gethui()` result.
- [x] Add source-contract checks for controls, no-network behavior, merge caps/rules, Wipe/Close ordering, Probe cleanup, and Live lifecycle.

## Second-round fixes (source review)

- [x] Require the `getrawmetatable`/`setreadonly` compatibility check to relock the metatable; a failed relock now reports the feature as failed instead of "metatable control".
- [x] Guard the sUNC `getfenv` lookup so a missing or throwing `getfenv` cannot abort startup.
- [x] Split `mergeLoaded` into session, finding, preference, and outcome helpers; reject empty keys, texts, and remote names, cap restored reputation and baseline at 2,000 entries each, and count a merged finding only when it was actually merged or stored.
- [x] Wrap each outcome monitor loop in `pcall` so an error still clears the active entry and skips saving partial consequences; avoid indexing a missing `PlayerGui` in the character snapshot.
- [x] Bound profiler shape keys, shape text, distinct shapes, and distinct callers per remote; show render errors in the Live row and reset profiler error counts on Wipe.
- [x] Block Run All and Probe while startup is running, start the first scan only after the startup flag clears, wrap the scan loop and post-probe display so a crash cannot leave a busy flag set or fail silently, report failed startup, scan, or probe display with a warning, and list every Wipe cleanup issue together.
- [x] Require the probe target to still be the character's current Humanoid before setup and before restore; mark detach failed when a hook assignment and the metatable relock both fail; use the single "Close anyway and reload the client" detach-failure message.
- [x] Match Detections reputation and baseline keys to each finding's stored key.
- [x] Add source-contract tests for the second-round fixes.

## Third-round fixes (source review)

- [x] Refuse Run All while a Probe sequence is running, so scans cannot read probe-modified character values.
- [x] Keep `currentSession.findingsByKey` in sync with the 500-per-category findings cap by removing evicted keys, and cap pushed finding text and optional remote/path fields at the same limits the loader accepts.
- [x] Refresh `compatScore` and `findingCount` inside `buildSnapshot` so saved files and clipboard export share one update path; save only session headers for older history rows so snapshots do not repeat finding text for every session.
- [x] Reject empty strings in restored string lists.
- [x] Bound runtime growth: reputation drops its oldest entry at 2,000, baseline refuses new marks at 2,000 with a visible no-change message, profiling keeps at most 128 distinct remotes plus one combined row and 2,000 call timestamps per remote, and Wipe resets the remote counter.
- [x] Re-run local hook checks when the Hook Checks view renders, guard `Humanoid:GetState()` errors, and share `findingKey`, `countKeys`, `getCharacterParts`, and `reportFailure` helpers instead of duplicate code.
- [x] Replace forward-looking empty-state text in the Recs and Fingerprint tabs with statements of fact.
- [x] Add source-contract tests for the third-round fixes and update README/Todo.

## Fourth-round fixes (guard the earlier rounds)

- [x] Mark saved session rows that carry no finding details (`detailsOmitted`) and skip them in the Changes tab, so a header-only older session is not compared as if it had no findings.
- [x] Raise the loaded session finding-index limit from 2,000 to 4,000 so it matches the 500-per-category runtime cap across 8 categories, and give every writer, loader, and merge limit one named constant at the top of `main.lua` (snapshot size, finding count, remote/path/key/weight/reason/kick/session/account/executor/sUNC/outcome text limits, and timestamp clamp).
- [x] Make `saveNow` return a named failure and show it in the title bar for scans, probes, Detections clicks, and Close; Close now keeps the window open with a named save failure and a second click closes without saving.
- [x] Name refused actions in the title bar: Run All, Probe, Live, Wipe, and JSON now say why they were refused or which step failed; a failed probe cleanup or restore is also named in the title bar; Wipe names the reason the saved file was not deleted.
- [x] Report why a saved snapshot was not loaded in the Overview tab.
- [x] Add `tests/test_source_helpers.py`: a dependency-free tokenizer check that every local function is defined once, every one is used, and every bare call resolves to a local or a known global. It is not a full parser and does not model block scope or shadowing.
- [x] Align the Controls section of README with the on-screen bottom-bar labels and order, and list the same control flow in the Recs tab.
- [x] Add source-contract tests for the fourth-round fixes.

## Fifth-round fixes (fresh-eyes review)

- [x] Send crashed probe findings into declared categories (behavioral crashes to `remotes`; all others to their own category) and scan-loop crashes to `environment`, so they appear in snapshots, Detections, Overview, and Wipe; previously the undeclared `runner` and `behavioral` keys were saved nowhere and never cleared.
- [x] Count `warn` connection findings in the architecture classifier (the probe only emits `warn`, so the old `fail`-only count was always zero), connect a Live-observed Kick ending to the kick recommendation, list only outcomes the monitor records in the empty Outcomes view, and replace the duplicate Detections category list with `CATEGORIES`.
- [x] Type-check every executor fallback primitive (`getrawmetatable`, `newcclosure`, `setclipboard`/`toclipboard`/`syn.write_clipboard`, `getnamecallmethod`, `decompile`), drop a non-table `getgenv` result instead of indexing it later, and use `safe(gethui)` plus a `typeof` Instance check before falling back to `CoreGui` and `PlayerGui`; warn in executor output instead of returning silently when no GUI parent exists.
- [x] Add a numbered 16-section map at the top of `main.lua`, normalize all boxed section markers to match it, and remove the unused `Stealth.findings` and `Stealth.detectable` fields.
- [x] Add a remainder row when Live hides profiles past the first 20, and a skip row when the connections probe has no character signals to inspect.
- [x] Strengthen source tests: exact `persistLoad` failure returns, real fingerprint branch checks, narrower merge sections, literal push categories checked against `CATEGORIES`, duplicate key-builder count, and a `probe_` reference check in the helper analyzer.
- [x] Document each executor API fallback and its missing-API message in README, and add source-contract tests for the fifth-round fixes.

## Sixth-round fixes (judgement and round-trip audit)

- [x] Bound the signal score to 0–100, ignore non-positive weights, keep `ok`/`skip` findings at weight zero, exclude baseline rows from both score and flagged counts in Overview, label the header "Signal score" (zero band "No scored signals"), and reuse one score value in JSON export.
- [x] Replace the baseline hint's "cosmetic" wording, add source-contract checks that recommendation generation and rendering never use safety, detection, or rule-avoidance claims, and state the score's limits in README and on the Recs tab.
- [x] Make fingerprint evidence read only flagged findings that are not baseline or confirmed benign, match remote markers against remote names, script markers against script names, source markers against recorded source keywords, and global markers against `getgenv` globals; fix markers that could never be recorded by the scanner, make movement and validator candidates match real scanner keywords, and pick the best high or medium candidate without letting a 1/1 match block a qualifying medium match.
- [x] Bound the per-call Live hook path: remove growing `callTimes` and `states` history, cache the suspicious-remote set and rebuild it only when findings change, bump `findingsVersion` on finding updates and Wipe, and cap concurrent outcome monitors at 16.
- [x] Keep round-trip fields within loader limits at write time (account, executor fields, sUNC text, kick message, reputation reason, ended timestamp, finding session/account lists), cap in-memory session lists, evict unweighted rows first when a category is full, and refuse to save a snapshot above 2 MiB.
- [x] Add round-6 source-contract tests for score bounds, recommendation wording, fingerprint evidence and marker reachability, round-trip clamps and size guard, eviction preference, and bounded hook paths.

## Seventh-round fixes (Live observer lifecycle and GUI fit)

- [x] Write the Live observer states and allowed moves as a checked transition table (`off`, `installing`, `on`, `pausing`, `paused`, `resuming`, `detaching`, `detach failed`, `closed`); refuse and warn on any other move, and route install, pause, detach, Close, Wipe, and GUI/game shutdown through it.
- [x] Give the hook a reentrancy guard, keep one instrumentation pass per call, call the original `__namecall` with the same `self` and arguments, return its exact result without a `pcall` wrapper, and report hook instrumentation errors in the profiler error count.
- [x] Refuse double installs by checking the state, installed flag, hook slot, and detach-failed flag; map failed relocks and rollbacks to `detach failed`; make detach restore the original only when the metatable entry is still this observer's hook.
- [x] Cover every exit: pause, Close normal/save-failed/anyway paths, Wipe, hook error, place change in the Live loop, `ScreenGui.Destroying`, `game.Destroying`, and character respawn; failed detaches warn to executor output and keep the load guard set; respawn resets the diff baseline and cancels in-flight outcome monitors.
- [x] Reset the suspicious-remote cache on Wipe and confirm every finding-level, weight, baseline, reputation, merge, and eviction change bumps the version read by the Live hook.
- [x] Fit the GUI to small viewports with a viewport-updated `UIScale` and centered anchor; wrap long title-bar warnings, truncate header info without overlap, wrap rows with dynamic heights, show full remote names in the Live tab, and disconnect the viewport listener on shutdown.
- [x] Add round-7 source-contract tests for the state table, hook wrapper and install/detach guards, every exit path, cache invalidation, and GUI fit/wrapping.
