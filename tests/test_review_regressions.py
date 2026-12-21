"""Source-level regression checks for the standalone Roblox Luau script.

These tests guard reviewed safety/correctness invariants without requiring Roblox.
They are intentionally source-contract tests, not a substitute for an authorized runtime test.
"""
from pathlib import Path
import re
import unittest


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
        guard = section("local globalEnv", "-- Primitives")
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
        self.assertNotIn('"ACProbe_v7.tmp"', file_test)

    def test_live_hook_is_opt_in_and_pause_detaches(self) -> None:
        startup = section("-- Kickoff", "")
        self.assertNotIn("installProfilerHook()", startup)
        live = section("local function startLive()", "runBtn.MouseButton1Click")
        self.assertIn("installProfilerHook()", live)
        stop_live = section("stopLive = function()", "runBtn.MouseButton1Click")
        self.assertIn("detachProfilerHook()", stop_live)
        self.assertIn("Profiler.detachFailed", live)

    def test_probe_cancels_and_always_attempts_conditional_cleanup(self) -> None:
        probe = section("-- AutoProbe (explicitly confirmed", "-- Runner + Live + Buttons")
        self.assertIn("AutoProbe.cancelRequested", probe)
        self.assertIn("pcall(teardown)", probe)
        self.assertIn("current ~= probeValue", probe)
        self.assertIn("player.Character ~= char", probe)
        self.assertIn("remote calls during observation window (not attributed)", probe)
        self.assertNotIn("riskyEnabled", probe)
        self.assertNotIn("Noclip", probe)

    def test_close_waits_for_cleanup_before_detaching(self) -> None:
        close = section("closeBtn.MouseButton1Click:Connect", "-- Kickoff")
        self.assertIn("AutoProbe.cancelRequested = true", close)
        self.assertIn("while AutoProbe.running or running or startupRunning", close)
        self.assertIn("local detached = stopLive()", close)
        self.assertIn("clearLoadedGuard()", close)

    def test_outcomes_are_not_scored_as_causal_evidence(self) -> None:
        outcomes = section("function Outcomes.startMonitor", "-- Behavioral profiler")
        self.assertIn("not shutdownRequested", outcomes)
        self.assertNotIn('push("remotes"', outcomes)

    def test_wipe_clears_session_state_and_invalidates_pending_outcomes(self) -> None:
        wipe = section("wipeBtn.MouseButton1Click:Connect", "local closePending")
        self.assertIn("Outcomes.generation = Outcomes.generation + 1", wipe)
        self.assertIn("currentSession.findingsByKey = {}", wipe)
        self.assertIn('fileDeleted and "Wiped" or "Memory only"', wipe)

    def test_saved_data_is_schema_checked_and_outcomes_are_restored(self) -> None:
        persist = section("local function persistLoad()", "-- Client-visible changes observed near name-matched calls")
        self.assertIn("data.schema ~= SCHEMA", persist)
        self.assertIn("data.schema ~= LEGACY_SCHEMA", persist)
        self.assertIn("data.placeId ~= game.PlaceId", persist)
        self.assertIn("#content > 2 * 1024 * 1024", persist)
        self.assertIn("loaded.outcomes", persist)
        self.assertIn("table.insert(Outcomes.entries", persist)

    def test_reputation_and_baseline_recompute_from_raw_finding_state(self) -> None:
        classification = section("local function applyFindingState", "local function push(")
        self.assertIn('class == "confirmed_benign"', classification)
        self.assertIn('weight, level = 0, "ok"', classification)
        self.assertIn("e.rawWeight", classification)
        detections = section("local function renderDetections()", "local function renderProbes()")
        self.assertIn("UserInputService:IsKeyDown", detections)
        self.assertIn("Baseline[key] = not Baseline[key] or nil", detections)
        self.assertIn("saveNow()", detections)
        self.assertIn('Reputation.Get(key) == "confirmed_benign"', detections)

    def test_fingerprint_confidence_matches_documented_thresholds(self) -> None:
        self.assertIn('Fingerprint.confidence = "high"', SOURCE)
        self.assertIn("top.ratio >= 0.8 and top.matched >= 3", SOURCE)
        self.assertIn("top.ratio >= 0.5 and top.matched >= 2", SOURCE)
        self.assertNotIn("fp=fp", SOURCE)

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
        self.assertIn("while liveOn and generation == liveGeneration and not shutdownRequested do", live)
        stop_live = section("stopLive = function()", "runBtn.MouseButton1Click")
        self.assertIn("liveGeneration = liveGeneration + 1", stop_live)
        self.assertIn('detached and "Live: Paused" or "Detach failed"', stop_live)
        install = section("local function installProfilerHook()", "local function detachProfilerHook()")
        self.assertIn("Profiler.installed or Profiler.detachFailed", install)
        self.assertIn("not hasNamecallMethod", install)
        self.assertIn("if not relocked then", install)
        self.assertIn("rollbackRelocked", install)
        self.assertIn("Profiler.installed, Profiler.detachFailed = true, true", install)
        self.assertIn('hasNamecallMethod = type(getnamecallmethod) == "function"', SOURCE)

    def test_probe_restoration_is_verified_and_applied_after_write(self) -> None:
        probe = section("local function runPropertyProbe(", "local function runAutoProbes()")
        self.assertLess(probe.index("target[property] = probeValue"), probe.index("applied = true"))
        self.assertIn('if current ~= probeValue then return true, "value changed independently; preserved" end', probe)
        self.assertIn("could not verify restored value", probe)
        self.assertIn("restore did not hold", probe)
        self.assertIn("player.Character ~= char or target.Parent ~= char", probe)

    def test_probe_observation_is_not_scored_and_live_is_detached(self) -> None:
        probe = section("-- AutoProbe (explicitly confirmed", "-- Runner + Live + Buttons")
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
        self.assertIn('fileDeleted and "Wiped" or "Memory only"', wipe)
        delete = section("local function persistDelete()", "local function isFiniteNumber")
        self.assertIn('if not features.file_io then return false, "file I/O unavailable" end', delete)

    def test_schema_7_to_8_merge_rules_and_caps(self) -> None:
        self.assertIn("local SCHEMA = 8", SOURCE)
        self.assertIn("local LEGACY_SCHEMA = 7", SOURCE)
        self.assertIn("local MAX_SESSIONS = 60", SOURCE)
        snapshot = section("local function buildSnapshot()", "local function saveNow()")
        self.assertIn("schema=SCHEMA", snapshot)
        self.assertIn("if #hist > MAX_SESSIONS then", snapshot)
        self.assertIn("outcomes=Outcomes.serialise()", snapshot)
        merge = section("local function mergeLoaded(loaded)", "-- Client-visible changes observed near name-matched calls")
        self.assertIn("loaded.schema ~= SCHEMA and loaded.schema ~= LEGACY_SCHEMA", merge)
        self.assertIn("loaded.placeId ~= game.PlaceId", merge)
        self.assertIn("#loaded.sessions - (MAX_SESSIONS - 1) + 1", merge)
        self.assertIn("not seenSessions[s.id]", merge)
        self.assertIn("appendUnique(ex.sessions, savedStringList(e.sessions, 60, 128), 60)", merge)
        self.assertIn("appendUnique(ex.accounts, savedStringList(e.accounts, 60, 64), 60)", merge)
        self.assertIn('SEV[e.rawLevel] and e.rawLevel or (SEV[e.level] and e.level or "info")', merge)
        self.assertIn("while #Outcomes.entries > Outcomes.MAX do", merge)

    def test_storage_path_and_gui_parent_fallback(self) -> None:
        storage = section("local STORAGE_FOLDER", "local function buildSnapshot()")
        self.assertIn('local STORAGE_FOLDER = "ACProbeV7"', storage)
        self.assertIn('STORAGE_FOLDER .. "/" .. tostring(game.PlaceId) .. ".json"', storage)
        self.assertIn('"ACProbe_" .. tostring(game.PlaceId) .. ".json"', storage)
        gui = section('local screenGui = Instance.new("ScreenGui")', 'local main = Instance.new("Frame")')
        self.assertIn('if type(gethui) == "function" then parent = gethui() end', gui)
        self.assertIn('if not parent then parent = game:GetService("CoreGui") end', gui)
        self.assertIn('if not parent then error("no GUI parent available") end', gui)

    def test_close_marks_session_closed_after_detach(self) -> None:
        close = section("closeBtn.MouseButton1Click:Connect", "-- Kickoff")
        self.assertIn('currentSession.endReason = "closed"', close)
        self.assertIn("currentSession.ended = os.time()", close)
        self.assertLess(close.index("local detached = stopLive()"), close.index("if not detached then"))
        self.assertLess(close.index("if not detached then"), close.index('currentSession.endReason = "closed"'))
        self.assertLess(close.index('currentSession.endReason = "closed"'), close.rindex("saveNow()"))


if __name__ == "__main__":
    unittest.main()
