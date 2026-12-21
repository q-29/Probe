# Probe review follow-up

## Completed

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

## Runtime validation still needed

- [ ] In an authorized Roblox test place, verify Live attaches only after clicking, pauses by detaching, and handles a changed `__namecall` entry without overwriting it.
- [ ] In an authorized test place, confirm each temporary character property is restored when unchanged, left untouched if independently changed, and cleaned up when Close is clicked mid-probe.
- [ ] Verify save/load, schema-7 migration, Wipe behavior, and clipboard export using an executor that supports those APIs.
