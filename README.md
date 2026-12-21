# Probe

Probe is a client-side diagnostic script for **Roblox experiences you own or are explicitly authorized to test**. It surfaces local observations for debugging an experience's defensive behavior; it is not a server-side security test, a bypass, or proof that a system is present or absent.

## Important limitations and safety

- Use it only in an isolated test place or other environment where you have permission. Do not run state-changing probes in public experiences or against other players.
- Most scans are observational, but the optional **Live** mode temporarily installs a `game.__namecall` observer. This changes the local client's call path. Live is off by default. The observer is installed only after you click Live or confirm a Probe. Pausing Live attempts to restore the previous metatable entry. If safe restoration fails, the UI reports that and offers a separate **Close anyway** action; the observer is inactive, the load guard remains set, and reloading the client is the safest cleanup. A failed detach blocks another observer from being installed, so hooks cannot stack silently. The Live row also shows the profiler error count and, when non-zero, the render error count.
- **Probe** temporarily changes the local character's WalkSpeed, JumpPower, and HipHeight for short observation windows. It does not perform an automatic position/teleport test. Probe requires two clicks within five seconds and is refused while startup, a scan, or another probe is running. Before a property is changed and again before cleanup, the target must still be the character's current Humanoid on the active character. Each property is restored only if the same character is still active and the value still equals the test value. If something else changes it during the window, Probe preserves that newer value rather than overwriting it. Cleanup reads the value back and reports a failure if the restore does not hold. Close cancels the sequence and waits for cleanup.
- Calls observed during a probe or near a monitored remote are temporal observations only. Probe does not establish that a call caused a state change or that the server accepted/rejected anything.
- Fingerprints and keyword matches are heuristics. A match is a lead to inspect, not identification. No client observation can establish server-side enforcement.

## Runtime

`main.lua` is a standalone Luau script that depends on Roblox client APIs and optional executor-provided APIs such as file I/O, metatable inspection, and script decompilation. It is not a normal Roblox Studio plugin and some views/features will be unavailable when those APIs are missing.

On startup, Probe runs compatibility checks and a read-only scan. Compatibility checks may briefly connect/disconnect a local signal, change the read-only state of a metatable before relocking it, and test hook support only on temporary local functions/tables. The metatable check passes only if the relock succeeds, so a half-unlocked metatable is reported as a failed check rather than "metatable control". The sUNC check tolerates a missing or throwing `getfenv`. The file-I/O check reserves a unique temporary filename before writing; when deletion is supported, it removes the temporary file. Run All and Probe are ignored until the startup checks finish. Local hook checks run again whenever the views refresh, so the Hook Checks tab includes the current Live observer when one is installed.

### Controls

- **Run All**: re-runs the local scans. It does not deliberately fire remotes. It is ignored while startup, another scan, or a Probe sequence is running.
- **Live (Off / On / Paused)**: enables/disables remote-call and local-state observation. This installs the observer only after explicit opt-in and attempts to detach it when paused. If the observer is unavailable, the button says so. If installing fails to relock the metatable, or detach fails, the button shows the failed state and does not install another observer. A crash in the scan loop or in a refresh is reported with a warning or error count instead of leaving the UI marked busy.
- **Probe**: click once to arm, then click again within five seconds to confirm the temporary local character changes. If Live is off, the confirming click turns it on for the probe sequence; at the end of the sequence Probe pauses Live and attempts to detach the observer. If Live was already on, Probe leaves it on. Only use in an authorized test environment.
- **JSON**: copies the current snapshot to the clipboard when clipboard support is available. It does not send data anywhere.
- **Wipe**: click twice within three seconds to confirm. It stops Live, clears in-memory history and pending outcome monitors, and attempts to delete the saved file. If file I/O or file deletion is unavailable, the UI says that only memory was cleared. If detach or file deletion fails, the status reports each failed cleanup item.
- **Close**: stops active work, waits for a probe to clean up, attempts to detach Live, saves the snapshot (marking the session closed when detach succeeds), then removes the UI. If detach fails, it reports that and offers **Close anyway**, which keeps the load guard set.

## Data and privacy

When file I/O is available, Probe stores a local JSON snapshot under `ACProbeV7/<placeId>.json` (or a flat-file fallback). The `ACProbeV7` folder name is kept so existing saved files still load. It may contain the Roblox account name and user ID, place ID, local script/instance paths, observations, and session history. Probe does not upload data or make HTTP requests. The JSON clipboard action is explicit; inspect the snapshot before sharing it.

Saved schema 7 and schema 8 snapshots are accepted. A snapshot is ignored unless it is valid JSON, at most 2 MiB, from the same place ID, and has a supported schema. Schema 7 records are merged into schema 8 data: finding keys are rebuilt, missing raw finding state (`rawLevel`, `rawWeight`) is derived from the saved level and weight, unknown fields are dropped or clamped, empty keys, texts, and remote names are rejected, the newest 59 unique saved sessions are kept (60 with the current session), at most 2,000 reputation entries and 2,000 baseline entries are restored, and at most 200 saved outcomes are restored. Reputation, baseline, session findings, and outcome history are restored only after field-by-field validation. Saved snapshots keep full finding lists only for the current session and the newest complete previous session, so older history rows do not repeat finding text.

Runtime tables are bounded: findings keep the newest 500 per category (evicted keys also leave the current-session index), finding text is capped at 2,048 characters, and optional remote and path fields at 255 and 1,024 characters, matching what the loader accepts. Profiling keeps at most 128 distinct remote names plus one `(other remotes)` row, 64 shapes and 64 callers per row, and 2,000 call timestamps per remote. Outcomes keep 200 entries. Reputation keeps at most 2,000 entries; a new entry at the limit drops the oldest one by set time. Baseline stops at 2,000 entries; a Shift-click at the limit makes no change and says so in the title bar.

## Development checks

Run the dependency-free source-contract regression checks with:

```sh
python3 -m unittest discover -s tests -v
```

These checks guard important source-level safety invariants. They do not emulate Roblox or replace runtime testing in an authorized test place. A full runtime test still needs Roblox/Luau APIs and a controlled experience.
