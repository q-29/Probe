"""Source-level regression checks for the standalone Roblox Luau script.

These tests guard reviewed safety/correctness invariants without requiring Roblox.
They are intentionally source-contract tests, not a substitute for an authorized runtime test.
"""
from pathlib import Path
import fnmatch
import re
import unittest

try:
    from test_source_helpers import strip_lua
except ImportError:
    from tests.test_source_helpers import strip_lua


SOURCE = (Path(__file__).resolve().parents[1] / "main.lua").read_text(encoding="utf-8")


def section(start: str, end: str) -> str:
    start_at = SOURCE.index(start)
    end_at = SOURCE.index(end, start_at) if end else len(SOURCE)
    return SOURCE[start_at:end_at]


class ReviewRegressionTests(unittest.TestCase):
    def test_safe_preserves_false_results(self) -> None:
        safe = section("local function safe(", "local globalEnv")
        self.assertIn("if ok then return result end", safe)
        self.assertNotIn("return ok and result or nil", safe)

    def test_legacy_load_guard_can_recover_without_a_live_ui(self) -> None:
        guard = section("local globalEnv", "-- 1. Primitives")
        self.assertIn("existingGuard == true", guard)
        self.assertIn("hasGui ~= false then return end", guard)
        self.assertIn("loadedMarker = {active=true", guard)

    def test_executor_identification_is_protected(self) -> None:
        detect = section("local function detectExecutor()", "Executor = detectExecutor()")
        self.assertIn("pcall(identifyexecutor)", detect)

    def test_compat_file_probe_uses_a_reserved_temporary_path(self) -> None:
        file_test = section('{"file I/O",', '{"decompile",')
        self.assertIn('type(isfile) ~= "function"', file_test)
        self.assertIn('ACProbe_v%d_compat_', file_test)
        self.assertIn('exists == false', file_test)
        self.assertIn('type(delfile) == "function"', file_test)
        self.assertIn("cleaned = safe(isfile, p) == false", file_test)
        self.assertIn('return true, cleaned and "roundtrip ok; temporary file removed"', file_test)
        self.assertIn('or "roundtrip ok; unique temporary file remains"', file_test)
        self.assertIn('"isfile unavailable; safe file test skipped"', file_test)

    def test_compat_relock_failure_is_reported(self) -> None:
        meta = section('{"getrawmetatable+setreadonly",', '{"hookfunction",')
        self.assertIn("local relocked = pcall(setreadonly, mt, true)", meta)
        self.assertIn('if not relocked then return false, "relock failed" end', meta)
        self.assertLess(meta.index("local relocked"), meta.index("metatable control"))

    def test_sunc_uses_guarded_environment_lookup(self) -> None:
        sunc = section("local function runSUNC()", "-- 5. Candidate fingerprints")
        self.assertIn('local env = type(getfenv) == "function" and safe(getfenv) or nil', sunc)
        self.assertIn('if type(env) ~= "table" then env = nil end', sunc)
        self.assertIn('local globals = type(_G) == "table" and _G or {}', sunc)
        self.assertIn("local value = env and env[n] or globals[n]", sunc)
        self.assertNotIn("getfenv and getfenv()[n]", sunc)

    def test_live_hook_is_opt_in_and_pause_detaches(self) -> None:
        startup = section("-- 16. Kickoff", "")
        self.assertNotIn("installProfilerHook()", startup)
        live = section("local function startLive()", "runBtn.MouseButton1Click")
        self.assertIn("installProfilerHook()", live)
        stop_live = section("stopLive = function()", "runBtn.MouseButton1Click")
        self.assertIn("detachProfilerHook()", stop_live)
        self.assertIn("Profiler.detachFailed", live)

    def test_probe_cancels_and_always_attempts_conditional_cleanup(self) -> None:
        probe = section("-- 14. AutoProbe (explicitly confirmed", "-- 15. Runner + Live + Buttons")
        self.assertIn("AutoProbe.cancelRequested", probe)
        self.assertIn("pcall(teardown)", probe)
        self.assertIn("current ~= probeValue", probe)
        self.assertIn("player.Character ~= char", probe)
        self.assertIn("remote calls during observation window (not attributed)", probe)
        self.assertNotIn("riskyEnabled", probe)
        self.assertNotIn("Noclip", probe)

    def test_close_waits_for_cleanup_before_detaching(self) -> None:
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertIn("AutoProbe.cancelRequested = true", close)
        self.assertIn("if not waitForIdle(10) then", close)
        self.assertIn('notify("Close timed out while work was still stopping; click Close again")', close)
        idle = section("local function waitForIdle(timeoutSeconds)", "local probes = {")
        self.assertIn("while (AutoProbe.running or running or startupRunning) and attempts < maxAttempts and os.clock() < deadline do", idle)
        self.assertIn("task.wait(0.05)", idle)
        self.assertIn("local detached = stopLive()", close)
        self.assertIn("clearLoadedGuard()", close)

    def test_outcomes_are_not_scored_as_causal_evidence(self) -> None:
        outcomes = section("function Outcomes.startMonitor", "-- 9. Behavioral profiler")
        self.assertIn("not shutdownRequested", outcomes)
        self.assertNotIn('push("remotes"', outcomes)
        self.assertNotIn("push(", outcomes)
        self.assertNotIn("findings[", outcomes)

    def test_outcome_monitor_cleans_up_active_entry_and_skips_save_on_error(self) -> None:
        outcomes = section("function Outcomes.startMonitor", "-- 9. Behavioral profiler")
        self.assertIn("local loopOk = pcall(function()", outcomes)
        self.assertIn("if active and active.generation == generation then Outcomes.active[remoteName] = nil end", outcomes)
        self.assertLess(outcomes.index("Outcomes.active[remoteName] = nil"),
                        outcomes.index("if loopOk and #consequences > 0"))
        self.assertIn("if loopOk and #consequences > 0 and not shutdownRequested and generation == Outcomes.generation then", outcomes)
        self.assertIn("entries = {},  -- array of {remote, at, consequences}", SOURCE)

    def test_snapshot_gui_lookup_does_not_index_a_missing_playergui(self) -> None:
        snap = section("local function getCharSnapshot()", "function Outcomes.startMonitor")
        self.assertIn('local pg = player:FindFirstChild("PlayerGui")', snap)
        self.assertIn("return pg and #pg:GetChildren() or 0", snap)
        self.assertNotIn("player.PlayerGui:GetChildren()", snap)

    def test_wipe_clears_session_state_and_invalidates_pending_outcomes(self) -> None:
        wipe = section("wipeBtn.MouseButton1Click:Connect", "local closePending")
        self.assertIn("Outcomes.generation = Outcomes.generation + 1", wipe)
        self.assertIn("currentSession.findingsByKey = {}", wipe)
        self.assertIn('fullyWiped and "Wiped" or "Memory only"', wipe)

    def test_saved_data_is_schema_checked_and_outcomes_are_restored(self) -> None:
        persist = section("local function persistLoad()", "local function persistDelete()")
        self.assertIn("data.schema ~= SCHEMA", persist)
        self.assertIn("data.schema ~= LEGACY_SCHEMA", persist)
        self.assertIn("data.placeId ~= game.PlaceId", persist)
        self.assertIn("#content > MAX_SNAPSHOT_BYTES", persist)
        outcomes = section("local function mergeLoadedOutcomes(loaded)", "local function mergeLoaded(loaded)")
        self.assertIn("type(loaded.outcomes) ~= \"table\"", outcomes)
        self.assertIn("table.insert(Outcomes.entries", outcomes)

    def test_reputation_and_baseline_recompute_from_raw_finding_state(self) -> None:
        classification = section("local function applyFindingState", "local function push(")
        self.assertIn('class == "confirmed_benign"', classification)
        self.assertIn('weight, level = 0, "ok"', classification)
        self.assertIn("e.rawWeight", classification)
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertIn("UserInputService:IsKeyDown", detections)
        self.assertIn("Baseline[key] = nil", detections)
        self.assertIn("Baseline[key] = true", detections)
        self.assertIn("saveNow()", detections)
        self.assertIn('Reputation.Get(key) == "confirmed_benign"', detections)

    def test_detection_reputation_key_uses_entry_key(self) -> None:
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertIn("local key = findingKey(cat, f)", detections)
        self.assertIn("local key = findingKey(it.cat, it.f)", detections)
        self.assertNotIn('it.cat .. "|" .. it.f.text', detections)
        helpers = section("local SEV = {", "function Reputation.Get(key)")
        self.assertIn('return entry.key or (cat .. "|" .. entry.text)', helpers)
        push = section("local function push(", "local function mergeLoadedSessions(loaded)")
        self.assertIn("key=key, level=observedLevel, weight=observedWeight", push)

    def test_fingerprint_confidence_matches_documented_thresholds(self) -> None:
        classify = section("local function classifyFingerprint()", "-- 6. Local hook visibility")
        self.assertIn("local ev = fingerprintEvidence()", classify)
        self.assertIn("local matched, total, hits = scoreFingerprint(fp, ev)", classify)
        self.assertIn("if matched > 0 and total > 0 then", classify)
        self.assertIn("local high, medium = nil, nil", classify)
        high_at = classify.index("if not high and m.ratio >= 0.8 and m.matched >= 3 then high = m end")
        medium_at = classify.index("if not medium and m.ratio >= 0.5 and m.matched >= 2 then medium = m end")
        primary_at = classify.index("local primary = high or medium")
        self.assertLess(high_at, medium_at)
        self.assertLess(medium_at, primary_at)
        self.assertLess(primary_at, classify.index("Fingerprint.primary = primary"))
        self.assertEqual(classify.count("Fingerprint.primary = primary"), 1)
        self.assertIn('Fingerprint.confidence = high and "high" or "medium"', classify)
        self.assertIn("Fingerprint.primary, Fingerprint.confidence = nil, \"low\"", classify)

    def test_controls_remain_present(self) -> None:
        for label in ('"Run All"', '"Probe"', '"Live: Off"', '"JSON"', '"Wipe"', '"Close"'):
            self.assertIn("makeButton(" + label, SOURCE)
        for handler in (
            "runBtn.MouseButton1Click:Connect(runAll)",
            "probeBtn.MouseButton1Click:Connect(function()",
            "liveBtn.MouseButton1Click:Connect(function()",
            "exportBtn.MouseButton1Click:Connect(function()",
            "wipeBtn.MouseButton1Click:Connect(function()",
            "closeBtn.MouseButton1Click:Connect(function()",
        ):
            self.assertIn(handler, SOURCE)

    def test_no_network_and_clipboard_export_is_explicit(self) -> None:
        for forbidden in (
            "HttpService:RequestAsync", "HttpService:GetAsync", "HttpService:PostAsync",
            "HttpService:Get(", "HttpService:Post(", ":HttpGet(", ":HttpPost(",
            "http_request(", "syn.request(", "socket.",
        ):
            self.assertNotIn(forbidden, SOURCE)
        self.assertIsNone(re.search(r"\bloadstring\s*\(", SOURCE))
        export = section("exportBtn.MouseButton1Click:Connect", "wipeBtn.MouseButton1Click:Connect")
        self.assertIn("pcall(buildSnapshot)", export)
        self.assertIn("setclipboard, json", export)
        self.assertIn('"Snap err"', export)
        save = section("local function saveNow()", "local function persistLoad()")
        self.assertIn("pcall(function() return HttpService:JSONEncode(buildSnapshot()) end)", save)
        self.assertNotIn("pcall(HttpService.JSONEncode, HttpService, buildSnapshot())", save)

    def test_live_observer_guards_against_stacking(self) -> None:
        forward = section("AutoProbe = {results", "local function snapshotCounts()")
        self.assertIn("local liveOn = false", forward)
        self.assertIn("local liveGeneration = 0", forward)
        self.assertIn("local stopLive", forward)
        live = section("local function startLive()", "runBtn.MouseButton1Click")
        self.assertIn("if Profiler.detachFailed then", live)
        self.assertIn("liveGeneration = liveGeneration + 1", live)
        self.assertIn("while liveOn and generation == liveGeneration and not shutdownRequested and screenGui.Parent ~= nil do", live)
        stop_live = section("stopLive = function()", "runBtn.MouseButton1Click")
        self.assertIn("liveGeneration = liveGeneration + 1", stop_live)
        self.assertIn('detached and "Live: Paused" or "Detach failed"', stop_live)
        install = section("local function installProfilerHook()", "local function detachProfilerHook()")
        self.assertIn("Profiler.installed or Profiler.hook ~= nil or Profiler.detachFailed", install)
        self.assertIn('if Profiler.state ~= "installing" and Profiler.state ~= "resuming" then return false, "unavailable" end', install)
        self.assertIn("not hasNamecallMethod", install)
        self.assertIn("if not relocked then", install)
        self.assertIn("rollbackRelocked", install)
        self.assertIn('if not assigned then\n        if not relocked then return false, "detach failed" end\n        return false, "unavailable"\n    end', install)
        self.assertIn('if rollbackRelocked then return false, "unavailable" end\n            return false, "detach failed"', install)
        self.assertIn('Profiler.installed = true\n        return false, "detach failed"', install)
        self.assertIn('Profiler.installed, Profiler.detachFailed = true, false\n    Profiler.hookBusy = false\n    return true, "on"', install)
        self.assertIn('hasNamecallMethod = type(getnamecallmethod) == "function"', SOURCE)

    def test_profiler_shape_and_caller_cardinality_is_bounded(self) -> None:
        shape = section("local function argShape(args)", "local function recordCall(")
        self.assertIn("local actual = args.n or #args", shape)
        self.assertIn("local count = math.min(math.floor(actual), MAX_CALL_ARGS)", shape)
        self.assertIn("if actual > count then parts[#parts+1] = \"...\" end", shape)
        self.assertIn("if #ks >= 12 then truncated = true; break end", shape)
        self.assertIn("tostring(k):sub(1, 32)", shape)
        self.assertIn('if truncated then ks[#ks+1] = "..." end', shape)
        self.assertIn('if #shape > 400 then shape = shape:sub(1, 400) .. "..." end', shape)
        record = section("local function recordCall(", "local function callstackTrace()")
        self.assertIn("shapeKinds=0", record)
        self.assertIn("if p.shapeKinds < 64 then", record)
        self.assertIn('local other = "(other shapes)"', record)
        self.assertIn('local key = (caller.path .. ":" .. caller.line):sub(1, 300)', record)
        self.assertIn("if p.callerKinds < 64 then", record)
        profiler = section("local Profiler = {", "local function getState()")
        self.assertIn("renderErrors = 0", profiler)

    def test_live_render_errors_are_visible_and_reset_by_wipe(self) -> None:
        live = section("local function startLive()", "runBtn.MouseButton1Click")
        self.assertIn("if not pcall(renderAll) then Profiler.renderErrors = Profiler.renderErrors + 1 end", live)
        render = section("local function renderLive()", "local function renderStealth()")
        self.assertIn("if Profiler.renderErrors > 0 then", render)
        self.assertIn('errorText = errorText .. string.format(" · render errors: %d", Profiler.renderErrors)', render)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("Profiler.errors, Profiler.renderErrors = 0, 0", wipe)

    def test_probe_restoration_is_verified_and_applied_after_write(self) -> None:
        probe = section("local function runPropertyProbe(", "local function runAutoProbes()")
        self.assertLess(probe.index("target[property] = probeValue"), probe.index("applied = true"))
        self.assertIn('if current ~= probeValue then return true, "value changed independently; preserved" end', probe)
        self.assertIn("could not verify restored value", probe)
        self.assertIn("restore did not hold", probe)
        self.assertIn("player.Character ~= char or target.Parent ~= char", probe)

    def test_property_probe_requires_same_active_humanoid(self) -> None:
        probe = section("local function runPropertyProbe(", "local function runAutoProbes()")
        self.assertEqual(probe.count('or char:FindFirstChildOfClass("Humanoid") ~= target'), 2)
        self.assertIn('error("character changed before probe")', probe)
        self.assertIn('return true, "character changed; old object left untouched"', probe)
        self.assertLess(probe.index('FindFirstChildOfClass("Humanoid") ~= target'), probe.index("applied = true"))

    def test_probe_observation_is_not_scored_and_live_is_detached(self) -> None:
        probe = section("-- 14. AutoProbe (explicitly confirmed", "-- 15. Runner + Live + Buttons")
        self.assertNotIn("push(", probe)
        self.assertNotIn("findingsIndex", probe)
        self.assertIn("AutoProbe.autoLive and not shutdownRequested and liveOn", probe)
        self.assertIn("liveGeneration == AutoProbe.liveGeneration", probe)
        self.assertIn("if not stopLive() then", probe)
        self.assertIn("observer could not be detached; reload the client", probe)
        confirm = section("probeBtn.MouseButton1Click:Connect", "liveBtn.MouseButton1Click:Connect")
        self.assertIn("AutoProbe.autoLive = autoLive", confirm)
        self.assertIn("AutoProbe.liveGeneration = liveGeneration", confirm)

    def test_wipe_confirmation_single_handler_and_unavailable_file_io(self) -> None:
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertEqual(wipe.count("wipeBtn.MouseButton1Click:Connect"), 1)
        self.assertIn("wipeArmToken = wipeArmToken + 1", wipe)
        self.assertIn("Profiler.installed or Profiler.detachFailed", wipe)
        self.assertIn("Outcomes.generation = Outcomes.generation + 1", wipe)
        self.assertIn("currentSession.findingsByKey = {}", wipe)
        self.assertIn('fullyWiped and "Wiped" or "Memory only"', wipe)
        delete = section("local function persistDelete()", "local function isFiniteNumber")
        self.assertIn('if not features.file_io then return false, "file I/O unavailable" end', delete)

    def test_wipe_reports_all_cleanup_issues(self) -> None:
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("local issues = {}", wipe)
        self.assertIn('if not fileDeleted then issues[#issues+1] = "saved file not deleted: " .. tostring(deleteErr or "unknown reason") end', wipe)
        self.assertIn('if not hookDetached then issues[#issues+1] = "observer could not be detached; reload the client" end', wipe)
        self.assertIn('titleLabel.Text = "In-memory data cleared; " .. table.concat(issues, "; ") .. "."', wipe)
        self.assertNotIn("History cleared; observer is inactive", wipe)

    def test_run_all_and_probe_guards_wait_for_startup(self) -> None:
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn('if AutoProbe.running then notify("Run All refused: a probe sequence is running"); return end', run_all)
        self.assertIn('if running then notify("Run All refused: a scan is already running"); return end', run_all)
        self.assertIn('if startupRunning then notify("Run All refused: startup checks are still running"); return end', run_all)
        self.assertIn("local loopOk, loopErr = pcall(function()", run_all)
        self.assertIn('pcall(push, "environment", "fail", 5, "Scan loop crashed: " .. tostring(loopErr) .. "; remaining probes skipped")', run_all)
        self.assertIn('push(p[3] or p[1], "fail", 5, "Probe \'" .. p[1] .. "\' crashed: " .. tostring(err) .. "; remaining checks in this probe skipped")', run_all)
        self.assertIn("local placeOk, scanPlace = pcall(function() return game.PlaceId end)", run_all)
        self.assertIn("scanPlaceId = placeOk and scanPlace or nil", run_all)
        self.assertIn("stopReason = scanStopReason()", run_all)
        self.assertIn('if stopReason == "place" then', run_all)
        self.assertIn('notify("Scan stopped: place changed; remaining probes skipped and results not saved")', run_all)
        self.assertIn("local finishOk, finishErr = pcall(function()", run_all)
        self.assertIn('reportFailure("scan display failed", finishErr)', run_all)
        probe_btn = section("probeBtn.MouseButton1Click:Connect(function()", "liveBtn.MouseButton1Click:Connect(function()")
        self.assertIn("if AutoProbe.running or running or startupRunning then", probe_btn)
        self.assertIn('notify("Probe refused: " .. reason)', probe_btn)
        kickoff = section("-- 16. Kickoff", "")
        self.assertLess(kickoff.index("    startupRunning = false\n"), kickoff.index("    if startupOk then\n"))
        self.assertIn("        if not shutdownRequested then task.spawn(runAll) end\n        return\n    end\n", kickoff)
        self.assertIn("    shutdownRequested = true\n    AutoProbe.cancelRequested = true", kickoff)
        self.assertIn('reportFailure("startup failed", startupErr, "see executor error output")', kickoff)
        self.assertLess(kickoff.index("if startupOk then"), kickoff.index("shutdownRequested = true\n    AutoProbe.cancelRequested = true"))

    def test_probe_runner_reports_display_failure(self) -> None:
        auto = section("local function runAutoProbes()", "-- 15. Runner + Live + Buttons")
        self.assertIn("local finishOk, finishErr = pcall(function()", auto)
        self.assertIn('reportFailure("probe display failed", finishErr, detachReport or failure)', auto)
        self.assertLess(auto.index("AutoProbe.running = false"), auto.index("local finishOk, finishErr = pcall(function()"))
        self.assertLess(auto.index("if not stopLive() then"), auto.index("local finishOk, finishErr = pcall(function()"))

    def test_schema_7_to_8_merge_rules_and_caps(self) -> None:
        self.assertIn("local SCHEMA = 8", SOURCE)
        self.assertIn("local LEGACY_SCHEMA = 7", SOURCE)
        self.assertIn("local MAX_SESSIONS = 60", SOURCE)
        self.assertIn("local MAX_REPUTATION = 2000", SOURCE)
        self.assertIn("local MAX_BASELINE = 2000", SOURCE)
        snapshot = section("local function buildSnapshot()", "local function saveNow()")
        self.assertIn("schema=SCHEMA", snapshot)
        self.assertIn("if #hist > MAX_SESSIONS then", snapshot)
        self.assertIn("outcomes=Outcomes.serialise()", snapshot)
        merge = section("local function mergeLoadedSessions(loaded)", "local function mergeLoaded(loaded)")
        self.assertIn("#loaded.sessions - (MAX_SESSIONS - 1) + 1", merge)
        self.assertIn("not seenSessions[s.id]", merge)
        self.assertIn("appendUnique(ex.sessions, savedStringList(e.sessions, MAX_SESSIONS, MAX_SESSION_ID), MAX_SESSIONS)", merge)
        self.assertIn("appendUnique(ex.accounts, savedStringList(e.accounts, MAX_SESSIONS, MAX_ACCOUNT_TEXT), MAX_SESSIONS)", merge)
        self.assertIn('SEV[e.rawLevel] and e.rawLevel or (SEV[e.level] and e.level or "info")', merge)
        self.assertIn("local excess = #Outcomes.entries - Outcomes.MAX", merge)
        self.assertIn("for _ = 1, excess do", merge)
        self.assertIn("if #Outcomes.entries <= Outcomes.MAX then break end", merge)
        self.assertIn("local startIndex = math.max(1, #list - (MAX_FINDINGS_PER_CATEGORY - 1))", merge)
        self.assertIn("#findings[cat] < MAX_FINDINGS_PER_CATEGORY", merge)
        self.assertIn("savedStringList(outcome.consequences, MAX_OUTCOME_CONSEQUENCES, MAX_OUTCOME_TEXT)", merge)
        sessions = section("local function mergeLoadedSessions(loaded)", "local function mergeLoadedFindings(loaded)")
        self.assertIn('if type(loaded.sessions) ~= "table" then return sess end', sessions)
        self.assertIn("#key > 0 and #key <= MAX_KEY_LENGTH", sessions)
        self.assertIn("#value.text > 0 and #value.text <= MAX_FINDING_TEXT", sessions)
        findings = section("local function mergeLoadedFindings(loaded)", "local function mergeLoadedPrefs(loaded)")
        self.assertIn('if type(loaded.findings) ~= "table" then return merged end', findings)
        self.assertIn("#e.text > 0 and #e.text <= MAX_FINDING_TEXT", findings)
        self.assertEqual(findings.count("merged = merged + 1"), 2)
        self.assertIn("return merged", findings)
        prefs = section("local function mergeLoadedPrefs(loaded)", "local function mergeLoadedOutcomes(loaded)")
        self.assertIn("if count >= MAX_REPUTATION then break end", prefs)
        self.assertIn("if count >= MAX_BASELINE then break end", prefs)
        self.assertIn('#key > 0 and #key <= MAX_KEY_LENGTH and type(value) == "table"', prefs)
        self.assertIn("#key > 0 and #key <= MAX_KEY_LENGTH and value == true", prefs)
        outcomes = section("local function mergeLoadedOutcomes(loaded)", "local function mergeLoaded(loaded)")
        self.assertIn('if type(loaded.outcomes) ~= "table" or not Outcomes then return end', outcomes)
        self.assertIn("#outcome.remote > 0 and #outcome.remote <= MAX_REMOTE_NAME", outcomes)
        orchestrator = section("local function mergeLoaded(loaded)", "-- 8. Client-visible changes")
        self.assertIn("loaded.schema ~= SCHEMA and loaded.schema ~= LEGACY_SCHEMA", orchestrator)
        self.assertIn("loaded.placeId ~= game.PlaceId", orchestrator)
        order = (
            "local sess = mergeLoadedSessions(loaded)",
            "local merged = mergeLoadedFindings(loaded)",
            "mergeLoadedPrefs(loaded)",
            "applyFindingState(entry, entry.key)",
            "mergeLoadedOutcomes(loaded)",
            "return merged, sess",
        )
        positions = [orchestrator.index(token) for token in order]
        self.assertEqual(positions, sorted(positions))

    def test_storage_path_and_gui_parent_fallback(self) -> None:
        storage = section("local STORAGE_FOLDER", "local function buildSnapshot()")
        self.assertIn('local STORAGE_FOLDER = "ACProbeV7"', storage)
        self.assertIn('STORAGE_FOLDER .. "/" .. tostring(game.PlaceId) .. ".json"', storage)
        self.assertIn('"ACProbe_" .. tostring(game.PlaceId) .. ".json"', storage)
        gui = section('local screenGui = Instance.new("ScreenGui")', 'local main = Instance.new("Frame")')
        self.assertIn('if type(gethui) == "function" then', gui)
        self.assertIn("local hui = safe(gethui)", gui)
        self.assertIn('if typeof(hui) == "Instance" then parent = hui end', gui)
        self.assertIn('if not parent then parent = game:GetService("CoreGui") end', gui)
        self.assertIn('if not parent then error("no GUI parent available") end', gui)
        self.assertIn('local playerGui = player:FindFirstChildOfClass("PlayerGui")', gui)
        self.assertIn('pcall(warn, "Anticheat Probe: no GUI parent available (gethui, CoreGui, and PlayerGui all failed)")', gui)
        self.assertIn("return\n    end\nend", gui)

    def test_close_marks_session_closed_after_detach(self) -> None:
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertIn('currentSession.endReason = "closed"', close)
        self.assertIn("currentSession.ended = os.time()", close)
        self.assertLess(close.index("local detached = stopLive()"), close.index("if not detached then"))
        self.assertLess(close.index("if not detached then"), close.index('currentSession.endReason = "closed"'))
        self.assertLess(close.index('currentSession.endReason = "closed"'), close.rindex("saveNow()"))

    def test_close_failure_message_has_no_retry_promise(self) -> None:
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertIn('local detachMsg = "Could not detach the observer safely. Close anyway and reload the client."', close)
        self.assertNotIn("Retry, or", close)

    def test_run_all_is_refused_while_a_probe_is_running(self) -> None:
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn('if AutoProbe.running then notify("Run All refused: a probe sequence is running"); return end', run_all)

    def test_finding_eviction_clears_session_index_and_text_is_bounded(self) -> None:
        self.assertIn("local MAX_FINDING_TEXT = 2048", SOURCE)
        push = section("local function push(", "local function mergeLoadedSessions(loaded)")
        self.assertIn("text = tostring(text):sub(1, MAX_FINDING_TEXT)", push)
        self.assertIn("extra.remoteName:sub(1, MAX_REMOTE_NAME)", push)
        self.assertIn("extra.scriptPath:sub(1, MAX_SCRIPT_PATH)", push)
        self.assertIn("e.count = math.min(MAX_FINDING_COUNT, (e.count or 0) + 1)", push)
        self.assertIn("local removedKey = findingKey(cat, removed)", push)
        self.assertIn("findingsIndex[removedKey] = nil", push)
        self.assertIn("currentSession.findingsByKey[removedKey] = nil", push)

    def test_snapshot_refreshes_totals_and_trims_old_session_details(self) -> None:
        header = section("local function copySessionHeader(s)", "local function buildSnapshot()")
        for field in (
            "id=s.id", "account=s.account", "userId=s.userId", "placeId=s.placeId", "started=s.started",
            "executor=s.executor", "executorVersion=s.executorVersion", "os=s.os", "compatScore=s.compatScore",
            "sUNC=s.sUNC", "findingCount=s.findingCount", "scanComplete=s.scanComplete",
            "endReason=s.endReason", "ended=s.ended", "kickMessage=s.kickMessage", "findingsByKey={}",
        ):
            self.assertIn(field, header)
        snapshot = section("local function buildSnapshot()", "local function saveNow()")
        self.assertIn("currentSession.compatScore = Compat.score", snapshot)
        self.assertIn("currentSession.findingCount = 0", snapshot)
        self.assertIn("if s ~= currentSession and s.scanComplete == true", snapshot)
        self.assertIn("histOut[#histOut+1] = copySessionHeader(s)", snapshot)
        self.assertIn("sessions=histOut, findings=fs, reputation=rep, baseline=base,", snapshot)
        save = section("local function saveNow()", "local function persistLoad()")
        self.assertNotIn("currentSession.findingCount", save)
        self.assertNotIn("currentSession.compatScore", save)
        self.assertIn("pcall(function() return HttpService:JSONEncode(buildSnapshot()) end)", save)

    def test_saved_string_list_rejects_empty_items(self) -> None:
        fn = section("local function savedStringList(", "local function appendUnique(")
        self.assertIn('if type(item) == "string" and #item > 0 and #item <= maxLength then out[#out+1] = item end', fn)

    def test_runtime_reputation_and_baseline_caps(self) -> None:
        rep = section("function Reputation.Set(key, class, reason)", "local function push(")
        self.assertIn("if not Reputation.entries[key] and countKeys(Reputation.entries) >= MAX_REPUTATION then", rep)
        self.assertIn("if oldestKey then Reputation.entries[oldestKey] = nil end", rep)
        self.assertIn("if not oldestAt or at < oldestAt then oldestKey, oldestAt = k, at end", rep)
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertIn("elseif countKeys(Baseline) < MAX_BASELINE then", detections)
        self.assertIn('notify("baseline limit reached; no change made")', detections)
        self.assertIn('addRow("Detections", "info", string.format("Baseline count: %d", countKeys(Baseline)))', detections)

    def test_profiler_remotes_and_hook_path_are_bounded(self) -> None:
        self.assertIn("local MAX_REMOTES = 128", SOURCE)
        self.assertIn("local MAX_OUTCOME_MONITORS = 16", SOURCE)
        helper = section("local function updateSuspiciousNames()", "local function recordCall(")
        self.assertIn("if Profiler.suspiciousVersion == findingsVersion then return end", helper)
        self.assertIn('if (e.level == "warn" or e.level == "fail") and type(e.remoteName) == "string" then', helper)
        self.assertIn("Profiler.suspiciousNames = names", helper)
        record = section("local function recordCall(", "local function callstackTrace()")
        self.assertIn("local bucket = Profiler.remoteKinds >= MAX_REMOTES", record)
        self.assertIn('local profileKey = bucket and "(other remotes)" or remoteName', record)
        self.assertIn("if not bucket then Profiler.remoteKinds = Profiler.remoteKinds + 1 end", record)
        self.assertIn("updateSuspiciousNames()", record)
        self.assertIn("if Profiler.suspiciousNames[remoteName] == true then", record)
        self.assertNotIn("for _, e in ipairs(findings.remotes", record)
        self.assertIn("Outcomes.startMonitor(remoteName)", record)
        self.assertNotIn("callTimes", SOURCE)
        self.assertNotIn("MAX_CALL_TIMES", SOURCE)
        self.assertNotIn("Profiler.states", SOURCE)
        self.assertNotIn("stateWindow", SOURCE)
        snap = section("local function snapState()", "local function argShape(")
        self.assertNotIn("table.insert", snap)
        self.assertNotIn("table.remove", snap)
        apply = section("local function applyFindingState(", "function Reputation.Set(")
        self.assertIn("findingsVersion = findingsVersion + 1", apply)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("findingsVersion = findingsVersion + 1", wipe)
        self.assertIn("Profiler.remoteKinds = 0", wipe)
        profiler = section("local Profiler = {", "local function getState()")
        self.assertIn("remoteKinds = 0", profiler)
        self.assertIn("suspiciousNames = {}, suspiciousVersion = -1", profiler)
        self.assertNotIn("callTimes", profiler)
        start = section("function Outcomes.startMonitor(remoteName)", "-- 9. Behavioral profiler")
        self.assertIn("if countKeys(Outcomes.active) >= MAX_OUTCOME_MONITORS then return end", start)

    def test_get_state_tolerates_getstate_errors_and_parts_are_shared(self) -> None:
        parts = section("local function getCharacterParts()", "local function getCharSnapshot()")
        self.assertIn('local hrp = char:FindFirstChild("HumanoidRootPart")', parts)
        self.assertIn('local hum = char:FindFirstChildOfClass("Humanoid")', parts)
        self.assertIn("return char, hrp, hum", parts)
        snap = section("local function getCharSnapshot()", "function Outcomes.startMonitor")
        self.assertIn("local char, hrp, hum = getCharacterParts()", snap)
        state = section("local function getState()", "local function diffState(")
        self.assertIn("local char, hrp, hum = getCharacterParts()", state)
        self.assertIn("pcall(function() return hum:GetState().Name end)", state)
        self.assertIn('state=(stateOk and type(stateName) == "string" and stateName) or "?"', state)
        auto = section("local function runAutoProbes()", "-- 15. Runner + Live + Buttons")
        self.assertIn("local char, _, hum = getCharacterParts()", auto)

    def test_hook_checks_refresh_when_rendered(self) -> None:
        stealth = section("local function renderStealth()", "local function renderTest()")
        self.assertTrue(stealth.startswith("local function renderStealth()\n    runStealth()\n"))
        self.assertLess(stealth.index("runStealth()"), stealth.index('addHeader("Hook Checks"'))

    def test_failure_reporting_helper_is_shared(self) -> None:
        helper = section("local function reportFailure(label, err, suffix)", "-- 14. AutoProbe")
        self.assertIn('titleLabel.Text = "  Anticheat Probe v7 — " .. label .. (suffix and ("; " .. suffix) or "")', helper)
        self.assertIn('pcall(warn, "Anticheat Probe " .. label .. ": " .. tostring(err))', helper)
        auto = section("local function runAutoProbes()", "-- 15. Runner + Live + Buttons")
        self.assertIn('reportFailure("probe display failed", finishErr, detachReport or failure)', auto)
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn('reportFailure("scan display failed", finishErr)', run_all)
        kickoff = section("-- 16. Kickoff", "")
        self.assertIn('reportFailure("startup failed", startupErr, "see executor error output")', kickoff)
        self.assertEqual(SOURCE.count("reportFailure("), 7)

    def test_shared_key_and_count_helpers_replace_duplicate_logic(self) -> None:
        self.assertIn("local function countKeys(t)", SOURCE)
        score = section("local function scoreAll()", "local function threatBand(s)")
        self.assertIn("if not Baseline[findingKey(cat, f)] then\n                local w = f.weight or 0\n                if w > 0 then t = t + w end", score)
        overview = section("local function renderOverview()", "local function renderComparison()")
        self.assertIn("if not Baseline[findingKey(cat, f)] then\n                local fw = f.weight or 0\n                if fw > 0 then w = w + fw end", overview)
        recs = section("local function generateRecommendations()", "-- 12. Local scan probes (read-only)")
        self.assertIn("not Baseline[findingKey(cat, e)]", recs)
        live = section("local function renderLive()", "local function renderStealth()")
        self.assertIn("local shapeCount = countKeys(p.shapes)", live)
        self.assertIn("if not Baseline[findingKey(cat, f)] then\n                local fw = f.weight or 0\n                if fw > 0 then w = w + fw end", overview)
        push_section = section("local function push(", "local function saveNow()")
        self.assertIn('local key = cat .. "|" .. text', push_section)
        findings_section = section("local function mergeLoadedFindings(loaded)", "local function mergeLoadedPrefs(loaded)")
        self.assertIn('local key = cat .. "|" .. e.text', findings_section)
        self.assertEqual(SOURCE.count('cat .. "|" ..'), 4)

    def test_empty_state_messages_state_facts_not_predictions(self) -> None:
        self.assertIn('addRow("Recs", "info", "No recommendations yet — recommendations come from scan results, outcomes, and local hook checks")', SOURCE)
        self.assertIn('addRow("Fingerprint", "skip", "No fingerprint matches yet")', SOURCE)
        self.assertNotIn("will populate", SOURCE)


    def test_cap_constants_are_defined_once_and_shared(self) -> None:
        for decl in (
            "local SCHEMA = 8", "local LEGACY_SCHEMA = 7", "local MAX_SESSIONS = 60",
            "local MAX_REPUTATION = 2000", "local MAX_BASELINE = 2000",
            "local MAX_OUTCOME_MONITORS = 16",
            "local MAX_FINDING_TEXT = 2048", "local MAX_FINDINGS_PER_CATEGORY = 500",
            "local MAX_FINDING_COUNT = 1000000", "local MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024",
            "local MAX_REMOTE_NAME = 255", "local MAX_SCRIPT_PATH = 1024",
            "local MAX_KEY_LENGTH = 4096", "local MAX_WEIGHT = 10000",
            "local MAX_REASON_TEXT = 500", "local MAX_KICK_TEXT = 500",
            "local MAX_SESSION_ID = 128", "local MAX_ACCOUNT_TEXT = 64",
            "local MAX_EXECUTOR_TEXT = 100", "local MAX_SUNC_TEXT = 32",
            "local MAX_OUTCOME_CONSEQUENCES = 16", "local MAX_OUTCOME_TEXT = 300",
            "local MAX_TIMESTAMP = 4102444800",
            "local MAX_FINDING_INDEX = MAX_FINDINGS_PER_CATEGORY * #CATEGORIES",
        ):
            self.assertEqual(SOURCE.count(decl), 1, decl)
        push = section("local function push(", "local function mergeLoadedSessions(loaded)")
        persist = section("local function persistLoad()", "local function persistDelete()")
        merge = section("local function mergeLoadedSessions(loaded)", "local function mergeLoaded(loaded)")
        for text in (push, persist, merge):
            for literal in ("255", "1024", "4096", "1000000", "10000", "4102444800", "2 * 1024 * 1024"):
                self.assertNotIn(literal, text, literal)
        self.assertIn("math.max(1, #list - (MAX_FINDINGS_PER_CATEGORY - 1))", merge)
        self.assertIn("#findings[cat] < MAX_FINDINGS_PER_CATEGORY", merge)
        self.assertIn("savedStringList(outcome.consequences, MAX_OUTCOME_CONSEQUENCES, MAX_OUTCOME_TEXT)", merge)

    def test_header_only_sessions_are_marked_and_not_compared(self) -> None:
        header = section("local function copySessionHeader(s)", "local function buildSnapshot()")
        self.assertIn("detailsOmitted=true", header)
        sessions = section("local function mergeLoadedSessions(loaded)", "local function mergeLoadedFindings(loaded)")
        self.assertIn("detailsOmitted=s.detailsOmitted == true", sessions)
        self.assertIn("if copied >= MAX_FINDING_INDEX then break end", sessions)
        comparison = section("local function renderComparison()", "local function renderOutcomes()")
        self.assertIn("session.detailsOmitted ~= true", comparison)

    def test_failed_saves_name_what_failed(self) -> None:
        save = section("local function saveNow()", "local function persistLoad()")
        self.assertIn('return false, "snapshot encode failed: " .. tostring(enc)', save)
        self.assertIn('return false, "snapshot encode returned no text"', save)
        self.assertIn('return false, "saved file write failed: " .. tostring(writeErr)', save)
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn('reportFailure("save failed", saveErr)', run_all)
        auto = section("local function runAutoProbes()", "-- 15. Runner + Live + Buttons")
        self.assertIn('reportFailure("probe save failed", saveErr, detachReport or failure)', auto)
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertIn("local saved, saveErr = saveNow()", detections)
        self.assertIn('if not saved then reportFailure("detections save failed", saveErr) end', detections)
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertIn("closeWithoutSaveAvailable", close)
        self.assertIn('notify("close save failed: " .. tostring(saveErr) .. ". Observer detached. Click Close again to close without saving.")', close)
        self.assertIn('if not saved then detachMsg = detachMsg .. " Snapshot save failed: " .. tostring(saveErr) .. "." end', close)

    def test_refused_actions_and_failures_are_named_in_the_title(self) -> None:
        notify = section("local function notify(text)", "local function reportFailure(label, err, suffix)")
        self.assertIn('titleLabel.Text = "  Anticheat Probe v7 — " .. text', notify)
        self.assertLess(SOURCE.index("local function notify(text)"), SOURCE.index("local function renderDetections()"))
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn('notify("Run All refused: a probe sequence is running")', run_all)
        self.assertIn('notify("Run All refused: a scan is already running")', run_all)
        self.assertIn('notify("Run All refused: startup checks are still running")', run_all)
        probe_btn = section("probeBtn.MouseButton1Click:Connect(function()", "liveBtn.MouseButton1Click:Connect(function()")
        self.assertIn('notify("Probe refused: " .. reason)', probe_btn)
        live = section("local function startLive()", "runBtn.MouseButton1Click")
        self.assertIn('notify("Live refused: the observer is not detached safely; reload the client")', live)
        self.assertIn('notify("Live refused: observer could not be installed and relocked safely; reload the client")', live)
        self.assertIn('notify("Live refused: observer hook unavailable in this executor")', live)
        live_btn = section("liveBtn.MouseButton1Click:Connect(function()", "exportBtn.MouseButton1Click:Connect(function()")
        self.assertIn('notify("Live pause failed: observer could not be detached; reload the client")', live_btn)
        export = section("exportBtn.MouseButton1Click:Connect(function()", "local wipeArmedUntil")
        self.assertIn('notify("JSON refused: clipboard unavailable in this executor")', export)
        self.assertIn('notify("JSON failed: snapshot build failed: " .. tostring(payload))', export)
        self.assertIn('notify("JSON failed: encode failed: " .. tostring(json))', export)
        self.assertIn('notify("JSON failed: clipboard copy failed: " .. tostring(copyErr))', export)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn('notify("Wipe refused: a scan or probe is running")', wipe)
        self.assertIn('issues[#issues+1] = "saved file not deleted: " .. tostring(deleteErr or "unknown reason")', wipe)

    def test_failed_probe_cleanup_is_shown_in_the_title(self) -> None:
        auto = section("local function runAutoProbes()", "-- 15. Runner + Live + Buttons")
        self.assertIn('if r.level == "fail" then failure = r.name .. " — " .. tostring(r.msg or "failed"); break end', auto)
        self.assertIn('notify("probe failure: " .. failure .. (detachReport and ("; " .. detachReport) or ""))', auto)
        probes = section("local function probeOne(", "local function runPropertyProbe(")
        self.assertIn('level, message = "fail", "cleanup failed: " .. tostring(cleanupDetail or "unknown error")', probes)

    def test_load_failures_name_the_reason(self) -> None:
        persist = section("local function persistLoad()", "local function persistDelete()")
        for reason in ('"saved file is not valid JSON"', '"saved file is empty"', '"saved file is for a different place"'):
            self.assertIn("return nil, " + reason, persist)
        self.assertIn('return nil, "unsupported snapshot schema " .. tostring(data.schema)', persist)
        self.assertIn('return nil, "saved file is larger than " .. MAX_SNAPSHOT_BYTES .. " bytes"', persist)
        self.assertIn('return nil, "could not check saved file"', persist)
        self.assertIn('return nil, "could not read saved file: " .. tostring(content)', persist)
        self.assertIn('return nil, "file check unavailable"', persist)
        overview = section("local function renderOverview()", "local function renderComparison()")
        self.assertIn('if loadNotice then addRow("Overview", "warn", "Saved snapshot not loaded: " .. loadNotice) end', overview)
        kickoff = section("-- 16. Kickoff", "")
        self.assertIn("local loaded, loadErr = persistLoad()", kickoff)
        self.assertIn("loadNotice = loadErr", kickoff)

    def test_controls_text_matches_readme_flow(self) -> None:
        recs = section("local function renderRecommendations()", "local function renderOverview()")
        labels = ["Run All — ", "Probe — ", "Live: Off / On / Paused — ", "JSON — ", "Wipe — ", "Close — "]
        positions = [recs.index(label) for label in labels]
        self.assertEqual(positions, sorted(positions))
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        controls = readme[readme.index("### First run and controls"):readme.index("## Data and privacy")]
        headings = ("**Run All**", "**Probe**", "**Live: Off**", "**JSON**", "**Wipe**", "**Close**")
        heading_positions = [controls.index(h) for h in headings]
        self.assertEqual(heading_positions, sorted(heading_positions))
        for phrase in ("Confirm probe", "Confirm wipe", "Live: Paused", "Detach failed", "Hook unavailable", "Close anyway"):
            self.assertIn(phrase, controls)
            self.assertIn(phrase, SOURCE)
        self.assertNotIn("Confirm?", controls)
        self.assertNotIn("Sure?", controls)


    def test_section_map_matches_boxed_markers_in_order(self) -> None:
        header = SOURCE[:SOURCE.index("local MAX_FINDINGS_PER_CATEGORY")]
        map_entries = re.findall(r"^--\s+(\d+)\)\s+(.+)$", header, re.M)
        self.assertEqual([n for n, _ in map_entries], [str(i) for i in range(1, 17)])
        markers = re.findall(r"^-- =+\n-- (\d+)\. (.+)\n-- =+$", SOURCE, re.M)
        self.assertEqual(len(markers), 16, [m[0] for m in markers])
        self.assertEqual([n for n, _ in markers], [str(i) for i in range(1, 17)])
        for (map_num, map_text), (mark_num, mark_title) in zip(map_entries, markers):
            self.assertEqual(map_num, mark_num)
            self.assertTrue(map_text.split(" — ")[0].strip() in mark_title, (map_text, mark_title))
        self.assertEqual(SOURCE.count("-- ============================================================"), 32)

    def test_crashed_probes_use_declared_categories(self) -> None:
        known = {"environment", "hooks", "remotes", "scripts", "character", "attributes", "connections", "tags"}
        self.assertIn('local CATEGORIES = {"environment","hooks","remotes","scripts","character","attributes","connections","tags"}', SOURCE)
        literal_cats = set(re.findall(r'push\("([a-z]+)"', SOURCE))
        self.assertTrue(literal_cats <= known, literal_cats - known)
        probes = section("local probes = {", "local function runAll()")
        self.assertIn('{"behavioral", probe_behavioral, "remotes"}', probes)
        for name in ("hooks", "remotes", "scripts", "character", "attributes", "tags", "connections"):
            self.assertIn('{"%s", probe_%s, "%s"}' % (name, name, name), probes)
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertIn("for _, cat in ipairs(CATEGORIES) do", detections)
        self.assertNotIn("local cats =", detections)
        self.assertIn("for _, cat in ipairs(CATEGORIES) do", section("local function buildSnapshot()", "local function saveNow()"))
        self.assertIn("for _, c in ipairs(CATEGORIES) do", section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending"))

    def test_architecture_counts_warn_connections_and_kick_outcome_is_reachable(self) -> None:
        arch = section("local function classifyArch()", "local Recommendations = {items = {}}")
        self.assertIn('if e.level == "warn" or e.level == "fail" then conns = conns + 1 end', arch)
        self.assertNotIn('if e.level == "fail" then conns = conns + 1 end', arch)
        self.assertIn('conns .. " high-connection signal(s)"', arch)
        recs = section("local function generateRecommendations()", "-- 12. Local scan probes")
        self.assertIn('local kickOutcome = currentSession.endReason == "kicked"', recs)
        self.assertIn('if c:find("kick") then kickOutcome = true end', recs)
        self.assertIn('table.insert(Recommendations.items, {priority="fail", text="Kick observed. Its cause and any server-side action require separate evidence."})', recs)
        hook = section("local function installProfilerHook()", "local function detachProfilerHook()")
        self.assertIn('currentSession.endReason = "kicked"', hook)

    def test_outcome_watch_list_matches_monitored_changes(self) -> None:
        render = section("local function renderOutcomes()", "local renderAll")
        self.assertIn("Recorded changes: position >15 studs, WalkSpeed, JumpPower, HipHeight, health drop, tool removal, PlayerGui count, character removed.", render)
        self.assertNotIn("Watch for:", render)
        self.assertNotIn("teleport-back", render)
        self.assertIn('c:find("HipHeight")', render)
        monitor = section("function Outcomes.startMonitor", "-- 9. Behavioral profiler")
        for marker in (
            '"teleported %.1f studs"', '"WalkSpeed %s→%s"', '"JumpPower %s→%s"',
            '"HipHeight %s→%s"', '"health dropped"', '"tool removed"',
            '"PlayerGui %d→%d"', '"character removed"',
        ):
            self.assertIn(marker, monitor)
        self.assertNotIn('"kick', monitor)

    def test_executor_primitives_are_type_checked(self) -> None:
        prim = section("local getrawmt", "-- 2. Executor identity")
        self.assertIn('type(getrawmetatable) == "function" and getrawmetatable', prim)
        self.assertIn('type(debug.getmetatable) == "function" and debug.getmetatable', prim)
        self.assertIn('type(newcclosure) == "function" and newcclosure or function(f) return f end', prim)
        self.assertIn('type(setclipboard) == "function" and setclipboard', prim)
        self.assertIn('type(toclipboard) == "function" and toclipboard', prim)
        self.assertIn('type(syn.write_clipboard) == "function" and syn.write_clipboard', prim)
        self.assertIn('type(getnamecallmethod) == "function"', prim)
        self.assertIn('type(decompile) == "function" and decompile', prim)
        self.assertIn('type(syn.decompile) == "function" and syn.decompile', prim)
        head = section("local function safe(", "-- 1. Primitives")
        self.assertIn('local globalEnv = type(getgenv) == "function" and safe(getgenv) or nil', head)
        self.assertIn('if type(globalEnv) ~= "table" then globalEnv = nil end', head)
        sunc = section("local function runSUNC()", "-- 5. Candidate fingerprints")
        self.assertIn('local env = type(getfenv) == "function" and safe(getfenv) or nil', sunc)

    def test_api_fallbacks_report_missing_apis(self) -> None:
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn('if type(getgenv) ~= "function" then return false, "missing" end', compat)
        self.assertIn('if type(getrawmt) ~= "function" or type(setreadonly) ~= "function" then return false, "missing" end', compat)
        self.assertIn('{"setclipboard", "io", 1, function() return type(setclipboard) == "function", "available" end}', compat)
        self.assertIn('if type(isfile) ~= "function" then return false, "isfile unavailable; safe file test skipped" end', compat)
        sunc = section("local function runSUNC()", "-- 5. Candidate fingerprints")
        self.assertIn('"getcustomasset"', sunc)
        self.assertEqual(SOURCE.count("getcustomasset"), 1)
        self.assertIn('"getcustomasset"', SOURCE)
        delete = section("local function persistDelete()", "local function isFiniteNumber")
        self.assertIn('if type(delfile) ~= "function" or type(isfile) ~= "function" then return false, "file deletion unavailable" end', delete)
        export = section("exportBtn.MouseButton1Click:Connect(function()", "local wipeArmedUntil")
        self.assertIn('if not features.setclipboard then', export)
        self.assertIn('notify("JSON refused: clipboard unavailable in this executor")', export)
        live = section("local function startLive()", "runBtn.MouseButton1Click")
        self.assertIn('if not Profiler.installed then', live)
        self.assertIn('notify("Live refused: observer hook unavailable in this executor")', live)
        self.assertIn('if not features.getrawmetatable or not features.setreadonly or not hasNamecallMethod then return false, "unavailable" end', SOURCE)
        fingerprint = section("local function fingerprintEvidence()", "local function scoreFingerprint(")
        self.assertIn('if type(globalEnv) == "table" then', fingerprint)
        self.assertNotIn("getgenv", fingerprint)
        self.assertIn('push("hooks", "skip", 0, "Skipped: compat failed")', SOURCE)

    def test_render_live_and_connections_report_remainders(self) -> None:
        live = section("local function renderLive()", "local function renderStealth()")
        self.assertIn('if #sorted > 20 then', live)
        self.assertIn('addRow("Live", "info", string.format("  … and %d more profiles not shown", #sorted - 20))', live)
        self.assertEqual(live.count("for i = 1, math.min(20, #sorted) do"), 1)
        conns = section("local function probe_connections()", "local function probe_behavioral()")
        self.assertIn('if #targets == 0 then push("connections", "skip", 0, "No character signals to inspect") end', conns)
        self.assertLess(conns.index("for _, t in ipairs(targets) do"), conns.index("if #targets == 0 then"))

    def test_stealth_has_no_unused_fields(self) -> None:
        self.assertNotIn("Stealth.findings", SOURCE)
        self.assertNotIn("Stealth.detectable", SOURCE)
        self.assertIn("local Stealth = {tests = {}, score = 0, total = 0}", SOURCE)


    def test_score_is_bounded_and_ignores_non_flag_states(self) -> None:
        apply = section("local function applyFindingState(", "function Reputation.Set(")
        self.assertIn("weight = math.max(0, math.min(MAX_WEIGHT, weight))", apply)
        self.assertIn('if level == "ok" or level == "skip" then weight = 0 end', apply)
        self.assertIn('if class == "confirmed_ac" then\n        weight, level = math.max(weight, 20), "fail"', apply)
        self.assertIn("if Baseline[key] then weight = 0 end", apply)
        self.assertIn("findingsVersion = findingsVersion + 1", apply)
        score = section("local function scoreAll()", "local function threatBand(s)")
        self.assertIn("if not Baseline[findingKey(cat, f)] then", score)
        self.assertIn("if w > 0 then t = t + w end", score)
        self.assertIn("return math.max(0, math.min(100, t))", score)
        self.assertNotIn("t = t + (f.weight or 0)", score)
        bands = section("local function threatBand(s)", "local function renderRecommendations()")
        self.assertIn('if s < 15 then return "No scored signals"', bands)
        overview = section("local function renderOverview()", "local function renderComparison()")
        self.assertIn('threatLabel.Text = string.format("  Signal score: %d / 100  —  %s", score, band)', overview)
        self.assertIn("if not Baseline[findingKey(cat, f)] then\n                local fw = f.weight or 0\n                if fw > 0 then w = w + fw end\n                if f.level == \"warn\" or f.level == \"fail\" then bad = bad + 1 end", overview)
        self.assertIn('threatLabel.Text = "  Signal score: --"', SOURCE)
        self.assertNotIn("Threat:", SOURCE)
        push = section("local function push(", "local STORAGE_FOLDER")
        self.assertIn('if observedLevel == "warn" or observedLevel == "fail" then', push)
        self.assertIn("local raw = findings[cat][i].rawLevel", push)
        self.assertIn('if raw == "ok" or raw == "info" or raw == "skip" then removeAt = i; break end', push)
        self.assertIn("local removed = table.remove(findings[cat], removeAt)", push)
        self.assertIn("if #e.sessions < MAX_SESSIONS and not table.find(e.sessions, sessionId) then table.insert(e.sessions, sessionId) end", push)
        self.assertIn("if #e.accounts < MAX_SESSIONS and not table.find(e.accounts, currentSession.account) then table.insert(e.accounts, currentSession.account) end", push)

    def test_fingerprint_evidence_is_flagged_and_matches_the_right_field(self) -> None:
        ev = section("local function joinEvidence(list)", "local function scoreFingerprint(")
        self.assertIn('if e.level == "warn" or e.level == "fail" then', ev)
        self.assertIn('if not Baseline[key] and Reputation.Get(key) ~= "confirmed_benign" then', ev)
        self.assertIn('local name = type(e.remoteName) == "string" and e.remoteName or (e.text:match("^\'([^\']*)\'") or "")', ev)
        self.assertIn('if srcKw then\n                    sources[#sources+1] = srcKw:lower()\n                else', ev)
        self.assertIn('local prefix = e.text:match("^(.-) at ") or e.text', ev)
        self.assertIn('if type(globalEnv) == "table" then', ev)
        self.assertNotIn("getgenv", ev)
        self.assertIn("remote = joinEvidence(remotes)", ev)
        self.assertIn("source = joinEvidence(sources)", ev)
        score = section("local function scoreFingerprint(fp, ev)", "local function classifyFingerprint()")
        self.assertIn("local hay = ev and ev[m.kind]", score)
        self.assertIn('if type(hay) == "string" and m.kw ~= "" and hay:find(m.kw, 1, true) then', score)
        self.assertNotIn("findings.remotes", score)
        self.assertNotIn("findings.scripts", score)
        self.assertNotIn("globalEnv", score)

    def test_fingerprint_markers_match_scanner_keywords(self) -> None:
        sig_src = section("local SIG = {", "local function anyMatch(")
        sig = {}
        for name in ("remote", "script", "source"):
            match = re.search(r"\n    " + name + r" = \{([^}]*)\}", sig_src)
            self.assertIsNotNone(match, name)
            sig[name] = re.findall(r'"([^"]+)"', match.group(1))
        db = section("local FingerprintDB = {", "local findings, findingsIndex")
        markers = re.findall(r'\{kind="(remote|script|source|global)", kw="([^"]+)"\}', db)
        self.assertGreaterEqual(len(markers), 30)
        for kind, kw in markers:
            if kind == "global":
                continue
            self.assertTrue(any(kw in s or s in kw for s in sig[kind]), (kind, kw))
            if kind == "source":
                self.assertTrue(any(kw in s for s in sig["source"]), ("source marker must be a recorded source keyword", kw))
        for kw in ("adonis", "exploiter", "umg_", "aa_", "walkspeedcheck"):
            self.assertIn(kw, sig["remote"])
        for kw in ("adonis", "umg_", "aa_", "sirhurt"):
            self.assertIn(kw, sig["script"])
        for kw in ("memoryintegrity", "getgc", "getloadedmodules", "sirhurt", "injectdetect"):
            self.assertIn(kw, sig["source"])
        self.assertNotIn('{kind="remote", kw="check"}', db)
        self.assertIn('{name="Generic Luau AC (movement)"', db)
        self.assertIn('{kind="remote", kw="speedcheck"}', db)
        self.assertIn('{kind="source", kw="jumpcheck"}', db)
        self.assertIn('{name="Custom remote validator"', db)

    def test_recommendations_make_no_safety_or_evasion_claims(self) -> None:
        recs = section("local function generateRecommendations()", "-- 12. Local scan probes (read-only)")
        render = section("local function renderRecommendations()", "local function renderOverview()")
        for text in (recs, render):
            code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
            low = code.lower()
            for banned in ("safe", "undetect", "ban-proof", "banproof", "ban proof", "bypass", "evade", "conceal", "avoid detection", "not detected"):
                self.assertNotIn(banned, low, banned)
        self.assertIn("Shift-click a Detection row to mark it baseline; baseline findings stay visible but add no score.", recs)
        self.assertNotIn("cosmetic", SOURCE)
        self.assertIn("not assurance about detection", render)
        self.assertIn("local results are heuristics, not assurance about detection", SOURCE)
        self.assertIn("coverage is not proof of identity", SOURCE)

    def test_round_trip_clamps_and_size_guard_match_loader(self) -> None:
        head = section("local sessionId = tostring(os.time())", "local shutdownRequested = false")
        self.assertIn('account=(tostring(player.Name or "?")):sub(1, MAX_ACCOUNT_TEXT)', head)
        self.assertIn('executor=(tostring(Executor.name or "Unknown")):sub(1, MAX_EXECUTOR_TEXT)', head)
        self.assertIn('executorVersion=(tostring(Executor.version or "?")):sub(1, MAX_EXECUTOR_TEXT)', head)
        self.assertIn('os=(tostring(Executor.os or "unknown")):sub(1, MAX_EXECUTOR_TEXT)', head)
        self.assertIn('sUNC=(sUNC.count .. "/" .. sUNC.total):sub(1, MAX_SUNC_TEXT)', head)
        rep = section("function Reputation.Set(key, class, reason)", "local function push(")
        self.assertIn('reason=type(reason) == "string" and reason:sub(1, MAX_REASON_TEXT) or ""', rep)
        hook = section("local function installProfilerHook()", "local function detachProfilerHook()")
        self.assertIn('currentSession.kickMessage = tostring(args[1] or ""):sub(1, MAX_KICK_TEXT)', hook)
        sessions = section("local function mergeLoadedSessions(loaded)", "local function mergeLoadedFindings(loaded)")
        self.assertIn("ended=savedNumber(s.ended, nil, 0, MAX_TIMESTAMP)", sessions)
        self.assertIn('kickMessage=type(s.kickMessage) == "string" and s.kickMessage:sub(1, MAX_KICK_TEXT) or nil', sessions)
        save = section("local function saveNow()", "local function persistLoad()")
        self.assertIn('return false, "snapshot too large (" .. #enc .. " bytes; limit " .. MAX_SNAPSHOT_BYTES .. ")"', save)
        self.assertLess(save.index("#enc > MAX_SNAPSHOT_BYTES"), save.index("pcall(writefile"))
        snapshot = section("local function buildSnapshot()", "local function saveNow()")
        for field in ("key=e.key or (cat .. \"|\" .. e.text)", "level=e.level", "weight=e.weight", "rawLevel=e.rawLevel", "rawWeight=e.rawWeight", "text=e.text", "firstSeen=e.firstSeen", "lastSeen=e.lastSeen", "count=e.count", "sessions=e.sessions", "accounts=e.accounts", "remoteName=e.remoteName", "scriptPath=e.scriptPath"):
            self.assertIn(field, snapshot)
        findings_merge = section("local function mergeLoadedFindings(loaded)", "local function mergeLoadedPrefs(loaded)")
        for token in ("e.rawLevel", "e.rawWeight", "e.weight", "e.count", "e.firstSeen", "e.lastSeen", "e.sessions", "e.accounts", "e.remoteName", "e.scriptPath"):
            self.assertIn(token, findings_merge)
        outcomes = section("function Outcomes.serialise()", "local function getCharacterParts()")
        self.assertIn("remote = e.remote, at = e.at", outcomes)
        self.assertIn("consequences = e.consequences", outcomes)
        outcomes_merge = section("local function mergeLoadedOutcomes(loaded)", "local function mergeLoaded(loaded)")
        for token in ("outcome.remote", "outcome.at", "outcome.consequences"):
            self.assertIn(token, outcomes_merge)
        prefs_merge = section("local function mergeLoadedPrefs(loaded)", "local function mergeLoadedOutcomes(loaded)")
        for token in ("value.class", "value.reason", "value.setAt", "loaded.baseline"):
            self.assertIn(token, prefs_merge)

    def test_export_adds_report_fields_around_one_score_snapshot(self) -> None:
        export = section("exportBtn.MouseButton1Click:Connect(function()", "local wipeArmedUntil")
        self.assertIn("local snapOk, payload = pcall(buildSnapshot)", export)
        self.assertIn("local score = scoreAll()", export)
        self.assertEqual(export.count("scoreAll()"), 1)
        self.assertIn("payload.score = score", export)
        self.assertIn("payload.band = (threatBand(score))", export)
        for field in (
            "payload.sUNCStatus = {present=sUNC.present, missing=sUNC.missing, count=sUNC.count, total=sUNC.total}",
            "payload.fingerprintMatches = Fingerprint.matches",
            "payload.recommendations = Recommendations.items",
            "payload.compat = {score=Compat.score, passed=Compat.passed, failed=Compat.failed, results=Compat.results}",
            "payload.exportedAt = os.time()",
        ):
            self.assertIn(field, export)


    def test_live_state_list_matches_enforced_transitions(self) -> None:
        profiler = section("-- Live observer states:", "local function moveLiveState(")
        for state in ("off", "installing", "on", "pausing", "paused", "resuming", "detaching", "detach failed", "closed"):
            self.assertIn(state, profiler, state)
        moves = section("local LIVE_MOVES = {", "local function moveLiveState(")
        for line in (
            '["off"] = {installing=true, closed=true}',
            '["installing"] = {on=true, off=true, ["detach failed"]=true}',
            '["on"] = {pausing=true}',
            '["pausing"] = {detaching=true}',
            '["paused"] = {resuming=true, closed=true}',
            '["resuming"] = {on=true, paused=true, ["detach failed"]=true}',
            '["detaching"] = {paused=true, ["detach failed"]=true}',
            '["detach failed"] = {closed=true}',
            '["closed"] = {}',
        ):
            self.assertIn(line, moves)
        move = section("local function moveLiveState(", "local function getState()")
        self.assertIn("local allowed = LIVE_MOVES[Profiler.state]", move)
        self.assertIn("if not allowed or not allowed[nextState] then", move)
        self.assertIn('pcall(warn, "Anticheat Probe: refused Live state move "', move)
        self.assertIn("Profiler.state = nextState", move)
        init = section("local Profiler = {", "local LIVE_MOVES")
        self.assertIn('state = "off"', init)
        self.assertIn("hookBusy = false", init)
        self.assertIn("placeId = nil", init)
        for line in SOURCE.splitlines():
            if "moveLiveState(" in line and "local function" not in line and "refused Live state move" not in line:
                for target in re.findall(r'"([^"]+)"', line):
                    self.assertIn('["%s"]' % target, moves, target)
        live = section("local function startLive()", "stopLive = function()")
        self.assertIn('if Profiler.state ~= "off" and Profiler.state ~= "paused" then', live)
        self.assertIn('if not moveLiveState(fromPaused and "resuming" or "installing") then return false end', live)
        self.assertIn('Profiler.detachFailed = true\n            moveLiveState("detach failed")', live)
        self.assertIn('moveLiveState(fromPaused and "paused" or "off")', live)
        self.assertIn('if not moveLiveState("on") then\n        detachProfilerHook()\n        return false\n    end', live)
        stop = section("stopLive = function()", "local function handleObserverShutdown")
        self.assertIn('if not moveLiveState("pausing") then', stop)
        self.assertIn('elseif not moveLiveState("detaching") then', stop)
        self.assertLess(stop.index('moveLiveState("pausing")'), stop.index('moveLiveState("detaching")'))
        self.assertLess(stop.index('moveLiveState("detaching")'), stop.index("detached = detachProfilerHook()"))
        self.assertIn('if detached then\n                moveLiveState("paused")\n            else\n                Profiler.detachFailed = true\n                moveLiveState("detach failed")\n            end', stop)
        self.assertIn('elseif state == "off" or state == "paused" then\n        detached = true\n    else\n        detached = false', stop)

    def test_live_hook_wrapper_forwards_exactly_and_blocks_reentry(self) -> None:
        install = section("local function installProfilerHook()", "local function detachProfilerHook()")
        self.assertIn('if Profiler.installed or Profiler.hook ~= nil or Profiler.detachFailed then return false, "unavailable" end', install)
        self.assertIn('if Profiler.state ~= "installing" and Profiler.state ~= "resuming" then return false, "unavailable" end', install)
        self.assertIn("local old = mt.__namecall", install)
        self.assertIn('if type(old) ~= "function" then return false, "unavailable" end', install)
        hook_at = install.index("local hook = newcclosure(function(self, ...)")
        unlock_at = install.index("    local unlocked = pcall(setreadonly, mt, false)", hook_at)
        wrapper = install[hook_at:unlock_at]
        self.assertIn("if Profiler.active and not Profiler.hookBusy then", wrapper)
        self.assertIn("Profiler.hookBusy = true", wrapper)
        self.assertIn("local recorded = pcall(function()", wrapper)
        self.assertIn("Profiler.hookBusy = false", wrapper)
        self.assertIn("if not recorded then Profiler.errors = Profiler.errors + 1 end", wrapper)
        self.assertLess(wrapper.index("Profiler.hookBusy = true"), wrapper.index("local recorded = pcall(function()"))
        self.assertLess(wrapper.index("local recorded = pcall(function()"), wrapper.index("Profiler.hookBusy = false"))
        self.assertLess(wrapper.index("Profiler.hookBusy = false"), wrapper.index("if not recorded then"))
        self.assertLess(wrapper.index("if not recorded then"), wrapper.index("return old(self, ...)"))
        self.assertEqual(wrapper.count("return old(self, ...)"), 1)
        wrapper_code = "\n".join(line for line in wrapper.splitlines() if not line.lstrip().startswith("--"))
        self.assertEqual(wrapper_code.count("return"), 1)
        self.assertNotIn("pcall(old", wrapper)
        self.assertEqual(wrapper.count("getnamecallmethod()"), 1)
        self.assertLess(install.index("local hook = newcclosure"), install.index("local unlocked = pcall(setreadonly, mt, false)"))
        self.assertLess(install.index("local unlocked = pcall(setreadonly, mt, false)"), install.index("local assigned = pcall(function() mt.__namecall = hook end)"))
        self.assertLess(install.index("local assigned = pcall(function() mt.__namecall = hook end)"), install.index("local relocked = pcall(setreadonly, mt, true)"))
        self.assertIn('if not assigned then\n        if not relocked then return false, "detach failed" end\n        return false, "unavailable"\n    end', install)
        self.assertIn("Profiler.hook, Profiler.original = hook, old", install)
        self.assertLess(install.index("if not assigned then"), install.index("Profiler.hook, Profiler.original = hook, old"))
        self.assertIn('return true, "on"', install)
        detach = section("local function detachProfilerHook()", "local function onLiveCharacterChanged()")
        self.assertIn("Profiler.active = false", detach)
        self.assertIn("Profiler.hookBusy = false", detach)
        self.assertIn('if not ok or not mt or mt.__namecall ~= Profiler.hook then\n        Profiler.detachFailed = true\n        return false\n    end', detach)
        self.assertIn("local restored = pcall(function() mt.__namecall = Profiler.original end)", detach)
        self.assertIn("Profiler.installed, Profiler.hook, Profiler.original = false, nil, nil", detach)
        self.assertIn("Profiler.detachFailed = not relocked", detach)
        self.assertNotIn("mt.__namecall = hook", detach)

    def test_live_exits_cover_close_wipe_gui_game_and_respawn(self) -> None:
        char = section("local function onLiveCharacterChanged()", "pcall(function() player.CharacterAdded")
        self.assertIn("Profiler.lastState = nil", char)
        self.assertIn("Outcomes.generation = Outcomes.generation + 1", char)
        self.assertIn("Outcomes.active = {}", char)
        self.assertNotIn("Profiler.active = false", char)
        self.assertNotIn("detachProfilerHook", char)
        self.assertIn('pcall(function() player.CharacterAdded:Connect(onLiveCharacterChanged) end)', SOURCE)
        self.assertIn('pcall(function() player.CharacterRemoving:Connect(onLiveCharacterChanged) end)', SOURCE)
        live = section("local function startLive()", "stopLive = function()")
        self.assertIn("local placeOk, placeNow = pcall(function() return game.PlaceId end)", live)
        self.assertIn("if placeOk and placeNow ~= Profiler.placeId then", live)
        place_block = live[live.index("if placeOk and placeNow ~= Profiler.placeId then"):live.index("snapState()\n            if not pcall(renderAll)")]
        self.assertIn("if not stopLive() then", place_block)
        self.assertIn('notify("Live paused: place changed and observer could not be detached; reload the client")', place_block)
        self.assertIn('notify("Live paused: place changed; observer detached")', place_block)
        self.assertIn("if not pcall(renderAll) then Profiler.renderErrors = Profiler.renderErrors + 1 end", place_block)
        shutdown = section("local function handleObserverShutdown(reason)", "runBtn.MouseButton1Click:Connect(runAll)")
        self.assertIn("if viewportConn then", shutdown)
        self.assertIn('if state == "on" then\n        if not stopLive() then', shutdown)
        self.assertIn('pcall(warn, "Anticheat Probe: observer could not be detached after " .. reason .. "; reload the client")', shutdown)
        self.assertIn('if state == "detach failed" then', shutdown)
        self.assertIn('pcall(warn, "Anticheat Probe: GUI ended while observer detach failed after " .. reason .. "; reload the client")', shutdown)
        self.assertIn('if state == "off" or state == "paused" then\n        if moveLiveState("closed") then clearLoadedGuard() end', shutdown)
        self.assertIn('elseif state == "on" or state == "installing" or state == "resuming" or state == "pausing" or state == "detaching" then', shutdown)
        self.assertIn('pcall(warn, "Anticheat Probe: GUI ended during Live state " .. state .. "; reload the client")', shutdown)
        self.assertIn('pcall(function() screenGui.Destroying:Connect(function() handleObserverShutdown("GUI destroy") end) end)', shutdown)
        self.assertIn('pcall(function() game.Destroying:Connect(function() handleObserverShutdown("game unload") end) end)', shutdown)
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertEqual(close.count('moveLiveState("closed")'), 3)
        self.assertIn('moveLiveState("closed")\n        screenGui:Destroy()', close)
        self.assertIn('clearLoadedGuard()\n        moveLiveState("closed")\n        screenGui:Destroy()', close)
        self.assertIn('if closeAnywayAvailable then', close)
        anyway = close[close.index("if closeAnywayAvailable then"):close.index("if closeWithoutSaveAvailable then")]
        self.assertNotIn("clearLoadedGuard", anyway)
        kickoff = section("-- 16. Kickoff", "")
        self.assertIn('if stopLive() then\n            clearLoadedGuard()\n            moveLiveState("closed")\n            screenGui:Destroy()', kickoff)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("if liveOn or Profiler.installed or Profiler.detachFailed then hookDetached = stopLive() end", wipe)
        self.assertIn('issues[#issues+1] = "observer could not be detached; reload the client"', wipe)
        install = section("local function installProfilerHook()", "local function detachProfilerHook()")
        wrapper = install[install.index("local hook = newcclosure"):install.index("local unlocked = pcall(setreadonly")]
        self.assertIn("if not recorded then Profiler.errors = Profiler.errors + 1 end", wrapper)
        self.assertLess(wrapper.index("if not recorded"), wrapper.index("return old(self, ...)"))

    def test_suspicious_remote_cache_cannot_go_stale_during_live(self) -> None:
        helper = section("local function updateSuspiciousNames()", "local function recordCall(")
        self.assertIn("if Profiler.suspiciousVersion == findingsVersion then return end", helper)
        self.assertIn("Profiler.suspiciousNames = names", helper)
        self.assertIn("Profiler.suspiciousVersion = findingsVersion", helper)
        record = section("local function recordCall(", "local function callstackTrace()")
        self.assertIn("updateSuspiciousNames()", record)
        self.assertLess(record.index("updateSuspiciousNames()"), record.index("if Profiler.suspiciousNames[remoteName] == true then"))
        self.assertNotIn("ipairs(findings.remotes", record)
        apply = section("local function applyFindingState(", "function Reputation.Set(")
        self.assertLess(apply.index("e.weight, e.level = weight, level"), apply.index("findingsVersion = findingsVersion + 1"))
        push = section("local function push(", "local STORAGE_FOLDER")
        self.assertIn("applyFindingState(e, key)\n    currentSession.findingsByKey[key]", push)
        self.assertLess(push.index("local removed = table.remove(findings[cat], removeAt)"), push.index("applyFindingState(e, key)"))
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("findingsVersion = findingsVersion + 1", wipe)
        self.assertIn("Profiler.suspiciousNames = {}; Profiler.suspiciousVersion = -1", wipe)
        merge = section("local function mergeLoaded(loaded)", "-- 8. Client-visible changes")
        self.assertIn("applyFindingState(entry, entry.key)", merge)
        rep = section("function Reputation.Set(key, class, reason)", "local function push(")
        self.assertIn("if finding then applyFindingState(finding, key) end", rep)
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertEqual(detections.count("applyFindingState(finding, key)"), 2)

    def test_gui_scales_to_small_viewport_and_wraps_long_text(self) -> None:
        gui = section("local GUI_WIDTH, GUI_HEIGHT = 940, 680", "local function makeTab(name)")
        self.assertIn('local mainScale = Instance.new("UIScale")', gui)
        self.assertIn("mainScale.Parent = main", gui)
        self.assertIn("main.AnchorPoint = Vector2.new(0.5, 0.5)", gui)
        self.assertIn("main.Position = UDim2.new(0.5, 0, 0.5, 0)", gui)
        self.assertIn("workspace.CurrentCamera.ViewportSize", gui)
        self.assertIn("math.min(1, (viewport.X - 16) / GUI_WIDTH, (viewport.Y - 16) / GUI_HEIGHT)", gui)
        self.assertIn("mainScale.Scale = math.max(0.3, scale)", gui)
        self.assertIn('workspace.CurrentCamera:GetPropertyChangedSignal("ViewportSize"):Connect(updateWindowScale)', gui)
        self.assertIn("titleBar.Size = UDim2.new(1, 0, 0, 72)", gui)
        self.assertIn("titleLabel.TextWrapped = true", gui)
        self.assertIn("titleLabel.TextYAlignment = Enum.TextYAlignment.Top", gui)
        self.assertNotIn("titleLabel.TextTruncate", gui)
        self.assertIn("titleLabel.Size = UDim2.new(1, -16, 0, 48)", gui)
        self.assertIn("titleLabel.Position = UDim2.new(0, 8, 0, 20)", gui)
        self.assertIn("headerInfo.TextTruncate = Enum.TextTruncate.AtEnd", gui)
        self.assertIn("headerInfo.Size = UDim2.new(1, -16, 0, 18)", gui)
        self.assertIn("summaryBar.Position = UDim2.new(0, 8, 0, 78)", gui)
        self.assertIn("tabBar.Position = UDim2.new(0, 8, 0, 140)", gui)
        self.assertIn("contentHolder.Position = UDim2.new(0, 8, 0, 176)", gui)
        self.assertIn("contentHolder.Size = UDim2.new(1, -16, 1, -272)", gui)
        self.assertLess(72, 78)
        self.assertLess(78 + 56, 140)
        self.assertLess(140 + 30, 176)
        self.assertLess(176 + (680 - 272), 680 - 48)
        rows = section("local function rowHeightFor(", "local function entryMeta(")
        self.assertIn("local limit = hasMeta and 64 or 78", rows)
        self.assertIn("return math.max(20, lines * 15 + 5)", rows)
        self.assertIn("btn.Size = UDim2.new(1, 0, 0, rowHeightFor(text, meta ~= nil))", rows)
        self.assertIn("lbl.TextWrapped = true", rows)
        self.assertNotIn("TextTruncate.AtEnd", rows)
        live = section("local function renderLive()", "local function renderStealth()")
        self.assertNotIn("p.name:sub(1, 28)", live)
        self.assertIn("p.name, p.calls, shapeCount, corrStr", live)
        self.assertIn('string.format("Hook: %s · state: %s · recording: %s · %s"', live)


    def test_first_run_guide_matches_code_and_lists_all_tabs(self) -> None:
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        guide = readme[readme.index("### First run\n"):readme.index("### First run and controls")]
        for must in ("Before the first scan", "authorized to test", "Leave the character spawned", "What each tab shows after the scan"):
            self.assertIn(must, guide)
        tabs_src = section("local tabs = {", "local tabButtons")
        tab_names = re.findall(r'"([^"]+)"', tabs_src)
        self.assertEqual(tab_names, ["Recs", "Overview", "Changes", "Outcomes", "Detections", "Probes", "Live", "Hook Checks", "Test", "Fingerprint"])
        for name in tab_names:
            self.assertIn("**" + name + "**", guide, name)
        for phrase in (
            "do not change WalkSpeed, JumpPower, HipHeight", "do not fire remotes",
            "raises WalkSpeed by 20%, JumpPower by 50%, and HipHeight by 3",
            "2 seconds each with 0.5 seconds between probes (about 7 seconds total)",
            "only if the same character is still active and the value still equals the probe value",
            "keeps that newer value",
        ):
            self.assertIn(phrase, guide)
        run_all = section("local function runAll()", "local function startLive()")
        for forbidden in ("WalkSpeed =", "JumpPower =", "HipHeight =", "MoveTo(", "PivotTo"):
            self.assertNotIn(forbidden, run_all)
        auto = section("local function runAutoProbes()", "-- 15. Runner + Live + Buttons")
        self.assertIn('"WalkSpeed +20%"', auto)
        self.assertIn('"JumpPower +50%"', auto)
        self.assertIn('"HipHeight +3"', auto)
        self.assertIn("return value * 1.2", auto)
        self.assertIn("return value * 1.5", auto)
        self.assertIn("return value + 3", auto)
        self.assertEqual(auto.count(", 2) end"), 3)
        self.assertIn("task.wait(0.5)", auto)
        self.assertIn('Probe running: WalkSpeed +20%, JumpPower +50%, HipHeight +3, 2 s each; restoring only unchanged values...', SOURCE)

    def test_troubleshooting_entries_cover_reported_failures(self) -> None:
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        tr = readme[readme.index("### Troubleshooting\n"):readme.index("## Data and privacy")]
        headings = ["Hook unavailable", "Detach failed", "File I/O unavailable", "Save too large", "Clipboard unavailable", "GUI parent missing"]
        positions = [tr.index("**" + h + "**") for h in headings]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(tr.count("- **"), 6)
        self.assertEqual(tr.count("Try next:"), 6)
        for message in (
            "Live refused: observer hook unavailable in this executor",
            "Could not detach the observer safely. Close anyway and reload the client.",
            "saved file not deleted: file I/O unavailable",
            "snapshot too large (N bytes; limit 2097152)",
            "JSON refused: clipboard unavailable in this executor",
            "Anticheat Probe: no GUI parent available (gethui, CoreGui, and PlayerGui all failed)",
        ):
            self.assertIn(message, tr)
        low = tr.lower()
        for promise in ("is safe", "place is safe", "undetected", "ban-proof", "ban proof", "cannot be detected", "proves the place"):
            self.assertNotIn(promise, low)
        self.assertIn("does not prove", low)
        self.assertIn("observer hook unavailable in this executor", SOURCE)
        self.assertIn("Could not detach the observer safely. Close anyway and reload the client.", SOURCE)
        self.assertIn('return false, "file I/O unavailable"', SOURCE)
        self.assertIn('"snapshot too large ("', SOURCE)
        self.assertIn("clipboard unavailable in this executor", SOURCE)
        self.assertIn("no GUI parent available (gethui, CoreGui, and PlayerGui all failed)", SOURCE)

    def test_two_click_prompts_state_changes_and_expire_cleanly(self) -> None:
        probe_btn = section("probeBtn.MouseButton1Click:Connect(function()", "liveBtn.MouseButton1Click:Connect(function()")
        self.assertIn('probeBtn.Text = "Confirm probe"', probe_btn)
        self.assertIn("click Confirm probe within 5 s", probe_btn)
        self.assertIn("raise local WalkSpeed by 20%, JumpPower by 50%, and HipHeight by 3", probe_btn)
        self.assertIn("one at a time for 2 s each (about 7 s total)", probe_btn)
        self.assertIn("restored only if the same character is active and the value still equals the probe value", probe_btn)
        self.assertIn('if titleLabel.Text == armedText then titleLabel.Text = "  Anticheat Probe v7" end', probe_btn)
        self.assertNotIn('"Confirm?"', probe_btn)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn('wipeBtn.Text = "Confirm wipe"', wipe)
        self.assertIn("click Confirm wipe within 3 s to stop Live, clear in-memory data and pending outcome monitors, and try to delete the saved snapshot and any leftover temporary file for this place", wipe)
        self.assertIn('if titleLabel.Text == armedText then titleLabel.Text = "  Anticheat Probe v7" end', wipe)
        self.assertIn('wipeBtn.Text = "Wiping..."', wipe)
        self.assertIn('titleLabel.Text = "  Anticheat Probe v7 — in-memory data cleared; no saved snapshot remains"', wipe)
        self.assertNotIn("Confirm?", SOURCE)
        self.assertNotIn("Sure?", SOURCE)
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        controls = readme[readme.index("### First run and controls"):readme.index("## Data and privacy")]
        self.assertIn("**Confirm probe**", controls)
        self.assertIn("**Confirm wipe**", controls)
        self.assertIn("raises local WalkSpeed by 20%, JumpPower by 50%, and HipHeight by 3, one at a time for 2 seconds each (about 7 seconds total)", controls)
        self.assertIn("stops Live, tries to detach the observer, clears in-memory data and pending outcome monitors, and tries to delete the saved snapshot and any leftover temporary file for this place", controls)
        self.assertNotIn("Confirm?", readme)
        self.assertNotIn("Sure?", readme)
        recs = section("local function renderRecommendations()", "local function renderOverview()")
        self.assertIn("first arms Confirm probe", recs)
        self.assertIn("first arms Confirm wipe", recs)

    def test_detection_and_outcome_tabs_match_counts_and_labels(self) -> None:
        detections = section("local function renderDetections()", "local function renderProbes()")
        empty = 'if #all == 0 then\n        addHeader("Detections", "Detections")\n        addRow("Detections", "ok", "No active detections")\n        return\n    end\n    addHeader("Detections", string.format("%d reviewable · click: reputation, Shift-click: baseline", #all))'
        self.assertIn(empty, detections)
        self.assertLess(detections.index("if #all == 0 then"), detections.index('string.format("%d reviewable'))
        self.assertIn("for i = 1, math.min(60, #all) do", detections)
        self.assertIn('if #all > 60 then\n        addRow("Detections", "info", string.format("  … and %d more detections not shown", #all - 60))\n    end', detections)
        self.assertLess(detections.index("if #all > 60 then"), detections.index('addHeader("Detections", "Baseline controls")'))
        self.assertIn('addRow("Detections", "info", string.format("Baseline count: %d", countKeys(Baseline)))', detections)
        outcomes = section("local function renderOutcomes()", "local renderAll")
        empty_outcomes = 'if #Outcomes.entries == 0 then\n        addHeader("Outcomes", "Outcomes")\n        addRow("Outcomes", "skip", "No outcomes yet — enable Live only in an authorized test environment")'
        self.assertIn(empty_outcomes, outcomes)
        self.assertLess(outcomes.index("if #Outcomes.entries == 0 then"), outcomes.index('string.format("%d outcome(s) captured"'))
        self.assertIn('addHeader("Outcomes", string.format("%d outcome(s) captured", #Outcomes.entries))', outcomes)
        self.assertIn("for i = #Outcomes.entries, 1, -1 do", outcomes)
        self.assertIn("Recorded changes: position >15 studs, WalkSpeed, JumpPower, HipHeight, health drop, tool removal, PlayerGui count, character removed.", outcomes)
        self.assertIn('c:find("HipHeight")', outcomes)
        for stale in ("Watch for:", "teleport-back", "WalkSpeed reset", "HP drop", "GUI change"):
            self.assertNotIn(stale, outcomes)
        monitor = section("function Outcomes.startMonitor(remoteName)", "-- 9. Behavioral profiler")
        for marker in (
            '"teleported %.1f studs"', '"WalkSpeed %s→%s"', '"JumpPower %s→%s"',
            '"HipHeight %s→%s"', '"health dropped"', '"tool removed"',
            '"PlayerGui %d→%d"', '"character removed"',
        ):
            self.assertIn(marker, monitor)
        self.assertIn("monitorSeconds = 4", SOURCE)
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("up to 200 client-visible changes seen within 4 seconds", readme)
        self.assertIn("It shows up to 60 rows and adds a row for any remainder.", readme)

    def test_scan_probes_are_strictly_read_only(self) -> None:
        scan = section("-- 12. Local scan probes (read-only)", "-- 13. GUI")
        forbidden = (
            ":FireServer(", ":InvokeServer(", ":FireAllClients(", ":InvokeClient(",
            "SetAttribute(", ":SetAttribute(", "SetCore(", "SetCoreGuiEnabled(",
            ":Destroy(", "ClearAllChildren(", "Instance.new(", ".Parent =",
            ".WalkSpeed =", ".JumpPower =", ".HipHeight =", "MoveTo(", "PivotTo(",
            "ApplyImpulse(", "SetPrimaryPartCFrame(", "BreakJoints(", ":Kick(",
            "TeleportService", "writefile(", "appendfile(", ":GetAsync(", ":PostAsync(",
            ":RequestAsync(", "http_request", "syn.request",
        )
        for bad in forbidden:
            self.assertNotIn(bad, scan, bad)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertNotIn("Instance.new", hooks)
        self.assertIn('game:GetService("Workspace")', hooks)
        self.assertIn("char:FindFirstChildOfClass(\"Humanoid\")", hooks)
        for read_call in (
            "ReplicatedStorage:GetDescendants()", "CollectionService:GetAllTags()",
            "inst:GetAttributes()", "pcall(getconnections, t.signal)",
            "pcall(getscriptclosure, d)", "debug.getinfo",
        ):
            self.assertIn(read_call, scan)
        for network in (":GetAsync(", ":PostAsync(", ":RequestAsync(", "http_request(", "syn.request("):
            self.assertNotIn(network, SOURCE)

    def test_scan_loops_and_waits_are_bounded_with_clear_stops(self) -> None:
        for decl in (
            "local MAX_SCAN_INSTANCES = 5000", "local MAX_SCAN_SECONDS = 2",
            "local MAX_GLOBAL_KEYS = 2000", "local MAX_CALL_ARGS = 16",
        ):
            self.assertEqual(SOURCE.count(decl), 1, decl)
        self.assertNotIn("while AutoProbe.running", SOURCE)
        self.assertNotIn("while #Outcomes.entries", SOURCE)
        scan = section("-- 12. Local scan probes (read-only)", "-- 13. GUI")
        self.assertIn('if shutdownRequested then return "shutdown" end', scan)
        self.assertIn('if ok and now ~= scanPlaceId then return "place" end', scan)
        self.assertIn("count >= MAX_SCAN_INSTANCES or (os.clock() - startedAt) >= MAX_SCAN_SECONDS", scan)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("scanStopReason()", hooks)
        self.assertIn("while i <= 40 do", hooks)
        remotes = section("local function probe_remotes()", "local function probe_scripts()")
        scripts = section("local function probe_scripts()", "local function probe_character()")
        character = section("local function probe_character()", "local function probe_attributes()")
        attributes = section("local function probe_attributes()", "local function probe_tags()")
        tags = section("local function probe_tags()", "local function probe_connections()")
        for name, block in (
            ("remotes", remotes), ("scripts", scripts), ("character", character),
            ("attributes", attributes), ("tags", tags),
        ):
            self.assertIn("scanStopReason()", block, name)
            self.assertIn("scanBudgetSpent(startedAt, checked)", block, name)
        self.assertIn("while cur and cur ~= game and g < 40 do", scan)
        shutdown = section("local function handleObserverShutdown(reason)", "runBtn.MouseButton1Click:Connect(runAll)")
        self.assertIn("shutdownRequested = true\n    AutoProbe.cancelRequested = true", shutdown)
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn("local placeOk, scanPlace = pcall(function() return game.PlaceId end)", run_all)
        self.assertIn("scanPlaceId = placeOk and scanPlace or nil", run_all)
        self.assertIn("stopReason = scanStopReason()", run_all)
        self.assertIn('if stopReason == "place" then', run_all)
        self.assertIn('notify("Scan stopped: place changed; remaining probes skipped and results not saved")', run_all)
        live = section("local function startLive()", "stopLive = function()")
        self.assertIn("screenGui.Parent ~= nil", live)
        idle = section("local function waitForIdle(timeoutSeconds)", "local probes = {")
        self.assertIn("attempts < maxAttempts and os.clock() < deadline", idle)
        self.assertIn("task.wait(0.05)", idle)
        probe = section("local function probeOne(name, setup, teardown, waitSec)", "local function runPropertyProbe(")
        self.assertIn("attempts < maxAttempts", probe)
        outcomes = section("function Outcomes.startMonitor(remoteName)", "-- 9. Behavioral profiler")
        self.assertIn("local maxAttempts = math.ceil(Outcomes.monitorSeconds / 0.2) + 1", outcomes)
        self.assertIn("attempts < maxAttempts", outcomes)
        compat = section("local function runCompat()", "-- 4. sUNC shape check")
        self.assertIn("if checked >= MAX_SCAN_INSTANCES then", compat)
        self.assertIn("local waitOk, waitErr = pcall(task.wait)", compat)
        self.assertIn("local ok, list = pcall(getconnections, RunService.Heartbeat)", compat)
        self.assertIn("local disconnectOk, disconnectErr = pcall(function() conn:Disconnect() end)", compat)
        self.assertLess(compat.index("local disconnectOk"), compat.index('if not disconnectOk then return false'))
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertIn("if not waitForIdle(10) then", close)
        self.assertIn("Close timed out while work was still stopping; click Close again", close)
        kickoff = section("-- 16. Kickoff", "")
        self.assertIn("if not waitForIdle(10) then", kickoff)
        self.assertIn("Startup failed; cleanup timed out while work was still stopping", kickoff)

    def test_findings_report_observed_evidence_not_unqualified_facts(self) -> None:
        self.assertNotIn("Lua function (hooked)", SOURCE)
        self.assertNotIn("correlates with", SOURCE)
        self.assertNotIn("none suspicious", SOURCE)
        self.assertNotIn('"... and %d more"', SOURCE)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("non-C Lua function (heuristic; cause not established)", hooks)
        self.assertIn('source=" .. tostring(src)', hooks)
        self.assertIn('upvalues=" .. table.concat(names, ",")', hooks)
        self.assertIn('"owner not established"', hooks)
        self.assertIn('"likely AC (upvalue \'"', hooks)
        self.assertIn('"likely executor (upvalue \'"', hooks)
        remotes = section("local function probe_remotes()", "local function probe_scripts()")
        self.assertIn("%d more remote name matches not shown (total %d matches across %d remotes)", remotes)
        scripts = section("local function probe_scripts()", "local function probe_character()")
        self.assertIn("source matched '%s' at %s", scripts)
        self.assertIn("%d BaseScripts checked across %d descendant(s), %d name matches, %d source matches", scripts)
        character = section("local function probe_character()", "local function probe_attributes()")
        self.assertIn("Unexpected character part '%s' [%s] at %s", character)
        self.assertIn("Transparency=%s CanCollide=%s", character)
        self.assertIn("WalkSpeed observed %s (> 32)", character)
        attributes = section("local function probe_attributes()", "local function probe_tags()")
        self.assertIn("%s.%s (kw: %s)", attributes)
        tags = section("local function probe_tags()", "local function probe_connections()")
        self.assertIn("%d tags checked, no keyword matches", tags)
        connections = section("local function probe_connections()", "local function probe_behavioral()")
        self.assertIn("%s: %d connection(s) observed", connections)
        self.assertIn("Connection check skipped for %s: %s", connections)
        behavioral = section("local function probe_behavioral()", "-- 13. GUI")
        self.assertIn("Behavioral: '%s' calls co-occurred with %s changes in %d/%d snapshots (observation only; cause not established)", behavioral)
        arch = section("local function classifyArch()", "-- 11. Recommendation engine")
        self.assertIn("metatable function finding(s) (heuristic; cause not established)", arch)
        self.assertIn("behavioral co-occurrence observation(s) (not cause)", arch)
        self.assertNotIn("Lua hook(s)", arch)
        recs = section("local function generateRecommendations()", "-- 12. Local scan probes (read-only)")
        self.assertIn("matched hook-check and source evidence", recs)
        self.assertIn("co-occurred with %s changes", recs)

    def test_scan_errors_are_isolated_and_report_what_was_skipped(self) -> None:
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("local keyOk, fn = pcall(rawget, mt, key)", hooks)
        self.assertIn("Hook check skipped %d target/key read(s); first error: %s", hooks)
        self.assertIn("Hook check read %d target key(s), observed %d non-C function(s), skipped %d read(s)", hooks)
        remotes = section("local function probe_remotes()", "local function probe_scripts()")
        self.assertIn("local itemOk, itemErr = pcall(function()", remotes)
        self.assertIn("all ReplicatedStorage descendants skipped: ", remotes)
        self.assertIn("Skipped %d ReplicatedStorage descendant(s) after read errors; first error: %s", remotes)
        scripts = section("local function probe_scripts()", "local function probe_character()")
        self.assertIn("local itemOk, itemErr = pcall(function()", scripts)
        self.assertIn("local okC, fn = pcall(getscriptclosure, d)", scripts)
        self.assertIn("local okD, sourceText = pcall(decompile, fn)", scripts)
        self.assertIn("Skipped %d script scan item(s) after read errors; first error: %s", scripts)
        self.assertIn("Skipped source read for %d LocalScript(s); first error: %s", scripts)
        self.assertIn("remaining roots/descendants skipped", scripts)
        character = section("local function probe_character()", "local function probe_attributes()")
        self.assertIn("local childrenOk, children = pcall(function() return char:GetChildren() end)", character)
        self.assertIn("Character child scan failed; all character children skipped: ", character)
        self.assertIn("local itemOk, info = pcall(function()", character)
        self.assertIn("Character scan skipped %d child/read item(s); first error: %s", character)
        self.assertIn("local readOk, ws, jp, hh = pcall(function() return hum.WalkSpeed, hum.JumpPower, hum.HipHeight end)", character)
        self.assertIn("Humanoid property read failed; WalkSpeed/JumpPower/HipHeight checks skipped: ", character)
        attributes = section("local function probe_attributes()", "local function probe_tags()")
        self.assertIn("local ok, attrs = pcall(function() return inst:GetAttributes() end)", attributes)
        self.assertIn("Attribute scan skipped %d container/item read(s); first error: %s", attributes)
        self.assertIn("local playerOk, playerErr = pcall(scan, player, \"Player\")", attributes)
        self.assertIn("local scanOk, scanErr = pcall(scan, char, \"Character\")", attributes)
        tags = section("local function probe_tags()", "local function probe_connections()")
        self.assertIn("local tagOk, tag = pcall(function() return all[i] end)", tags)
        self.assertIn("Tag scan skipped %d item read(s); first error: %s", tags)
        connections = section("local function probe_connections()", "local function probe_behavioral()")
        self.assertIn("local ok, conns = pcall(getconnections, t.signal)", connections)
        self.assertIn("Connection check skipped for %s: %s", connections)
        run_all = section("local function runAll()", "local function startLive()")
        self.assertIn("remaining checks in this probe skipped", run_all)
        self.assertIn("remaining probes skipped", run_all)
        self.assertIn("remaining descendants skipped", remotes)
        self.assertIn("remaining children skipped", character)
        self.assertIn("remaining attributes skipped", attributes)
        self.assertIn("remaining tags skipped", tags)
        self.assertIn("remaining targets/keys skipped", hooks)

    def test_luau_executor_syntax_rules(self) -> None:
        self.assertNotIn("debug.info", SOURCE)
        typeof_uses = re.findall(r"typeof\([^)]*\)", SOURCE)
        self.assertEqual(sorted(typeof_uses), ["typeof(hui)", "typeof(v)"])
        self.assertIn('elseif typeof(v) == "Instance" then', SOURCE)
        self.assertIn('if typeof(hui) == "Instance" then', SOURCE)
        is_c = section("local function isC(fn)", "local function runStealth()")
        self.assertIn('if type(fn) ~= "function" then return false end', is_c)
        stealth = section("local function runStealth()", "-- 7. Findings")
        self.assertIn('if type(fn) == "function" then', stealth)
        self.assertIn('if type(fn) == "function" and not isC(fn) and debug and debug.getupvalue then', stealth)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn('if type(fn) == "function" and not isC(fn) then', hooks)
        shape = section("local function argShape(args)", "local function recordCall(")
        self.assertIn("local t = type(v)", shape)
        for name in ("wait", "spawn", "delay", "tick", "elapsedTime", "time"):
            self.assertIsNone(re.search(r"(?<![.:\w])" + name + r"\s*\(", SOURCE), name)
        local_names = set(re.findall(r"\blocal\s+function\s+([A-Za-z_]\w*)", SOURCE))
        for match in re.finditer(r"\blocal\s+(?!function\b)([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)", SOURCE):
            for name in match.group(1).split(","):
                local_names.add(name.strip())
        forbidden_locals = {
            "game", "workspace", "script", "Instance", "Enum", "Color3", "UDim2", "UDim",
            "Vector2", "Vector3", "CFrame", "TweenInfo", "Ray", "Rect", "Region3", "NumberRange",
            "task", "debug", "os", "math", "string", "table", "utf8", "coroutine", "bit32",
            "warn", "typeof",
        }
        self.assertEqual(sorted(local_names & forbidden_locals), [])

    def test_no_network_or_banned_execution_calls_in_code(self) -> None:
        code = strip_lua(SOURCE)
        banned = (
            r"(?<![.:\w])request\s*\(",
            r"(?<![.:\w])http_request\s*\(",
            r"\bsyn\s*\.\s*request\b",
            r"\bloadstring\s*\(",
            r"(?<![.:\w])load\s*\(",
            r"(?<![.:\w])loadfile\s*\(",
            r"(?<![.:\w])dofile\s*\(",
            r"(?<![.:\w])require\s*\(",
            r"(?<![.:\w])import\s*\(",
            r"(?<![.:\w])getcustomasset\s*\(",
            r"(?<![.:\w])getasset\s*\(",
            r"(?<![.:\w])firesignal\s*\(",
            r"(?<![.:\w])queue_on_teleport\s*\(",
            r"(?<![.:\w])queueonteleport\s*\(",
            r"(?<![.:\w])getscriptbytecode\s*\(",
            r"(?<![.:\w])getreg\s*\(",
            r"(?<![.:\w])getgc\s*\(",
            r"(?<![.:\w])getloadedmodules\s*\(",
            r"\bsyn\s*\.\s*protect_gui\s*\(",
            r"(?<![.:\w])HttpGet\s*\(",
            r"(?<![.:\w])HttpPost\s*\(",
            r"\bsocket\s*[:.]",
            r"\bos\s*\.\s*execute\s*\(",
            r"\bio\s*\.\s*(open|popen|lines|write)\s*\(",
            r"\brequest\s*=\s*function",
        )
        for pattern in banned:
            self.assertIsNone(re.search(pattern, code), pattern)
        http_refs = re.findall(r"HttpService\s*[:.]\s*([A-Za-z_]\w*)", code)
        self.assertEqual(sorted(set(http_refs)), ["JSONDecode", "JSONEncode"])
        for name in (
            "request", "http_request", "loadstring", "require", "import", "getcustomasset",
            "getasset", "firesignal", "queue_on_teleport", "queueonteleport",
            "getscriptbytecode", "getreg", "getgc", "getloadedmodules",
        ):
            self.assertIsNone(re.search(r"\b" + re.escape(name) + r"\b", code), name)
        sunc = section("local function runSUNC()", "-- 5. Candidate fingerprints")
        for name in ("request", "http_request", "loadstring", "getcustomasset", "firesignal",
                     "getscriptbytecode", "getreg", "getgc", "getloadedmodules"):
            self.assertIn('"' + name + '"', sunc)
        self.assertNotIn("getasset", sunc)
        self.assertNotIn("queue_on_teleport", SOURCE)
        self.assertNotIn("queueonteleport", SOURCE)
        self.assertNotIn("HttpService:RequestAsync", SOURCE)
        self.assertNotIn("HttpService:GetAsync", SOURCE)
        self.assertNotIn("HttpService:PostAsync", SOURCE)

    def test_saved_and_decompiled_text_is_never_executed(self) -> None:
        code = strip_lua(SOURCE)
        for pattern in (
            r"\bloadstring\s*\(", r"(?<![.:\w])load\s*\(", r"(?<![.:\w])loadfile\s*\(",
            r"(?<![.:\w])dofile\s*\(", r"(?<![.:\w])require\s*\(",
            r"(?<![.:\w])setfenv\s*\(",
        ):
            self.assertIsNone(re.search(pattern, code), pattern)
        persist = section("local function persistLoad()", "local function persistDelete()")
        self.assertIn("local okDecode, data = pcall(function() return HttpService:JSONDecode(content) end)", persist)
        self.assertIn("if not okDecode or type(data) ~= \"table\" then return nil, \"saved file is not valid JSON\" end", persist)
        persist_code = strip_lua(persist)
        for pattern in (r"loadstring", r"\bload\b", r"loadfile", r"dofile", r"require", r"getfenv", r"setfenv"):
            self.assertIsNone(re.search(pattern, persist_code), pattern)
        scripts = section("local function probe_scripts()", "local function probe_character()")
        self.assertEqual(scripts.count("pcall(getscriptclosure, d)"), 1)
        self.assertEqual(scripts.count("local okD, sourceText = pcall(decompile, fn)"), 1)
        self.assertIn("local kw2 = anyMatch(fnSrc, SIG.source)", scripts)
        self.assertNotIn("fn(", scripts)
        self.assertNotIn("fnSrc(", scripts)
        self.assertNotIn("sourceText(", scripts)
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn("local ok, src = pcall(decompile, d)", compat)
        self.assertIn('return true, "ok (" .. #src .. " chars"', compat)
        self.assertNotIn("src(", compat)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("local dsrc = safe(decompile, fn)", hooks)
        self.assertIn("local kw = anyMatch(dsrc, SIG.source)", hooks)
        self.assertNotIn("dsrc(", hooks)

    def test_executor_apis_are_read_only_or_presence_only(self) -> None:
        code = strip_lua(SOURCE)
        for name in ("getscriptbytecode", "getreg", "getgc", "getloadedmodules"):
            self.assertIsNone(re.search(r"\b" + name + r"\b", code), name)
        self.assertEqual(len(re.findall(r"\bgetscriptclosure\b", code)), 2)
        self.assertIn("type(getscriptclosure) ==", code)
        self.assertIn("pcall(getscriptclosure, d)", code)
        scripts = section("local function probe_scripts()", "local function probe_character()")
        self.assertNotIn("getscriptclosure(", scripts)
        self.assertNotIn("fn(", scripts)
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn("local conn = RunService.Heartbeat:Connect(function() end)", compat)
        self.assertIn("local disconnectOk, disconnectErr = pcall(function() conn:Disconnect() end)", compat)
        conns = section("local function probe_connections()", "local function probe_behavioral()")
        self.assertIn("local ok, conns = pcall(getconnections, t.signal)", conns)
        self.assertNotIn("Disconnect", conns)

    def test_file_writes_stay_in_documented_folder_and_wipe_cleans_them(self) -> None:
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn('pcall(isfolder, "ACProbeV7")', compat)
        self.assertIn('pcall(makefolder, "ACProbeV7")', compat)
        self.assertIn('if ready then prefix = "ACProbeV7/" end', compat)
        self.assertIn('local candidate = prefix .. string.format("ACProbe_v%d_compat_', compat)
        self.assertIn("if not cleaned and safe(isfile, p) == true then compatTempLeftover = p end", compat)
        storage = section("local STORAGE_FOLDER", "local function buildSnapshot()")
        self.assertIn('local STORAGE_FOLDER = "ACProbeV7"', storage)
        self.assertIn('STORAGE_FOLDER .. "/" .. tostring(game.PlaceId) .. ".json"', storage)
        self.assertIn('"ACProbe_" .. tostring(game.PlaceId) .. ".json"', storage)
        save = section("local function saveNow()", "local function persistLoad()")
        self.assertIn("pcall(writefile, getStoragePath(), enc)", save)
        self.assertIn("if #enc > MAX_SNAPSHOT_BYTES then", save)
        delete = section("local function persistDelete()", "local function isFiniteNumber")
        self.assertIn("pcall(delfile, path)", delete)
        self.assertIn('if not checked or stillExists then return false, "saved file still exists" end', delete)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("local compatDeleted, compatErr = true, nil", wipe)
        self.assertIn("if compatTempLeftover then", wipe)
        self.assertIn("pcall(delfile, compatTempLeftover)", wipe)
        self.assertIn("pcall(isfile, compatTempLeftover)", wipe)
        self.assertIn("compatTempLeftover = nil", wipe)
        self.assertIn("local fullyWiped = fileDeleted and compatDeleted", wipe)
        self.assertIn('issues[#issues+1] = "compatibility temporary file not deleted: "', wipe)
        self.assertIn('fullyWiped and "Wiped" or "Memory only"', wipe)
        self.assertIn("delete the saved snapshot and any leftover temporary file for this place", wipe)
        self.assertEqual(SOURCE.count("pcall(writefile,"), 2)
        self.assertEqual(SOURCE.count("pcall(delfile,"), 4)
        self.assertIsNone(re.search(r"\bappendfile\s*\(", strip_lua(SOURCE)))
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        for phrase in (
            "ACProbeV7/<placeId>.json", "ACProbeV7/ACProbe_v8_compat_",
            "ACProbe_<placeId>.json", "2,097,152 bytes", "No other files are written",
            "Wipe deletes this file", "Wipe tries to delete it", "does not delete the empty folder",
        ):
            self.assertIn(phrase, readme)

    def test_clipboard_write_is_only_explicit_json_export(self) -> None:
        export = section("exportBtn.MouseButton1Click:Connect(function()", "local wipeArmedUntil")
        self.assertEqual(export.count("pcall(setclipboard, json)"), 1)
        self.assertIn("pcall(buildSnapshot)", export)
        self.assertIn("pcall(HttpService.JSONEncode, HttpService, payload)", export)
        call_at = SOURCE.index("pcall(setclipboard, json)")
        self.assertGreaterEqual(call_at, SOURCE.index("exportBtn.MouseButton1Click:Connect(function()"))
        self.assertLess(call_at, SOURCE.index("local wipeArmedUntil"))
        code = strip_lua(SOURCE)
        self.assertEqual(len(re.findall(r"pcall\s*\(\s*setclipboard\s*,", code)), 1)
        self.assertIsNone(re.search(r"\bsetclipboard\s*\(", code))
        self.assertIsNone(re.search(r"\btoclipboard\s*\(", code))
        self.assertIsNone(re.search(r"\bsyn\s*\.\s*write_clipboard\s*\(", code))
        prim = section("-- 1. Primitives", "-- 2. Executor identity")
        self.assertIn("type(setclipboard) == \"function\" and setclipboard", prim)
        self.assertIn("type(toclipboard) == \"function\" and toclipboard", prim)
        self.assertIn("syn and type(syn.write_clipboard) == \"function\" and syn.write_clipboard", prim)
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn('{"setclipboard", "io", 1, function() return type(setclipboard) == "function", "available" end}', compat)
        startup = section("-- 16. Kickoff", "")
        self.assertNotIn("setclipboard", startup)
        self.assertNotIn("setclipboard", section("local function saveNow()", "local function persistLoad()"))
        self.assertNotIn("setclipboard", section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending"))

    def test_safety_invariant_1_read_only_scans(self) -> None:
        """Safety invariant 1: Read-only scans."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("1. **Read-only scans**", readme)
        scan = section("-- 12. Local scan probes (read-only)", "-- 13. GUI")
        for bad in (
            ":FireServer(", ":InvokeServer(", ":FireAllClients(", ":InvokeClient(",
            "SetAttribute(", ":SetAttribute(", ":Destroy(", "ClearAllChildren(",
            "Instance.new(", ".Parent =", ".WalkSpeed =", ".JumpPower =", ".HipHeight =",
            "MoveTo(", "PivotTo(", "ApplyImpulse(", ":Kick(", "TeleportService",
            "writefile(", "appendfile(", "http_request", "syn.request",
        ):
            self.assertNotIn(bad, scan, bad)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertNotIn("Instance.new", hooks)
        for read_call in (
            "ReplicatedStorage:GetDescendants()", "CollectionService:GetAllTags()",
            "inst:GetAttributes()", "pcall(getconnections, t.signal)",
            "pcall(getscriptclosure, d)", "debug.getinfo", "rawget, mt, key",
        ):
            self.assertIn(read_call, scan)

    def test_safety_invariant_2_no_network_or_remote_loading(self) -> None:
        """Safety invariant 2: No network or remote loading."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("2. **No network or remote loading**", readme)
        code = strip_lua(SOURCE)
        for pattern in (
            r"\brequest\s*\(", r"\bhttp_request\s*\(", r"\bsyn\s*\.\s*request\b",
            r"\bloadstring\s*\(", r"\brequire\s*\(", r"\bimport\s*\(",
            r"\bgetcustomasset\s*\(", r"\bgetasset\s*\(", r"\bHttpGet\s*\(",
            r"\bHttpPost\s*\(", r"\bsocket\s*[:.]",
            r"HttpService\s*[:.]\s*(?!JSONEncode\b|JSONDecode\b)[A-Za-z_]\w*",
        ):
            self.assertIsNone(re.search(pattern, code), pattern)
        refs = re.findall(r"HttpService\s*[:.]\s*([A-Za-z_]\w*)", code)
        self.assertEqual(sorted(set(refs)), ["JSONDecode", "JSONEncode"])
        self.assertNotIn("http://", SOURCE)
        self.assertNotIn("https://", SOURCE)

    def test_safety_invariant_3_no_text_execution(self) -> None:
        """Safety invariant 3: No text execution."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("3. **No text execution**", readme)
        code = strip_lua(SOURCE)
        for pattern in (
            r"\bloadstring\s*\(", r"(?<![.:\w])load\s*\(", r"\bloadfile\s*\(",
            r"\bdofile\s*\(", r"\brequire\s*\(", r"\bsetfenv\s*\(",
        ):
            self.assertIsNone(re.search(pattern, code), pattern)
        persist = section("local function persistLoad()", "local function persistDelete()")
        self.assertIn("local okDecode, data = pcall(function() return HttpService:JSONDecode(content) end)", persist)
        self.assertIn('if data.schema ~= SCHEMA and data.schema ~= LEGACY_SCHEMA then', persist)
        self.assertIn('if data.placeId ~= game.PlaceId then return nil, "saved file is for a different place" end', persist)
        self.assertIsNone(re.search(r"\bloadstring\b|\bloadfile\b|\bdofile\b|\brequire\b", strip_lua(persist)))
        scripts = section("local function probe_scripts()", "local function probe_character()")
        self.assertIn("local okD, sourceText = pcall(decompile, fn)", scripts)
        self.assertIn("local kw2 = anyMatch(fnSrc, SIG.source)", scripts)
        self.assertNotIn("fn(", scripts)
        self.assertNotIn("fnSrc(", scripts)
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn("local ok, src = pcall(decompile, d)", compat)
        self.assertIn('#src > 0 then', compat)
        self.assertNotIn("src(", compat)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("local dsrc = safe(decompile, fn)", hooks)
        self.assertIn("local kw = anyMatch(dsrc, SIG.source)", hooks)
        self.assertNotIn("dsrc(", hooks)

    def test_safety_invariant_4_confirmed_character_probes(self) -> None:
        """Safety invariant 4: Confirmed character probes."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("4. **Confirmed character probes**", readme)
        confirm = section("probeBtn.MouseButton1Click:Connect(function()", "liveBtn.MouseButton1Click:Connect(function()")
        self.assertIn("if os.clock() > probeArmedUntil then", confirm)
        self.assertIn("probeArmedUntil = os.clock() + 5", confirm)
        self.assertIn('probeBtn.Text = "Confirm probe"', confirm)
        self.assertIn("task.delay(5", confirm)
        auto = section("-- 14. AutoProbe (explicitly confirmed", "-- 15. Runner + Live + Buttons")
        for forbidden in ("Position =", "CFrame =", "Noclip", "Teleport", ":MoveTo(", ":PivotTo("):
            self.assertNotIn(forbidden, auto, forbidden)
        self.assertIn('runPropertyProbe("WalkSpeed +20%", char, hum, "WalkSpeed", function(value) return value * 1.2 end, 2)', auto)
        self.assertIn('runPropertyProbe("JumpPower +50%", char, hum, "JumpPower", function(value) return value * 1.5 end, 2)', auto)
        self.assertIn('runPropertyProbe("HipHeight +3", char, hum, "HipHeight", function(value) return value + 3 end, 2)', auto)
        self.assertIn("task.wait(0.5)", auto)
        self.assertLess(auto.index("local cleanupCallOk, cleanupResult, cleanupDetail = pcall(teardown)"),
                        auto.index("local observed = {}"))
        probe = section("local function runPropertyProbe(", "local function runAutoProbes()")
        self.assertEqual(probe.count('or char:FindFirstChildOfClass("Humanoid") ~= target'), 2)
        self.assertLess(probe.index("target[property] = probeValue"), probe.index("applied = true"))
        self.assertIn('if current ~= probeValue then return true, "value changed independently; preserved" end', probe)
        self.assertIn("if restored ~= original then", probe)
        self.assertIn("Restore rule:", probe)

    def test_safety_invariant_5_opt_in_live_safe_detach(self) -> None:
        """Safety invariant 5: Opt-in Live with safe detach."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("5. **Opt-in Live with safe detach**", readme)
        self.assertIn('state = "off"', section("local Profiler = {", "local LIVE_MOVES"))
        kickoff = section("-- 16. Kickoff", "")
        self.assertNotIn("startLive()", kickoff)
        self.assertNotIn("installProfilerHook()", kickoff)
        probe_btn = section("probeBtn.MouseButton1Click:Connect(function()", "liveBtn.MouseButton1Click:Connect(function()")
        self.assertLess(probe_btn.index('probeBtn.Text = "Confirm probe"'), probe_btn.index("if not startLive() then return end"))
        live_btn = section("liveBtn.MouseButton1Click:Connect", "exportBtn.MouseButton1Click:Connect")
        self.assertIn("if liveOn then", live_btn)
        self.assertIn("else startLive() end", live_btn)
        install = section("local function installProfilerHook()", "local function detachProfilerHook()")
        self.assertIn("Profiler.installed or Profiler.hook ~= nil or Profiler.detachFailed", install)
        self.assertIn("return old(self, ...)", install)
        detach = section("local function detachProfilerHook()", "local function onLiveCharacterChanged()")
        self.assertIn("Detach rule:", detach)
        self.assertIn("if not ok or not mt or mt.__namecall ~= Profiler.hook then", detach)
        self.assertIn("Profiler.detachFailed = true", detach)
        self.assertIn("local restored = pcall(function() mt.__namecall = Profiler.original end)", detach)
        self.assertIn("local relocked = pcall(setreadonly, mt, true)", detach)
        start = section("local function startLive()", "stopLive = function()")
        self.assertIn("if Profiler.detachFailed then", start)
        stop = section("stopLive = function()", "local function handleObserverShutdown")
        self.assertIn('moveLiveState("pausing")', stop)
        self.assertIn('moveLiveState("detaching")', stop)
        self.assertIn('moveLiveState("detach failed")', stop)
        self.assertIn('detached and "Live: Paused" or "Detach failed"', stop)

    def test_safety_invariant_6_observation_only_claims(self) -> None:
        """Safety invariant 6: Observation-only claims."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("6. **Observation-only claims**", readme)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("cause not established", hooks)
        self.assertIn("heuristic", hooks)
        probe = section("local function probeOne(name", "local function runPropertyProbe")
        self.assertIn("remote calls during observation window (not attributed)", probe)
        outcomes = section("function Outcomes.startMonitor", "-- 9. Behavioral profiler")
        self.assertIn("temporal proximity is not causation", outcomes)
        render_outcomes = section("local function renderOutcomes()", "local renderAll")
        self.assertIn("cause is unknown", render_outcomes)
        self.assertIn("position >15 studs", render_outcomes)
        recs = section("local function generateRecommendations()", "-- 12. Local scan probes")
        code = "\n".join(line for line in recs.splitlines() if not line.lstrip().startswith("--")).lower()
        for banned in ("safe", "undetect", "ban-proof", "ban proof", "bypass", "evade", "conceal", "avoid detection"):
            self.assertNotIn(banned, code, banned)
        self.assertIn("The cause is unverified", recs)
        self.assertIn("does not establish validation or causation", recs)
        self.assertIn("it is not proof about server-side protection or account standing", recs)
        self.assertIn("not proof of identity", SOURCE)

    def test_safety_invariant_7_safe_files_and_wipe(self) -> None:
        """Safety invariant 7: Safe files and Wipe."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("7. **Safe files and Wipe**", readme)
        self.assertIn("No other files are written", readme)
        storage = section("local STORAGE_FOLDER", "local function buildSnapshot()")
        self.assertIn('local STORAGE_FOLDER = "ACProbeV7"', storage)
        self.assertIn('STORAGE_FOLDER .. "/" .. tostring(game.PlaceId) .. ".json"', storage)
        self.assertIn('"ACProbe_" .. tostring(game.PlaceId) .. ".json"', storage)
        save = section("local function saveNow()", "local function persistLoad()")
        self.assertIn("if #enc > MAX_SNAPSHOT_BYTES then", save)
        self.assertLess(save.index("#enc > MAX_SNAPSHOT_BYTES"), save.index("pcall(writefile, getStoragePath(), enc)"))
        load = section("local function persistLoad()", "local function persistDelete()")
        self.assertIn("if #content > MAX_SNAPSHOT_BYTES then return nil, \"saved file is larger than \" .. MAX_SNAPSHOT_BYTES .. \" bytes\" end", load)
        self.assertIn("local okDecode, data = pcall(function() return HttpService:JSONDecode(content) end)", load)
        self.assertIn('if data.schema ~= SCHEMA and data.schema ~= LEGACY_SCHEMA then', load)
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn('pcall(isfolder, "ACProbeV7")', compat)
        self.assertIn('if ready then prefix = "ACProbeV7/" end', compat)
        self.assertIn("ACProbe_v%d_compat_", compat)
        self.assertIn("if not cleaned and safe(isfile, p) == true then compatTempLeftover = p end", compat)
        wipe = section("local wipeArmedUntil, wipeArmToken = 0, 0", "local closePending")
        self.assertIn("local fileDeleted, deleteErr = persistDelete()", wipe)
        self.assertIn("local compatDeleted, compatErr = true, nil", wipe)
        self.assertIn("local fullyWiped = fileDeleted and compatDeleted", wipe)
        self.assertIn('fullyWiped and "Wiped" or "Memory only"', wipe)
        self.assertIn('issues[#issues+1] = "saved file not deleted: "', wipe)
        self.assertIn('issues[#issues+1] = "compatibility temporary file not deleted: "', wipe)
        self.assertEqual(SOURCE.count("pcall(writefile,"), 2)
        self.assertIsNone(re.search(r"\bappendfile\s*\(", strip_lua(SOURCE)))

    def test_safety_invariant_8_explicit_only_clipboard(self) -> None:
        """Safety invariant 8: Explicit-only clipboard."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("8. **Explicit-only clipboard**", readme)
        export = section("exportBtn.MouseButton1Click:Connect", "local wipeArmedUntil")
        self.assertEqual(export.count("pcall(setclipboard, json)"), 1)
        self.assertIn("pcall(buildSnapshot)", export)
        self.assertIn("pcall(HttpService.JSONEncode, HttpService, payload)", export)
        self.assertIn("payload.exportedAt = os.time()", export)
        self.assertEqual(SOURCE.count("pcall(setclipboard, json)"), 1)
        call_at = SOURCE.index("pcall(setclipboard, json)")
        self.assertGreaterEqual(call_at, SOURCE.index("exportBtn.MouseButton1Click:Connect"))
        self.assertLess(call_at, SOURCE.index("local wipeArmedUntil"))
        code = strip_lua(SOURCE)
        self.assertEqual(len(re.findall(r"pcall\s*\(\s*setclipboard\s*,", code)), 1)
        self.assertIsNone(re.search(r"\bsetclipboard\s*\(", code))
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn('function() return type(setclipboard) == "function", "available" end', compat)
        self.assertNotIn("pcall(setclipboard", compat)
        self.assertNotIn("setclipboard", section("-- 16. Kickoff", ""))

    def test_safety_invariant_9_bounded_work_and_clean_shutdown(self) -> None:
        """Safety invariant 9: Bounded work and clean shutdown."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("9. **Bounded work and clean shutdown**", readme)
        for decl in (
            "local MAX_SCAN_INSTANCES = 5000", "local MAX_SCAN_SECONDS = 2",
            "local MAX_GLOBAL_KEYS = 2000", "local MAX_CALL_ARGS = 16",
            "local MAX_REMOTES = 128", "local MAX_OUTCOME_MONITORS = 16",
            "local MAX_SESSIONS = 60", "local MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024",
        ):
            self.assertEqual(SOURCE.count(decl), 1, decl)
        self.assertIn("monitorSeconds = 4,", SOURCE)
        self.assertIn("MAX = 200,", SOURCE)
        scan = section("-- 12. Local scan probes (read-only)", "-- 13. GUI")
        self.assertGreaterEqual(scan.count("scanBudgetSpent(startedAt, checked)"), 5)
        self.assertGreaterEqual(scan.count("scanStopReason()"), 5)
        compat = section("local function runCompat()", "-- 4. sUNC shape check")
        self.assertIn("if checked >= MAX_SCAN_INSTANCES then", compat)
        outcomes = section("function Outcomes.startMonitor", "-- 9. Behavioral profiler")
        self.assertIn("local maxAttempts = math.ceil(Outcomes.monitorSeconds / 0.2) + 1", outcomes)
        self.assertIn("if #Outcomes.entries > Outcomes.MAX then table.remove(Outcomes.entries, 1) end", outcomes)
        prof = section("local function recordCall(remoteName, method, args, caller)", "local function callstackTrace()")
        self.assertIn("local bucket = Profiler.remoteKinds >= MAX_REMOTES", prof)
        self.assertIn("elseif p.shapeKinds < 64 then", prof)
        self.assertIn("elseif p.callerKinds < 64 then", prof)
        idle = section("local function waitForIdle(timeoutSeconds)", "local probes = {")
        self.assertIn("local maxAttempts = math.ceil(limit / 0.05) + 1", idle)
        self.assertIn("attempts < maxAttempts and os.clock() < deadline", idle)
        close = section("closeBtn.MouseButton1Click:Connect", "-- 16. Kickoff")
        self.assertIn("if not waitForIdle(10) then", close)
        self.assertIn("Close timed out while work was still stopping; click Close again", close)
        self.assertIn("closePending = false", close)
        self.assertIn('closeBtn.Text = "Close"', close)
        kickoff = section("-- 16. Kickoff", "")
        self.assertIn("if not waitForIdle(10) then", kickoff)

    def test_safety_invariant_10_read_only_or_presence_only_executor_apis(self) -> None:
        """Safety invariant 10: Read-only or presence-only executor APIs."""
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("10. **Read-only or presence-only executor APIs**", readme)
        code = strip_lua(SOURCE)
        for name in ("getscriptbytecode", "getreg", "getgc", "getloadedmodules"):
            self.assertIsNone(re.search(r"\b" + name + r"\b", code), name)
        self.assertEqual(len(re.findall(r"\bgetscriptclosure\b", code)), 2)
        self.assertIn("type(getscriptclosure) ==", code)
        scripts = section("local function probe_scripts()", "local function probe_character()")
        self.assertIn('if okC and type(fn) == "function" then', scripts)
        self.assertIn("local kw2 = anyMatch(fnSrc, SIG.source)", scripts)
        self.assertNotIn("fn(", scripts)
        self.assertNotIn("fnSrc(", scripts)
        compat = section("local function runCompat()", "local sUNC = {")
        self.assertIn("local ok, src = pcall(decompile, d)", compat)
        self.assertNotIn("src(", compat)
        hooks = section("local function probe_hooks()", "local function probe_remotes()")
        self.assertIn("local dsrc = safe(decompile, fn)", hooks)
        self.assertIn("local kw = anyMatch(dsrc, SIG.source)", hooks)
        self.assertNotIn("dsrc(", hooks)
        conns = section("local function probe_connections()", "local function probe_behavioral()")
        self.assertIn("local ok, conns = pcall(getconnections, t.signal)", conns)
        self.assertNotIn("Disconnect", conns)
        sunc = section("local function runSUNC()", "-- 5. Candidate fingerprints")
        for name in ("getscriptbytecode", "getreg", "getgc", "getloadedmodules"):
            self.assertIn('"' + name + '"', sunc)

    def test_readme_numbers_match_source_constants(self) -> None:
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn('Score bands are 0–14 "No scored signals", 15–34 "Low signals", 35–59 "Some signals", 60–84 "Many signals", and 85–100 "Numerous signals".', readme)
        bands = section("local function threatBand(s)", "local function renderRecommendations()")
        for snippet in (
            'if s < 15 then return "No scored signals"',
            'elseif s < 35 then return "Low signals"',
            'elseif s < 60 then return "Some signals"',
            'elseif s < 85 then return "Many signals"',
            'else return "Numerous signals"',
        ):
            self.assertIn(snippet, bands)
        self.assertIn("local SCHEMA = 8", SOURCE)
        self.assertIn("local LEGACY_SCHEMA = 7", SOURCE)
        self.assertIn("Saved schema 7 and schema 8 snapshots are accepted.", readme)
        self.assertIn("ACProbe_v8_compat_", readme)
        caps = {
            "MAX_SESSIONS": 60, "MAX_REPUTATION": 2000, "MAX_BASELINE": 2000,
            "MAX_FINDING_TEXT": 2048, "MAX_FINDINGS_PER_CATEGORY": 500,
            "MAX_FINDING_COUNT": 1000000, "MAX_REMOTE_NAME": 255,
            "MAX_SCRIPT_PATH": 1024, "MAX_KEY_LENGTH": 4096, "MAX_WEIGHT": 10000,
            "MAX_REASON_TEXT": 500, "MAX_KICK_TEXT": 500, "MAX_ACCOUNT_TEXT": 64,
            "MAX_EXECUTOR_TEXT": 100, "MAX_SUNC_TEXT": 32,
            "MAX_OUTCOME_CONSEQUENCES": 16, "MAX_REMOTES": 128,
            "MAX_OUTCOME_MONITORS": 16, "MAX_SCAN_INSTANCES": 5000,
            "MAX_SCAN_SECONDS": 2, "MAX_GLOBAL_KEYS": 2000, "MAX_CALL_ARGS": 16,
        }
        for name, value in caps.items():
            match = re.search(r"^local " + name + r" = ([0-9]+)$", SOURCE, re.M)
            self.assertIsNotNone(match, name)
            self.assertEqual(int(match.group(1)), value, name)
        self.assertIn("local MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024", SOURCE)
        self.assertEqual(2 * 1024 * 1024, 2097152)
        for phrase in (
            "2,097,152 bytes (2 MiB)", "limit 2097152",
            "larger than 2097152 bytes", "above 2 MiB", "saved snapshot files at 2 MiB",
        ):
            self.assertIn(phrase, readme)
        auto = section("-- 14. AutoProbe (explicitly confirmed", "-- 15. Runner + Live + Buttons")
        for snippet in (
            "function(value) return value * 1.2 end, 2",
            "function(value) return value * 1.5 end, 2",
            "function(value) return value + 3 end, 2",
            "task.wait(0.5)",
        ):
            self.assertIn(snippet, auto)
        for snippet in (
            "WalkSpeed +20%, JumpPower +50%, HipHeight +3, 2 s each",
            "probeArmedUntil = os.clock() + 5", "wipeArmedUntil = os.clock() + 3",
            "monitorSeconds = 4", "Magnitude > 15", "waitForIdle(10)",
        ):
            self.assertIn(snippet, SOURCE)
        self.assertIn("MAX_FINDING_INDEX = MAX_FINDINGS_PER_CATEGORY * #CATEGORIES", SOURCE)
        cats = re.search(r"local CATEGORIES = \{([^}]*)\}", SOURCE).group(1)
        self.assertEqual(len(re.findall(r'"[^"]+"', cats)), 8)
        self.assertIn("4,000 keys (500 per category across 8 categories)", readme)
        tabs = re.search(r"local tabs = \{([^}]*)\}", SOURCE).group(1)
        self.assertEqual(len(re.findall(r'"[^"]+"', tabs)), 10)
        self.assertEqual(len(re.findall(r"= makeButton\(", SOURCE)), 6)
        self.assertEqual(len(re.findall(r"^--\s+(\d+)\)", SOURCE[:SOURCE.index("local MAX_FINDINGS_PER_CATEGORY")], re.M)), 16)
        self.assertEqual(len(re.findall(r"^-- =+\n-- (\d+)\.", SOURCE, re.M)), 16)
        self.assertIn("16 sections", readme)
        self.assertIn("six bottom controls", readme)
        self.assertIn("six buttons", readme)

    def test_top_level_helpers_are_declared_before_use(self) -> None:
        section5 = section("-- 5. Candidate fingerprints", "local FingerprintDB = {")
        self.assertIn("local Reputation, Baseline, findingKey", section5)
        self.assertIn("Forward declarations: section 7 assigns these", section5)
        for declaration in (
            "Reputation = {entries = {}}",
            "Baseline = {}  -- set of keys marked baseline (excluded from score)",
            "findingKey = function(cat, entry)",
        ):
            self.assertIn(declaration, SOURCE)
        self.assertNotIn("local Reputation = {entries = {}}", SOURCE)
        self.assertNotIn("local Baseline = {}", SOURCE)
        self.assertNotIn("local function findingKey(", SOURCE)
        evidence = section("local function fingerprintEvidence()", "local function scoreFingerprint(")
        self.assertIn('findingKey("remotes", e)', evidence)
        self.assertIn("Baseline[key]", evidence)
        self.assertIn("Reputation.Get(key)", evidence)
        for snippet in (
            "Forward declaration: AutoProbe is assigned in section 14",
            "Forward declaration: renderAll is assigned after the renderers below.",
            "Forward declaration: stopLive is assigned in section 15",
            "Forward declarations: Outcomes is assigned in section 8 and Arch in section 10.",
        ):
            self.assertIn(snippet, SOURCE)

    def test_repository_files_gitignore_and_todo_order(self) -> None:
        root = Path(__file__).resolve().parents[1]
        actual = set()
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if rel.parts[0] == ".git" or "__pycache__" in rel.parts or rel.suffix in (".pyc", ".pyo"):
                continue
            actual.add(rel.as_posix())
        expected = {"main.lua", "README.md", "Todo.md", ".gitignore", "tests/test_review_regressions.py", "tests/test_source_helpers.py"}
        self.assertEqual(actual, expected)
        readme = (root / "README.md").read_text(encoding="utf-8")
        files_section = readme[readme.index("## Repository files\n"):readme.index("## Development checks")]
        listed = set(re.findall(r"`([^`]+)`", files_section))
        self.assertEqual(listed, actual)
        ignore = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
        for pattern in ("__pycache__/", "*.py[cod]", ".pytest_cache/", "*.tmp", "*.log", "*.patch", ".DS_Store"):
            self.assertIn(pattern, ignore)
        self.assertTrue(fnmatch.fnmatch("scratch.tmp", "*.tmp"))
        self.assertTrue(fnmatch.fnmatch("run.log", "*.log"))
        self.assertTrue(fnmatch.fnmatch("fix.patch", "*.patch"))
        todo = (root / "Todo.md").read_text(encoding="utf-8")
        open_at = todo.index("## Open runtime validation")
        completed_at = todo.index("## Completed")
        self.assertLess(open_at, completed_at)
        self.assertEqual(todo[open_at:completed_at].count("- [ ]"), 5)
        self.assertNotIn("- [ ]", todo[completed_at:])
        self.assertLess(todo.index("### Eighth-round fixes"), todo.index("- [x] Require a two-click confirmation"))
        for item in ("first-run README section", "troubleshooting entries", "Confirm probe", "Confirm wipe", "remainder row", "README repository file list"):
            self.assertIn(item, todo)


if __name__ == "__main__":
    unittest.main()
