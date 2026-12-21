-- Anticheat Probe v7 — client-side diagnostics for authorized test environments.
-- Read-only by default. Live observation and temporary character probes require explicit action.
--
-- Map (in file order; each section below has a matching boxed marker):
--  1) Primitives — executor function fallbacks used by every later section
--  2) Executor identity (compact) — name, version, OS guess, and evidence
--  3) Compat (execution-based) — feature checks; sets `features`
--  4) sUNC shape check — presence-only audit of executor function names
--  5) Candidate fingerprints — equal-weight keyword markers, heuristic only
--  6) Local hook visibility heuristics — local `__namecall`/debug inspection
--  7) Findings + reputation + persistence — bounded state, snapshot save/load/merge
--  8) Client-visible changes — outcomes watched near monitored calls
--  9) Behavioral profiler — Live `__namecall` observer and call records
-- 10) Architecture classifier — signal summary from findings and profiles
-- 11) Recommendation engine — next-step text derived from the above
-- 12) Local scan probes (read-only) — hooks, remotes, scripts, character, attributes, tags, connections, behavioral
-- 13) GUI — window, tabs, rows, and per-tab renderers
-- 14) AutoProbe — two-click property probes with conditional cleanup
-- 15) Runner + Live + Buttons — scan loop, Live lifecycle, button handlers
-- 16) Kickoff — load guard, startup checks, first scan

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local CollectionService = game:GetService("CollectionService")
local HttpService = game:GetService("HttpService")
local UserInputService = game:GetService("UserInputService")
local player = Players.LocalPlayer

-- No-network rule: this script makes no HTTP requests and loads no remote content.
-- HttpService is used only for local JSONEncode/JSONDecode; sUNC names are checked with type() only.
local SCHEMA = 8
local LEGACY_SCHEMA = 7
local MAX_SESSIONS = 60
local MAX_REPUTATION = 2000
local MAX_BASELINE = 2000
local MAX_FINDING_TEXT = 2048
local MAX_FINDINGS_PER_CATEGORY = 500
local MAX_FINDING_COUNT = 1000000
local MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024
local MAX_REMOTE_NAME = 255
local MAX_SCRIPT_PATH = 1024
local MAX_KEY_LENGTH = 4096
local MAX_WEIGHT = 10000
local MAX_REASON_TEXT = 500
local MAX_KICK_TEXT = 500
local MAX_SESSION_ID = 128
local MAX_ACCOUNT_TEXT = 64
local MAX_EXECUTOR_TEXT = 100
local MAX_SUNC_TEXT = 32
local MAX_OUTCOME_CONSEQUENCES = 16
local MAX_OUTCOME_TEXT = 300
local MAX_TIMESTAMP = 4102444800
local MAX_REMOTES = 128
local MAX_OUTCOME_MONITORS = 16
local MAX_SCAN_INSTANCES = 5000
local MAX_SCAN_SECONDS = 2
local MAX_GLOBAL_KEYS = 2000
local MAX_CALL_ARGS = 16
local compatTempLeftover = nil
local function safe(fn, ...)
    local ok, result = pcall(fn, ...)
    if ok then return result end
    return nil
end
local globalEnv = type(getgenv) == "function" and safe(getgenv) or nil
if type(globalEnv) ~= "table" then globalEnv = nil end
local function hasExistingProbeGui()
    local roots = {}
    local function addRoot(root) if root then roots[#roots+1] = root end end
    if type(gethui) == "function" then addRoot(safe(gethui)) end
    addRoot(safe(function() return game:GetService("CoreGui") end))
    addRoot(safe(function() return player:FindFirstChildOfClass("PlayerGui") end))
    if #roots == 0 then return nil end
    local failed = false
    for _, root in ipairs(roots) do
        local children = safe(function() return root:GetChildren() end)
        if type(children) ~= "table" then
            failed = true
        else
            local checked = 0
            for _, child in ipairs(children) do
                if checked >= MAX_SCAN_INSTANCES then break end
                checked = checked + 1
                local name = safe(function() return child.Name end)
                if type(name) == "string" and name:sub(1, #"ACProbeV7_") == "ACProbeV7_" then return true end
            end
        end
    end
    if failed then return nil end
    return false
end
local existingGuard = type(globalEnv) == "table" and globalEnv.ACProbeV7Loaded or nil
if type(existingGuard) == "table" and existingGuard.active == true then return end
if existingGuard == true then
    local hasGui = hasExistingProbeGui()
    if hasGui ~= false then return end
    pcall(function() globalEnv.ACProbeV7Loaded = nil end)
end
local loadedMarker = {active=true, startedAt=os.time()}
local function clearLoadedGuard()
    if type(globalEnv) == "table" and globalEnv.ACProbeV7Loaded == loadedMarker then
        pcall(function() globalEnv.ACProbeV7Loaded = nil end)
    end
end

-- ============================================================
-- 1. Primitives — executor function fallbacks used by every later section
-- ============================================================
-- Each fallback is type-checked; a missing or non-function API becomes nil or a safe stub.
local getrawmt          = type(getrawmetatable) == "function" and getrawmetatable
    or (debug and type(debug.getmetatable) == "function" and debug.getmetatable or nil)
local newcclosure       = type(newcclosure) == "function" and newcclosure or function(f) return f end
local setclipboard      = type(setclipboard) == "function" and setclipboard
    or (type(toclipboard) == "function" and toclipboard
    or (syn and type(syn.write_clipboard) == "function" and syn.write_clipboard or nil))
local hasNamecallMethod = type(getnamecallmethod) == "function"
local getnamecallmethod = hasNamecallMethod and getnamecallmethod or function() return nil end
local decompile         = type(decompile) == "function" and decompile
    or (syn and type(syn.decompile) == "function" and syn.decompile or nil)

-- ============================================================
-- 2. Executor identity (compact) — name, version, OS guess, and evidence
-- ============================================================
local Executor = {name="Unknown", version="?", os="unknown", confidence="low", evidence={}}
local function detectExecutor()
    local i = {name="Unknown", version="?", os="unknown", confidence="low", evidence={}}
    if type(identifyexecutor) == "function" then
        local ok, n, v = pcall(identifyexecutor)
        if ok and type(n) == "string" then
            i.name, i.version, i.confidence = n, tostring(v or "?"), "high"
            table.insert(i.evidence, "identifyexecutor() -> " .. n)
        elseif not ok then
            table.insert(i.evidence, "identifyexecutor() failed; using fallback detection")
        end
    end
    if i.name == "Unknown" and type(getexecutorname) == "function" then
        local n = safe(getexecutorname)
        if type(n) == "string" then i.name, i.confidence = n, "high"
            table.insert(i.evidence, "getexecutorname() -> " .. n) end
    end
    local genv = globalEnv or {}
    for _, s in ipairs({
        {"Opiumware", function() return opiumware ~= nil or (genv and genv.Opiumware) end},
        {"MacSploit", function() return macsploit ~= nil end},
        {"Synapse X", function() return syn and syn.protect_gui end},
        {"Script-Ware", function() return ScriptWare ~= nil end},
        {"KRNL", function() return (genv.KRNL_LOADED or KRNL_LOADED) ~= nil end},
        {"Fluxus", function() return fluxus ~= nil end},
        {"Hydrogen", function() return (h2 or Hydrogen) ~= nil end},
        {"Solara", function() return solara ~= nil end},
        {"Wave", function() return wave ~= nil end},
        {"Arceus X", function() return ArceusX ~= nil end},
    }) do
        if safe(s[2]) then
            if i.name == "Unknown" then i.name, i.confidence = s[1], "medium" end
            table.insert(i.evidence, "global: " .. s[1])
        end
    end
    local l = i.name:lower()
    if l:find("opium") or l:find("macsploit") or l:find("hydrogen") or l:find("ios") then i.os = "macOS / iOS"
    elseif l:find("synapse") or l:find("krnl") or l:find("fluxus") then i.os = "Windows" end
    return i
end
Executor = detectExecutor()

-- ============================================================
-- 3. Compat (execution-based) — feature checks; sets `features`
-- ============================================================
local Compat = {results={}, passed=0, failed=0, total=0, score=0, earned=0, possible=0}
local features = {}

local function runCompat()
    local tests = {
        {"identifyexecutor", "identity", 0, function()
            if type(identifyexecutor) ~= "function" then return false, "missing" end
            local ok, n = pcall(identifyexecutor)
            return ok and type(n) == "string", tostring(n)
        end},
        {"getgenv", "env", 3, function()
            if type(getgenv) ~= "function" then return false, "missing" end
            local env = safe(getgenv)
            if type(env) ~= "table" then return false, "non-table" end
            local k = "__acp_" .. math.random(1e6)
            env[k] = 1; local rb = env[k]; env[k] = nil
            return rb == 1, "read/write ok"
        end},
        {"getrawmetatable+setreadonly", "meta", 5, function()
            if type(getrawmt) ~= "function" or type(setreadonly) ~= "function" then return false, "missing" end
            local mt = safe(getrawmt, game)
            if type(mt) ~= "table" then return false, "no game mt" end
            if not pcall(setreadonly, mt, false) then return false, "unlock failed" end
            local relocked = pcall(setreadonly, mt, true)
            if not relocked then return false, "relock failed" end
            return true, "metatable control"
        end},
        {"hookfunction", "hook", 4, function()
            if type(hookfunction) ~= "function" then return false, "missing" end
            local t = function(x) return x end
            local ok, orig = pcall(hookfunction, t, function(x) return x * 10 end)
            if not ok then return false, "hook threw" end
            local r = t(5); pcall(hookfunction, t, orig)
            return r == 50, "r=" .. tostring(r)
        end},
        {"hookmetamethod", "hook", 3, function()
            if type(hookmetamethod) ~= "function" then return false, "missing" end
            local obj = setmetatable({}, {__index = function() return "orig" end})
            local ok, orig = pcall(hookmetamethod, obj, "__index", function() return "hooked" end)
            if not ok then return false, "threw" end
            local r = obj.x; pcall(hookmetamethod, obj, "__index", orig)
            return r == "hooked", "works"
        end},
        {"getconnections", "signal", 3, function()
            if type(getconnections) ~= "function" then return false, "missing" end
            local conn = RunService.Heartbeat:Connect(function() end)
            local waitOk, waitErr = pcall(task.wait)
            local ok, list = pcall(getconnections, RunService.Heartbeat)
            local disconnectOk, disconnectErr = pcall(function() conn:Disconnect() end)
            if not disconnectOk then return false, "disconnect failed: " .. tostring(disconnectErr) end
            if not waitOk then return false, "wait failed: " .. tostring(waitErr) end
            if not ok or type(list) ~= "table" then return false, "threw" end
            return #list > 0, "count=" .. #list
        end},
        {"file I/O", "file", 4, function()
            if type(readfile) ~= "function" or type(writefile) ~= "function" then return false, "missing read/write" end
            if type(isfile) ~= "function" then return false, "isfile unavailable; safe file test skipped" end
            local prefix = ""
            if type(isfolder) == "function" and type(makefolder) == "function" then
                local folderOk, exists = pcall(isfolder, "ACProbeV7")
                local ready = folderOk and exists == true
                if not ready then
                    local made = pcall(makefolder, "ACProbeV7")
                    local checked, existsAfter = pcall(isfolder, "ACProbeV7")
                    ready = made and checked and existsAfter == true
                end
                if ready then prefix = "ACProbeV7/" end
            end
            local p
            for attempt = 1, 5 do
                local candidate = prefix .. string.format("ACProbe_v%d_compat_%d_%d_%d.tmp",
                    SCHEMA, os.time(), math.random(1, 1000000000), attempt)
                local exists = safe(isfile, candidate)
                if exists == false then p = candidate; break end
            end
            if not p then return false, "could not reserve a unique temporary path" end
            local c = "t" .. math.random(1, 1000000000)
            local writeOk = pcall(writefile, p, c)
            if not writeOk then
                if type(delfile) == "function" and safe(isfile, p) == true then pcall(delfile, p) end
                if safe(isfile, p) == true then compatTempLeftover = p end
                return false, "write threw"
            end
            local rb = safe(readfile, p)
            local cleaned = false
            if type(delfile) == "function" and safe(isfile, p) == true then
                pcall(delfile, p)
                cleaned = safe(isfile, p) == false
            end
            if not cleaned and safe(isfile, p) == true then compatTempLeftover = p end
            if rb ~= c then return false, "mismatch" end
            return true, cleaned and "roundtrip ok; temporary file removed"
                or "roundtrip ok; unique temporary file remains"
        end},
        {"decompile", "script", 3, function()
            if type(decompile) ~= "function" then return false, "missing" end
            local descOk, descs = pcall(function() return game:GetDescendants() end)
            if not descOk or type(descs) ~= "table" then
                return false, "scan failed: " .. tostring(descs)
            end
            local checked, skipped, firstErr = 0, 0, nil
            for _, d in ipairs(descs) do
                if checked >= MAX_SCAN_INSTANCES then
                    return false, "stopped after " .. checked .. " instances; remaining descendants skipped"
                end
                checked = checked + 1
                local itemOk, isLocal = pcall(function() return d:IsA("LocalScript") end)
                if not itemOk then
                    skipped = skipped + 1
                    firstErr = firstErr or tostring(isLocal)
                elseif isLocal then
                    local ok, src = pcall(decompile, d)
                    if ok and type(src) == "string" and #src > 0 then
                        local suffix = skipped > 0 and ("; " .. skipped .. " instance(s) skipped") or ""
                        return true, "ok (" .. #src .. " chars" .. suffix .. ")"
                    end
                end
            end
            if skipped > 0 then return false, "no testable; " .. skipped .. " instance(s) skipped: " .. tostring(firstErr) end
            return false, "no testable"
        end},
        {"debug.getinfo", "reflection", 3, function()
            if not debug or type(debug.getinfo) ~= "function" then return false, "missing" end
            local info = safe(debug.getinfo, 1, "Sl")
            if not info then return false, "returned nil" end
            return true, "source=" .. tostring(info.source):sub(1, 20)
        end},
        {"setclipboard", "io", 1, function() return type(setclipboard) == "function", "available" end},
    }
    Compat.results = {}
    local pw, tw = 0, 0
    for _, t in ipairs(tests) do
        local ran, passed, detail = pcall(t[4])
        local ok = ran and passed == true
        table.insert(Compat.results, {name=t[1], cat=t[2], weight=t[3], ok=ok,
            msg=ran and tostring(detail or passed) or ("threw: " .. tostring(passed))})
        tw = tw + t[3]; if ok then pw = pw + t[3] end
        task.wait()
    end
    Compat.passed, Compat.failed, Compat.total = 0, 0, #Compat.results
    for _, r in ipairs(Compat.results) do
        if r.ok then Compat.passed = Compat.passed + 1 else Compat.failed = Compat.failed + 1 end
    end
    Compat.earned, Compat.possible = pw, tw
    Compat.score = tw > 0 and math.floor(pw / tw * 100) or 0
    for k in pairs(features) do features[k] = false end
    for _, r in ipairs(Compat.results) do
        if r.ok then
            if r.name == "getrawmetatable+setreadonly" then features.getrawmetatable = true; features.setreadonly = true end
            if r.name == "getconnections" then features.getconnections = true end
            if r.name == "getgenv" then features.getgenv = true end
            if r.name == "decompile" then features.decompile = true end
            if r.name == "file I/O" then features.file_io = true end
            if r.name == "debug.getinfo" then features.debug_getinfo = true end
            if r.name == "hookfunction" then features.hookfunction = true end
            if r.name == "setclipboard" then features.setclipboard = true end
        end
    end
end

-- ============================================================
-- 4. sUNC shape check — presence-only audit of executor function names
-- ============================================================
local sUNC = {present={}, missing={}, count=0, total=0}
local function runSUNC()
    -- Presence-only list: these names are checked with type(); the script never calls them here.
    local names = {
        "getgenv","getrenv","getreg","getrawmetatable","setreadonly","isreadonly",
        "hookfunction","hookmetamethod","getnamecallmethod","newcclosure","checkcaller",
        "iscclosure","islclosure","clonefunction","getupvalue","setupvalue","getconstant",
        "setconstant","getconstants","getprotos","loadstring","identifyexecutor",
        "getexecutorname","getscriptclosure","getscriptbytecode","getloadedmodules",
        "getscripts","getconnections","firesignal","firetouchinterest","fireclickdetector",
        "fireproximityprompt","getinstances","getnilinstances","getgc","getcallbackvalue",
        "setcallbackvalue","gethiddenproperty","sethiddenproperty","readfile","writefile",
        "appendfile","isfile","isfolder","makefolder","delfile","deletefolder",
        "listfiles","getcustomasset","request","http_request","setclipboard",
        "setfpscap","getthreadidentity","setthreadidentity","Drawing",
    }
    local env = type(getfenv) == "function" and safe(getfenv) or nil
    if type(env) ~= "table" then env = nil end
    local globals = type(_G) == "table" and _G or {}
    sUNC.present = {}; sUNC.missing = {}
    for _, n in ipairs(names) do
        local ok = false
        if n == "Drawing" then ok = type(Drawing) == "table"
        else
            local value = env and env[n] or globals[n]
            ok = type(value) == "function"
        end
        if ok then table.insert(sUNC.present, n)
        else table.insert(sUNC.missing, n) end
    end
    sUNC.count, sUNC.total = #sUNC.present, #names
end

-- ============================================================
-- 5. Candidate fingerprints use equal-weight keyword markers; heuristic only. High: >=80% with at least 3 hits; medium: >=50% with at least 2 hits.
-- ============================================================
-- Evidence comes only from flagged (warn/fail) findings that are not baseline or confirmed benign:
-- remote names, script names, matched source keywords, and executor global names.
-- Forward declarations: section 7 assigns these; section 5 fingerprint evidence reads them at runtime.
local Reputation, Baseline, findingKey
local FingerprintDB = {
    known = {
        {name="Hyperion / Byfron", type="client integrity", approach="binary + server",
         markers={
             {kind="remote", kw="byfron"},
             {kind="remote", kw="hyperion"},
             {kind="source", kw="integritycheck"},
             {kind="source", kw="memoryintegrity"},
             {kind="source", kw="byfron"},
             {kind="global", kw="byfron"},
             {kind="script", kw="byfron"},
             {kind="script", kw="hyperion"},
         },
        },
        {name="Krampus", type="client-side hook", approach="metatable + server",
         markers={
             {kind="remote", kw="krampus"},
             {kind="script", kw="krampus"},
             {kind="source", kw="krampus"},
             {kind="remote", kw="detect"},
             {kind="remote", kw="sentry"},
         },
        },
        {name="Adonis AC (common)", type="client observer", approach="player-moderated",
         markers={
             {kind="remote", kw="adonis"},
             {kind="script", kw="adonis"},
             {kind="remote", kw="report"},
             {kind="remote", kw="exploiter"},
         },
        },
        {name="UMG / Universal Moderation Guard", type="client observer + report",
         approach="player-moderated",
         markers={
             {kind="script", kw="umg"},
             {kind="remote", kw="umg"},
             {kind="remote", kw="moderat"},
             {kind="source", kw="violation"},
         },
        },
        {name="AA / Anti-Anticheat (custom)", type="client-side hook",
         approach="movement + integrity",
         markers={
             {kind="remote", kw="aa_"},
             {kind="script", kw="aa_"},
             {kind="remote", kw="anticheat"},
         },
        },
        {name="Sirhurt-Internal", type="client-side hook + kick",
         approach="detect exploit globals",
         markers={
             {kind="script", kw="sirhurt"},
             {kind="source", kw="sirhurt"},
             {kind="source", kw="injectdetect"},
         },
        },
        {name="Generic Luau AC (movement)", type="client-side hook",
         approach="movement + physics validation",
         markers={
             {kind="remote", kw="walkspeedcheck"},
             {kind="remote", kw="speedcheck"},
             {kind="remote", kw="jumpcheck"},
             {kind="source", kw="walkspeedcheck"},
             {kind="source", kw="speedcheck"},
             {kind="source", kw="jumpcheck"},
         },
        },
        {name="Generic Luau AC (integrity)", type="client-side hook",
         approach="script integrity + GC scan",
         markers={
             {kind="remote", kw="integrity"},
             {kind="source", kw="getgc"},
             {kind="source", kw="getloadedmodules"},
         },
        },
        {name="Custom remote validator", type="server-side",
         approach="server-only, no client observer",
         markers={
             {kind="remote", kw="verify"},
             {kind="remote", kw="validate"},
         },
        },
    },
}

local findings, findingsIndex
local Fingerprint = {matches = {}, primary = nil, confidence = "low"}

local function joinEvidence(list)
    if #list == 0 then return "" end
    return "\n" .. table.concat(list, "\n") .. "\n"
end

local function fingerprintEvidence()
    local remotes, scripts, sources, globals = {}, {}, {}, {}
    for _, e in ipairs(findings.remotes or {}) do
        if e.level == "warn" or e.level == "fail" then
            local key = findingKey("remotes", e)
            if not Baseline[key] and Reputation.Get(key) ~= "confirmed_benign" then
                local name = type(e.remoteName) == "string" and e.remoteName or (e.text:match("^'([^']*)'") or "")
                remotes[#remotes+1] = name:lower()
            end
        end
    end
    for _, e in ipairs(findings.scripts or {}) do
        if e.level == "warn" or e.level == "fail" then
            local key = findingKey("scripts", e)
            if not Baseline[key] and Reputation.Get(key) ~= "confirmed_benign" then
                local srcKw = e.text:match("source matched '([^']*)'")
                if srcKw then
                    sources[#sources+1] = srcKw:lower()
                else
                    local prefix = e.text:match("^(.-) at ") or e.text
                    scripts[#scripts+1] = prefix:lower()
                end
            end
        end
    end
    if type(globalEnv) == "table" then
        local seen = 0
        for k in pairs(globalEnv) do
            if seen >= MAX_GLOBAL_KEYS then break end
            seen = seen + 1
            if type(k) == "string" then globals[#globals+1] = k:lower() end
        end
    end
    return {
        remote = joinEvidence(remotes),
        script = joinEvidence(scripts),
        source = joinEvidence(sources),
        global = joinEvidence(globals),
    }
end

local function scoreFingerprint(fp, ev)
    local matched, total = 0, 0
    local hits = {}
    for _, m in ipairs(fp.markers) do
        total = total + 1
        local hay = ev and ev[m.kind]
        if type(hay) == "string" and m.kw ~= "" and hay:find(m.kw, 1, true) then
            matched = matched + 1
            table.insert(hits, m.kind .. ":" .. m.kw)
        end
    end
    return matched, total, hits
end

local function classifyFingerprint()
    local ev = fingerprintEvidence()
    Fingerprint.matches = {}
    Fingerprint.primary, Fingerprint.confidence = nil, "low"
    for _, fp in ipairs(FingerprintDB.known) do
        local matched, total, hits = scoreFingerprint(fp, ev)
        if matched > 0 and total > 0 then
            table.insert(Fingerprint.matches, {
                name=fp.name, matched=matched, total=total, ratio=matched / total,
                hits=hits,
            })
        end
    end
    table.sort(Fingerprint.matches, function(a, b)
        if a.ratio ~= b.ratio then return a.ratio > b.ratio end
        return a.matched > b.matched
    end)
    -- Pick the best high-confidence candidate, else the best medium one; a 100% single-marker
    -- match must not hide a lower-ratio match that meets the documented hit thresholds.
    local high, medium = nil, nil
    for _, m in ipairs(Fingerprint.matches) do
        if not high and m.ratio >= 0.8 and m.matched >= 3 then high = m end
        if not medium and m.ratio >= 0.5 and m.matched >= 2 then medium = m end
    end
    local primary = high or medium
    if primary then
        Fingerprint.primary = primary
        Fingerprint.confidence = high and "high" or "medium"
    end
end

-- ============================================================
-- 6. Local hook visibility heuristics; these do not establish experience-side detection.
-- ============================================================
local Stealth = {tests = {}, score = 0, total = 0}

local function isC(fn)
    if type(fn) ~= "function" then return false end
    if type(iscclosure) == "function" then return iscclosure(fn) end
    if debug and debug.getinfo then
        local ok, info = pcall(debug.getinfo, fn)
        if ok and info then
            if info.what ~= "C" then return false end
            if debug.getupvalue then
                local ok2, _, v = pcall(debug.getupvalue, fn, 1)
                if ok2 and v ~= nil then return false end
            end
            return true
        end
    end
    return false
end

local function runStealth()
    Stealth.tests = {}
    local function add(name, ok, msg, weight)
        table.insert(Stealth.tests, {name=name, ok=ok, msg=msg, weight=weight})
    end
    -- 1. Inspect the current local __namecall implementation (heuristic only).
    local mt = features.getrawmetatable and safe(getrawmt, game) or nil
    if mt then
        local fn = rawget(mt, "__namecall")
        if type(fn) == "function" then
            add("Current __namecall implementation", isC(fn), isC(fn) and "native function" or "Lua function; heuristic only", 3)
        end
    else
        add("Current __namecall implementation", false, "cannot inspect (getrawmetatable failed)", 3)
    end
    -- 2. Do our upvalues reveal us?
    if mt then
        local fn = rawget(mt, "__namecall")
        if type(fn) == "function" and not isC(fn) and debug and debug.getupvalue then
            local revealing = 0
            local i = 1
            while i <= 10 do
                local ok, name = pcall(debug.getupvalue, fn, i)
                if not ok or name == nil then break end
                if type(name) == "string" and name:lower():find("acprobe") then revealing = revealing + 1 end
                i = i + 1
            end
            add("local observer marker", revealing == 0, revealing == 0 and "marker not found" or (revealing .. " local marker(s) found"), 2)
        end
    end
    -- 3. Is the AC hooking debug.getinfo?
    if debug and type(debug.getinfo) == "function" then
        local clean = isC(debug.getinfo) or safe(iscclosure, debug.getinfo) == true
        add("debug.getinfo implementation", clean, clean and "native function" or "Lua function; heuristic only", 3)
    end
    -- 4. Is the AC hooking checkcaller?
    if type(checkcaller) == "function" then
        local clean = isC(checkcaller)
        add("checkcaller implementation", clean, clean and "native function" or "Lua function; heuristic only", 2)
    end
    Stealth.score, Stealth.total = 0, 0
    for _, t in ipairs(Stealth.tests) do
        Stealth.total = Stealth.total + t.weight
        if t.ok then Stealth.score = Stealth.score + t.weight end
    end
end

-- ============================================================
-- 7. Findings + reputation + persistence — bounded state, snapshot save/load/merge
-- ============================================================
local sessionId = tostring(os.time()) .. "_" .. tostring(math.random(100000, 999999))
local currentSession = {
    id=sessionId, account=(tostring(player.Name or "?")):sub(1, MAX_ACCOUNT_TEXT), userId=player.UserId,
    placeId=game.PlaceId, started=os.time(),
    executor=(tostring(Executor.name or "Unknown")):sub(1, MAX_EXECUTOR_TEXT),
    executorVersion=(tostring(Executor.version or "?")):sub(1, MAX_EXECUTOR_TEXT),
    os=(tostring(Executor.os or "unknown")):sub(1, MAX_EXECUTOR_TEXT),
    compatScore=0, sUNC=(sUNC.count .. "/" .. sUNC.total):sub(1, MAX_SUNC_TEXT),
    findingCount=0, findingsByKey={}, scanComplete=false,
}
local shutdownRequested = false

findings, findingsIndex = {}, {}
local CATEGORIES = {"environment","hooks","remotes","scripts","character","attributes","connections","tags"}
local MAX_FINDING_INDEX = MAX_FINDINGS_PER_CATEGORY * #CATEGORIES
for _, c in ipairs(CATEGORIES) do findings[c] = {} end

Reputation = {entries = {}}
Baseline = {}  -- set of keys marked baseline (excluded from score)
local findingsVersion = 0  -- bumped whenever a finding's level or weight can change
local SEV = {skip=0, ok=1, info=2, warn=3, fail=4}

findingKey = function(cat, entry)
    return entry.key or (cat .. "|" .. entry.text)
end

local function countKeys(t)
    local n = 0
    for _ in pairs(t) do n = n + 1 end
    return n
end

function Reputation.Get(key)
    local e = Reputation.entries[key]
    return e and e.class or "unknown"
end

local function applyFindingState(e, key)
    local weight = type(e.rawWeight) == "number" and e.rawWeight or (e.weight or 0)
    if weight ~= weight then weight = 0 end
    local level = SEV[e.rawLevel] and e.rawLevel or (SEV[e.level] and e.level or "info")
    weight = math.max(0, math.min(MAX_WEIGHT, weight))
    if level == "ok" or level == "skip" then weight = 0 end
    local class = Reputation.Get(key)
    if class == "confirmed_ac" then
        weight, level = math.max(weight, 20), "fail"
    elseif class == "confirmed_benign" or class == "benign" then
        weight, level = 0, "ok"
    elseif class == "suspect" then
        weight = math.max(weight, 5)
        if (SEV[level] or 0) < SEV.warn then level = "warn" end
    end
    if Baseline[key] then weight = 0 end
    weight = math.max(0, math.min(MAX_WEIGHT, weight))
    e.weight, e.level = weight, level
    local sessionFinding = currentSession.findingsByKey[key]
    if sessionFinding then sessionFinding.weight, sessionFinding.level = weight, level end
    findingsVersion = findingsVersion + 1
end

function Reputation.Set(key, class, reason)
    local allowed = {suspect=true, confirmed_ac=true, confirmed_benign=true}
    if class == "unknown" then
        Reputation.entries[key] = nil
    elseif allowed[class] then
        if not Reputation.entries[key] and countKeys(Reputation.entries) >= MAX_REPUTATION then
            local oldestKey, oldestAt = nil, nil
            for k, v in pairs(Reputation.entries) do
                local at = type(v) == "table" and type(v.setAt) == "number" and v.setAt or 0
                if not oldestAt or at < oldestAt then oldestKey, oldestAt = k, at end
            end
            if oldestKey then Reputation.entries[oldestKey] = nil end
        end
        Reputation.entries[key] = {class=class, reason=type(reason) == "string" and reason:sub(1, MAX_REASON_TEXT) or "", setAt=os.time()}
    else
        return false
    end
    local finding = findingsIndex[key]
    if finding then applyFindingState(finding, key) end
    return true
end

local function push(cat, level, weight, text, extra)
    if not findings[cat] then findings[cat] = {} end
    text = tostring(text):sub(1, MAX_FINDING_TEXT)
    local key = cat .. "|" .. text
    local observedWeight = type(weight) == "number" and weight or 0
    local observedLevel = SEV[level] and level or "info"
    local extraRemote = extra and type(extra.remoteName) == "string" and extra.remoteName:sub(1, MAX_REMOTE_NAME) or nil
    local extraPath = extra and type(extra.scriptPath) == "string" and extra.scriptPath:sub(1, MAX_SCRIPT_PATH) or nil
    local e = findingsIndex[key]
    if e then
        e.lastSeen = os.time()
        e.count = math.min(MAX_FINDING_COUNT, (e.count or 0) + 1)
        e.rawWeight = math.max(e.rawWeight or e.weight or 0, observedWeight)
        if (SEV[observedLevel] or 0) > (SEV[e.rawLevel] or 0) then e.rawLevel = observedLevel end
        if #e.sessions < MAX_SESSIONS and not table.find(e.sessions, sessionId) then table.insert(e.sessions, sessionId) end
        if #e.accounts < MAX_SESSIONS and not table.find(e.accounts, currentSession.account) then table.insert(e.accounts, currentSession.account) end
        if extraRemote then e.remoteName = e.remoteName or extraRemote end
        if extraPath then e.scriptPath = e.scriptPath or extraPath end
    else
        e = {
            key=key, level=observedLevel, weight=observedWeight,
            rawLevel=observedLevel, rawWeight=observedWeight, text=text,
            firstSeen=os.time(), lastSeen=os.time(), count=1,
            sessions={sessionId}, accounts={currentSession.account},
            remoteName=extraRemote,
            scriptPath=extraPath,
        }
        findingsIndex[key] = e
        table.insert(findings[cat], e)
        if #findings[cat] > MAX_FINDINGS_PER_CATEGORY then
            local removeAt = 1
            if observedLevel == "warn" or observedLevel == "fail" then
                -- Prefer evicting an unweighted observation row so changing summary rows cannot push out flagged findings.
                for i = 1, #findings[cat] do
                    local raw = findings[cat][i].rawLevel
                    if raw == "ok" or raw == "info" or raw == "skip" then removeAt = i; break end
                end
            end
            local removed = table.remove(findings[cat], removeAt)
            if removed then
                local removedKey = findingKey(cat, removed)
                findingsIndex[removedKey] = nil
                currentSession.findingsByKey[removedKey] = nil
            end
        end
    end
    applyFindingState(e, key)
    currentSession.findingsByKey[key] = {level=e.level, weight=e.weight or 0, category=cat, text=text}
end

local STORAGE_FOLDER = "ACProbeV7"
local storagePath
local sessionHistory = {}
local loadNotice = nil
-- Forward declarations: Outcomes is assigned in section 8 and Arch in section 10.
-- Snapshot, load, and merge helpers below run only after that setup.
local Outcomes, Arch

local function getStoragePath()
    if storagePath then return storagePath end
    local folderReady = false
    if type(isfolder) == "function" then
        local ok, exists = pcall(isfolder, STORAGE_FOLDER)
        folderReady = ok and exists == true
        if not folderReady and type(makefolder) == "function" then
            local made = pcall(makefolder, STORAGE_FOLDER)
            local checked, existsAfter = pcall(isfolder, STORAGE_FOLDER)
            folderReady = made and checked and existsAfter == true
        end
    end
    if folderReady then
        storagePath = STORAGE_FOLDER .. "/" .. tostring(game.PlaceId) .. ".json"
    else
        storagePath = "ACProbe_" .. tostring(game.PlaceId) .. ".json"
    end
    return storagePath
end

local function copySessionHeader(s)
    return {
        id=s.id, account=s.account, userId=s.userId, placeId=s.placeId, started=s.started,
        executor=s.executor, executorVersion=s.executorVersion, os=s.os, compatScore=s.compatScore,
        sUNC=s.sUNC, findingCount=s.findingCount, scanComplete=s.scanComplete,
        endReason=s.endReason, ended=s.ended, kickMessage=s.kickMessage,
        findingsByKey={}, detailsOmitted=true,
    }
end

local function buildSnapshot()
    currentSession.compatScore = Compat.score
    currentSession.findingCount = 0
    for _, cat in ipairs(CATEGORIES) do currentSession.findingCount = currentSession.findingCount + #findings[cat] end
    local fs = {}
    for _, cat in ipairs(CATEGORIES) do
        fs[cat] = {}
        for _, e in ipairs(findings[cat]) do
            table.insert(fs[cat], {
                key=e.key or (cat .. "|" .. e.text),
                level=e.level, weight=e.weight, rawLevel=e.rawLevel, rawWeight=e.rawWeight, text=e.text,
                firstSeen=e.firstSeen, lastSeen=e.lastSeen, count=e.count,
                sessions=e.sessions, accounts=e.accounts,
                remoteName=e.remoteName, scriptPath=e.scriptPath,
            })
        end
    end
    local hist, found = {}, false
    for _, s in ipairs(sessionHistory) do
        if s.id == sessionId then hist[#hist+1]=currentSession; found=true
        else hist[#hist+1]=s end
    end
    if not found then hist[#hist+1]=currentSession end
    if #hist > MAX_SESSIONS then
        local t = {}
        for i = #hist - MAX_SESSIONS + 1, #hist do t[#t+1] = hist[i] end
        hist = t
    end
    local keptPrev = nil
    for _, s in ipairs(hist) do
        if s ~= currentSession and s.scanComplete == true
           and (not keptPrev or (s.started or 0) > (keptPrev.started or 0)) then
            keptPrev = s
        end
    end
    local histOut = {}
    for _, s in ipairs(hist) do
        if s == currentSession or s == keptPrev then histOut[#histOut+1] = s
        else histOut[#histOut+1] = copySessionHeader(s) end
    end
    local rep = {}
    for k, v in pairs(Reputation.entries) do rep[k] = v end
    local base = {}
    for k, v in pairs(Baseline) do base[k] = v end
    return {
        schema=SCHEMA, placeId=game.PlaceId, placeName=game.Name, updated=os.time(),
        executor={name=Executor.name, version=Executor.version, os=Executor.os},
        compat={score=Compat.score, passed=Compat.passed, failed=Compat.failed},
        sUNC={count=sUNC.count, total=sUNC.total, missing=sUNC.missing},
        hookChecks={score=Stealth.score, total=Stealth.total, tests=Stealth.tests},
        fingerprint=Fingerprint.primary and {name=Fingerprint.primary.name, ratio=Fingerprint.primary.ratio, hits=Fingerprint.primary.hits} or nil,
        sessions=histOut, findings=fs, reputation=rep, baseline=base,
        outcomes=Outcomes.serialise(),
        architecture={classification=Arch.classification, confidence=Arch.confidence, reasons=Arch.reasons},
    }
end

local function saveNow()
    if not features.file_io then return true end
    local ok, enc = pcall(function() return HttpService:JSONEncode(buildSnapshot()) end)
    if not ok then return false, "snapshot encode failed: " .. tostring(enc) end
    if type(enc) ~= "string" then return false, "snapshot encode returned no text" end
    if #enc > MAX_SNAPSHOT_BYTES then
        return false, "snapshot too large (" .. #enc .. " bytes; limit " .. MAX_SNAPSHOT_BYTES .. ")"
    end
    local wrote, writeErr = pcall(writefile, getStoragePath(), enc)
    if not wrote then return false, "saved file write failed: " .. tostring(writeErr) end
    return true
end

local function persistLoad()
    if not features.file_io then return nil end
    local p = getStoragePath()
    if type(isfile) ~= "function" then return nil, "file check unavailable" end
    local ok, exists = pcall(isfile, p)
    if not ok then return nil, "could not check saved file" end
    if not exists then return nil end
    local okRead, content = pcall(readfile, p)
    if not okRead then return nil, "could not read saved file: " .. tostring(content) end
    if type(content) ~= "string" or content == "" then return nil, "saved file is empty" end
    if #content > MAX_SNAPSHOT_BYTES then return nil, "saved file is larger than " .. MAX_SNAPSHOT_BYTES .. " bytes" end
    local okDecode, data = pcall(function() return HttpService:JSONDecode(content) end)
    if not okDecode or type(data) ~= "table" then return nil, "saved file is not valid JSON" end
    if data.schema ~= SCHEMA and data.schema ~= LEGACY_SCHEMA then return nil, "unsupported snapshot schema " .. tostring(data.schema) end
    if data.placeId ~= game.PlaceId then return nil, "saved file is for a different place" end
    return data
end

local function persistDelete()
    if not features.file_io then return false, "file I/O unavailable" end
    if type(delfile) ~= "function" or type(isfile) ~= "function" then return false, "file deletion unavailable" end
    local path = getStoragePath()
    local ok, exists = pcall(isfile, path)
    if not ok then return false, "could not check saved file" end
    if not exists then return true end
    local deleted, deleteErr = pcall(delfile, path)
    if not deleted then return false, tostring(deleteErr) end
    local checked, stillExists = pcall(isfile, path)
    if not checked or stillExists then return false, "saved file still exists" end
    return true
end

local function isFiniteNumber(value)
    return type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge
end

local function savedNumber(value, fallback, minValue, maxValue)
    if not isFiniteNumber(value) then return fallback end
    return math.max(minValue, math.min(maxValue, value))
end

local function savedStringList(value, maxItems, maxLength)
    local out = {}
    if type(value) ~= "table" then return out end
    for i, item in ipairs(value) do
        if i > maxItems then break end
        if type(item) == "string" and #item > 0 and #item <= maxLength then out[#out+1] = item end
    end
    return out
end

local function appendUnique(target, items, maxItems)
    for _, item in ipairs(items) do
        if #target >= maxItems then break end
        if not table.find(target, item) then target[#target + 1] = item end
    end
end

local function mergeLoadedSessions(loaded)
    local sess = 0
    local seenSessions = {}
    for _, existing in ipairs(sessionHistory) do seenSessions[existing.id] = true end
    if type(loaded.sessions) ~= "table" then return sess end
    local first = math.max(1, #loaded.sessions - (MAX_SESSIONS - 1) + 1)
    for i = first, #loaded.sessions do
        local s = loaded.sessions[i]
        if type(s) == "table" and type(s.id) == "string" and #s.id > 0 and #s.id <= MAX_SESSION_ID
           and s.id ~= sessionId and not seenSessions[s.id] then
            local savedSession = {
                id=s.id,
                account=type(s.account) == "string" and s.account:sub(1, MAX_ACCOUNT_TEXT) or "?",
                userId=isFiniteNumber(s.userId) and s.userId or nil,
                placeId=game.PlaceId,
                started=savedNumber(s.started, os.time(), 0, MAX_TIMESTAMP),
                executor=type(s.executor) == "string" and s.executor:sub(1, MAX_EXECUTOR_TEXT) or "Unknown",
                executorVersion=type(s.executorVersion) == "string" and s.executorVersion:sub(1, MAX_EXECUTOR_TEXT) or "?",
                os=type(s.os) == "string" and s.os:sub(1, MAX_EXECUTOR_TEXT) or "unknown",
                compatScore=savedNumber(s.compatScore, 0, 0, 100),
                sUNC=type(s.sUNC) == "string" and s.sUNC:sub(1, MAX_SUNC_TEXT) or "?",
                findingCount=savedNumber(s.findingCount, 0, 0, MAX_FINDING_INDEX),
                scanComplete=s.scanComplete == true,
                endReason=type(s.endReason) == "string" and s.endReason:sub(1, MAX_EXECUTOR_TEXT) or nil,
                ended=savedNumber(s.ended, nil, 0, MAX_TIMESTAMP),
                kickMessage=type(s.kickMessage) == "string" and s.kickMessage:sub(1, MAX_KICK_TEXT) or nil,
                findingsByKey={},
                detailsOmitted=s.detailsOmitted == true,
            }
            if not savedSession.endReason and not savedSession.ended then savedSession.endReason = "unknown" end
            if type(s.findingsByKey) == "table" then
                local copied = 0
                for key, value in pairs(s.findingsByKey) do
                    if copied >= MAX_FINDING_INDEX then break end
                    if type(key) == "string" and #key > 0 and #key <= MAX_KEY_LENGTH and type(value) == "table"
                       and type(value.text) == "string" and #value.text > 0 and #value.text <= MAX_FINDING_TEXT
                       and type(value.category) == "string" and findings[value.category] then
                        local level = SEV[value.level] and value.level or "info"
                        savedSession.findingsByKey[key] = {
                            level=level,
                            weight=savedNumber(value.weight, 0, 0, MAX_WEIGHT),
                            category=value.category,
                            text=value.text,
                        }
                        copied = copied + 1
                    end
                end
            end
            table.insert(sessionHistory, savedSession)
            seenSessions[s.id] = true
            sess = sess + 1
        end
    end
    return sess
end

local function mergeLoadedFindings(loaded)
    local merged = 0
    if type(loaded.findings) ~= "table" then return merged end
    for _, cat in ipairs(CATEGORIES) do
        local list = loaded.findings[cat]
        if type(list) == "table" then
            local startIndex = math.max(1, #list - (MAX_FINDINGS_PER_CATEGORY - 1))
            for i = startIndex, #list do
                local e = list[i]
                if type(e) == "table" and type(e.text) == "string" and #e.text > 0 and #e.text <= MAX_FINDING_TEXT then
                    local key = cat .. "|" .. e.text
                    local rawLevel = SEV[e.rawLevel] and e.rawLevel or (SEV[e.level] and e.level or "info")
                    local rawWeight = savedNumber(e.rawWeight, savedNumber(e.weight, 0, 0, MAX_WEIGHT), 0, MAX_WEIGHT)
                    local count = math.floor(savedNumber(e.count, 1, 1, MAX_FINDING_COUNT))
                    local ex = findingsIndex[key]
                    if ex then
                        ex.count = math.min(MAX_FINDING_COUNT, (ex.count or 1) + count - 1)
                        local firstSeen = savedNumber(e.firstSeen, ex.firstSeen, 0, MAX_TIMESTAMP)
                        local lastSeen = savedNumber(e.lastSeen, ex.lastSeen, 0, MAX_TIMESTAMP)
                        ex.firstSeen = math.min(ex.firstSeen or firstSeen, firstSeen)
                        ex.lastSeen = math.max(ex.lastSeen or lastSeen, lastSeen)
                        ex.rawWeight = math.max(ex.rawWeight or 0, rawWeight)
                        if (SEV[rawLevel] or 0) > (SEV[ex.rawLevel] or 0) then ex.rawLevel = rawLevel end
                        ex.sessions = ex.sessions or {}
                        appendUnique(ex.sessions, savedStringList(e.sessions, MAX_SESSIONS, MAX_SESSION_ID), MAX_SESSIONS)
                        ex.accounts = ex.accounts or {}
                        appendUnique(ex.accounts, savedStringList(e.accounts, MAX_SESSIONS, MAX_ACCOUNT_TEXT), MAX_SESSIONS)
                        ex.remoteName = ex.remoteName or (type(e.remoteName) == "string" and e.remoteName:sub(1, MAX_REMOTE_NAME) or nil)
                        ex.scriptPath = ex.scriptPath or (type(e.scriptPath) == "string" and e.scriptPath:sub(1, MAX_SCRIPT_PATH) or nil)
                        merged = merged + 1
                    elseif #findings[cat] < MAX_FINDINGS_PER_CATEGORY then
                        local entry = {
                            key=key, level=rawLevel, weight=rawWeight,
                            rawLevel=rawLevel, rawWeight=rawWeight, text=e.text,
                            firstSeen=savedNumber(e.firstSeen, os.time(), 0, MAX_TIMESTAMP),
                            lastSeen=savedNumber(e.lastSeen, os.time(), 0, MAX_TIMESTAMP),
                            count=count,
                            sessions=savedStringList(e.sessions, MAX_SESSIONS, MAX_SESSION_ID),
                            accounts=savedStringList(e.accounts, MAX_SESSIONS, MAX_ACCOUNT_TEXT),
                            remoteName=type(e.remoteName) == "string" and e.remoteName:sub(1, MAX_REMOTE_NAME) or nil,
                            scriptPath=type(e.scriptPath) == "string" and e.scriptPath:sub(1, MAX_SCRIPT_PATH) or nil,
                        }
                        findingsIndex[key] = entry
                        table.insert(findings[cat], entry)
                        merged = merged + 1
                    end
                end
            end
        end
    end
    return merged
end

local function mergeLoadedPrefs(loaded)
    if type(loaded.reputation) == "table" then
        local count = 0
        for key, value in pairs(loaded.reputation) do
            if count >= MAX_REPUTATION then break end
            if type(key) == "string" and #key > 0 and #key <= MAX_KEY_LENGTH and type(value) == "table"
               and (value.class == "suspect" or value.class == "confirmed_ac" or value.class == "confirmed_benign") then
                Reputation.entries[key] = {
                    class=value.class,
                    reason=type(value.reason) == "string" and value.reason:sub(1, MAX_REASON_TEXT) or "",
                    setAt=savedNumber(value.setAt, os.time(), 0, MAX_TIMESTAMP),
                }
                count = count + 1
            end
        end
    end
    if type(loaded.baseline) == "table" then
        local count = 0
        for key, value in pairs(loaded.baseline) do
            if count >= MAX_BASELINE then break end
            if type(key) == "string" and #key > 0 and #key <= MAX_KEY_LENGTH and value == true then
                Baseline[key] = true
                count = count + 1
            end
        end
    end
end

local function mergeLoadedOutcomes(loaded)
    if type(loaded.outcomes) ~= "table" or not Outcomes then return end
    local first = math.max(1, #loaded.outcomes - Outcomes.MAX + 1)
    for i = first, #loaded.outcomes do
        local outcome = loaded.outcomes[i]
        if type(outcome) == "table" and type(outcome.remote) == "string"
           and #outcome.remote > 0 and #outcome.remote <= MAX_REMOTE_NAME and type(outcome.consequences) == "table" then
            local consequences = savedStringList(outcome.consequences, MAX_OUTCOME_CONSEQUENCES, MAX_OUTCOME_TEXT)
            if #consequences > 0 then
                table.insert(Outcomes.entries, {
                    remote=outcome.remote,
                    at=savedNumber(outcome.at, os.time(), 0, MAX_TIMESTAMP),
                    consequences=consequences,
                })
            end
        end
    end
    local excess = #Outcomes.entries - Outcomes.MAX
    for _ = 1, excess do
        if #Outcomes.entries <= Outcomes.MAX then break end
        table.remove(Outcomes.entries, 1)
    end
end

local function mergeLoaded(loaded)
    if type(loaded) ~= "table" or (loaded.schema ~= SCHEMA and loaded.schema ~= LEGACY_SCHEMA)
       or loaded.placeId ~= game.PlaceId then
        return 0, 0
    end
    local sess = mergeLoadedSessions(loaded)
    local merged = mergeLoadedFindings(loaded)
    mergeLoadedPrefs(loaded)
    for _, cat in ipairs(CATEGORIES) do
        for _, entry in ipairs(findings[cat]) do applyFindingState(entry, entry.key) end
    end
    mergeLoadedOutcomes(loaded)
    return merged, sess
end

-- ============================================================
-- 8. Client-visible changes observed near name-matched calls; timing does not establish cause.
-- ============================================================
Outcomes = {
    entries = {},  -- array of {remote, at, consequences}
    active = {},   -- remoteName -> {startT, baseline, generation}
    generation = 0,
    monitorSeconds = 4,
    MAX = 200,
}

function Outcomes.serialise()
    local out = {}
    for _, e in ipairs(Outcomes.entries) do
        table.insert(out, {
            remote = e.remote, at = e.at,
            consequences = e.consequences,
        })
    end
    return out
end

local function getCharacterParts()
    local char = player.Character
    if not char then return nil end
    local hrp = char:FindFirstChild("HumanoidRootPart")
    local hum = char:FindFirstChildOfClass("Humanoid")
    if not hrp or not hum then return nil end
    return char, hrp, hum
end

local function getCharSnapshot()
    local char, hrp, hum = getCharacterParts()
    if not char then return nil end
    return {
        pos = hrp.Position,
        ws = hum.WalkSpeed,
        jp = hum.JumpPower,
        hh = hum.HipHeight or 0,
        hp = hum.Health,
        tools = (function()
            local t = {}
            local checked = 0
            for _, c in ipairs(char:GetChildren()) do
                if checked >= MAX_SCAN_INSTANCES then break end
                checked = checked + 1
                if c:IsA("Tool") then table.insert(t, c.Name) end
            end
            return t
        end)(),
        guiCount = (function()
            local pg = player:FindFirstChild("PlayerGui")
            return pg and #pg:GetChildren() or 0
        end)(),
    }
end

function Outcomes.startMonitor(remoteName)
    if shutdownRequested or Outcomes.active[remoteName] then return end
    if countKeys(Outcomes.active) >= MAX_OUTCOME_MONITORS then return end
    local baseOk, base = pcall(getCharSnapshot)
    if not baseOk or not base then return end
    local generation = Outcomes.generation
    Outcomes.active[remoteName] = {startT=os.clock(), baseline=base, generation=generation}

    task.spawn(function()
        local start = os.clock()
        local consequences = {}
        local attempts = 0
        local maxAttempts = math.ceil(Outcomes.monitorSeconds / 0.2) + 1
        local loopOk = pcall(function()
            while os.clock() - start < Outcomes.monitorSeconds and attempts < maxAttempts
               and not shutdownRequested and generation == Outcomes.generation do
                attempts = attempts + 1
                task.wait(0.2)
                if shutdownRequested or generation ~= Outcomes.generation then break end
                local cur = getCharSnapshot()
                if not cur then
                    table.insert(consequences, "character removed")
                    break
                end
                if (cur.pos - base.pos).Magnitude > 15 and not table.find(consequences, "teleported") then
                    table.insert(consequences, string.format("teleported %.1f studs", (cur.pos - base.pos).Magnitude))
                end
                if math.abs(cur.ws - base.ws) > 0.5 and not table.find(consequences, "walkSpeed changed") then
                    table.insert(consequences, string.format("WalkSpeed %s→%s", base.ws, cur.ws))
                end
                if math.abs(cur.jp - base.jp) > 0.5 and not table.find(consequences, "jumpPower changed") then
                    table.insert(consequences, string.format("JumpPower %s→%s", base.jp, cur.jp))
                end
                if math.abs(cur.hh - base.hh) > 0.5 and not table.find(consequences, "hipHeight changed") then
                    table.insert(consequences, string.format("HipHeight %s→%s", base.hh, cur.hh))
                end
                if cur.hp < base.hp - 1 and not table.find(consequences, "health dropped") then
                    table.insert(consequences, string.format("health %s→%s", base.hp, cur.hp))
                end
                if #cur.tools < #base.tools and not table.find(consequences, "tool removed") then
                    table.insert(consequences, "tool removed")
                end
                if cur.guiCount ~= base.guiCount and not table.find(consequences, "gui changed") then
                    table.insert(consequences, string.format("PlayerGui %d→%d", base.guiCount, cur.guiCount))
                end
            end
        end)
        local active = Outcomes.active[remoteName]
        if active and active.generation == generation then Outcomes.active[remoteName] = nil end
        if loopOk and #consequences > 0 and not shutdownRequested and generation == Outcomes.generation then
            table.insert(Outcomes.entries, {
                remote = remoteName, at = os.time(),
                consequences = consequences,
            })
            if #Outcomes.entries > Outcomes.MAX then table.remove(Outcomes.entries, 1) end
            -- Keep observations separate from findings: temporal proximity is not causation.
            saveNow()
        end
    end)
end

-- ============================================================
-- 9. Behavioral profiler (Live observation; timing is not causation)
-- ============================================================
-- Live observer states: off, installing, on, pausing, paused, resuming, detaching, detach failed, closed.
-- Allowed moves (all other moves are refused and warned):
--   off -> installing, off -> closed
--   installing -> on, installing -> off, installing -> detach failed
--   on -> pausing
--   pausing -> detaching
--   paused -> resuming, paused -> closed
--   resuming -> on, resuming -> paused, resuming -> detach failed
--   detaching -> paused, detaching -> detach failed
--   detach failed -> closed
--   closed -> (terminal; no moves)
local Profiler = {
    state = "off", remotes = {}, lastState = nil, installed = false, active = false,
    detachFailed = false, hook = nil, original = nil, hookBusy = false, placeId = nil,
    errors = 0, renderErrors = 0, remoteKinds = 0,
    suspiciousNames = {}, suspiciousVersion = -1,
}
local LIVE_MOVES = {
    ["off"] = {installing=true, closed=true},
    ["installing"] = {on=true, off=true, ["detach failed"]=true},
    ["on"] = {pausing=true},
    ["pausing"] = {detaching=true},
    ["paused"] = {resuming=true, closed=true},
    ["resuming"] = {on=true, paused=true, ["detach failed"]=true},
    ["detaching"] = {paused=true, ["detach failed"]=true},
    ["detach failed"] = {closed=true},
    ["closed"] = {},
}
local function moveLiveState(nextState)
    local allowed = LIVE_MOVES[Profiler.state]
    if not allowed or not allowed[nextState] then
        if type(warn) == "function" then
            pcall(warn, "Anticheat Probe: refused Live state move " .. tostring(Profiler.state) .. " -> " .. tostring(nextState))
        end
        return false
    end
    Profiler.state = nextState
    return true
end

local function getState()
    local char, hrp, hum = getCharacterParts()
    if not char then return nil end
    local stateOk, stateName = pcall(function() return hum:GetState().Name end)
    return {pos=hrp.Position, hp=hum.Health, ws=hum.WalkSpeed,
            jp=hum.JumpPower, hh=hum.HipHeight or 0,
            state=(stateOk and type(stateName) == "string" and stateName) or "?"}
end

local function diffState(a, b, field, thr)
    if not a or not b then return false end
    if field == "pos" then return (a.pos - b.pos).Magnitude >= (thr or 3) end
    if field == "hp" then return math.abs(a.hp - b.hp) >= (thr or 1) end
    if field == "ws" then return math.abs(a.ws - b.ws) >= (thr or 0.5) end
    if field == "jp" then return math.abs(a.jp - b.jp) >= (thr or 0.5) end
    if field == "hh" then return math.abs(a.hh - b.hh) >= (thr or 0.5) end
    if field == "state" then return a.state ~= b.state end
    return false
end

local function snapState()
    local s = getState()
    if not s then return end
    local prev = Profiler.lastState
    Profiler.lastState = s
    return s, prev
end

local function argShape(args)
    local parts = {}
    local actual = args.n or #args
    if type(actual) ~= "number" or actual < 0 then actual = 0 end
    local count = math.min(math.floor(actual), MAX_CALL_ARGS)
    for i = 1, count do
        local v = args[i]; local t = type(v)
        if t == "table" then
            local ks = {}
            local truncated = false
            for k in pairs(v) do
                if #ks >= 12 then truncated = true; break end
                table.insert(ks, tostring(k):sub(1, 32))
            end
            table.sort(ks)
            if truncated then ks[#ks+1] = "..." end
            parts[i] = "{" .. table.concat(ks, ",") .. "}"
        elseif typeof(v) == "Instance" then parts[i] = "I:" .. v.ClassName
        else parts[i] = t end
    end
    if actual > count then parts[#parts+1] = "..." end
    local shape = table.concat(parts, "|")
    if #shape > 400 then shape = shape:sub(1, 400) .. "..." end
    return shape
end

local function updateSuspiciousNames()
    if Profiler.suspiciousVersion == findingsVersion then return end
    local names = {}
    for _, e in ipairs(findings.remotes or {}) do
        if (e.level == "warn" or e.level == "fail") and type(e.remoteName) == "string" then
            names[e.remoteName] = true
        end
    end
    Profiler.suspiciousNames = names
    Profiler.suspiciousVersion = findingsVersion
end

local function recordCall(remoteName, method, args, caller)
    local p = Profiler.remotes[remoteName]
    if not p then
        local bucket = Profiler.remoteKinds >= MAX_REMOTES
        local profileKey = bucket and "(other remotes)" or remoteName
        p = Profiler.remotes[profileKey]
        if not p then
            p = {name=profileKey, calls=0, firstSeen=os.clock(), lastSeen=os.clock(),
                 shapes={}, shapeKinds=0, corr={}, callers={}, callerKinds=0, suspicious=false}
            Profiler.remotes[profileKey] = p
            if not bucket then Profiler.remoteKinds = Profiler.remoteKinds + 1 end
        end
    end
    p.calls = p.calls + 1
    p.lastSeen = os.clock()
    local shape = argShape(args)
    if p.shapes[shape] then
        p.shapes[shape] = p.shapes[shape] + 1
    elseif p.shapeKinds < 64 then
        p.shapes[shape] = 1
        p.shapeKinds = p.shapeKinds + 1
    else
        local other = "(other shapes)"
        p.shapes[other] = (p.shapes[other] or 0) + 1
    end
    if caller and caller.path then
        local key = (caller.path .. ":" .. caller.line):sub(1, 300)
        if p.callers[key] then
            p.callers[key] = p.callers[key] + 1
        elseif p.callerKinds < 64 then
            p.callers[key] = 1
            p.callerKinds = p.callerKinds + 1
        end
    end
    -- Check the cached suspicious-remote set; it is rebuilt only after findings change.
    updateSuspiciousNames()
    if Profiler.suspiciousNames[remoteName] == true then
        p.suspicious = true
        Outcomes.startMonitor(remoteName)
    end
    -- Correlation
    local cur, prev = snapState()
    if prev and cur then
        for _, field in ipairs({"pos","hp","ws","jp","hh","state"}) do
            local c = p.corr[field] or {matched=0, total=0}
            c.total = c.total + 1
            if diffState(prev, cur, field) then
                c.matched = c.matched + 1
            end
            p.corr[field] = c
        end
    end
end

local function callstackTrace()
    if not debug or type(debug.getinfo) ~= "function" then return nil end
    local ourSource = "=[unknown]"
    local infoOk, ownInfo = pcall(debug.getinfo, 1, "S")
    if infoOk and type(ownInfo) == "table" and type(ownInfo.source) == "string" then ourSource = ownInfo.source end
    for i = 3, 15 do
        local ok, info = pcall(debug.getinfo, i, "Slf")
        if not ok or not info then break end
        local src = info.source
        if src and src ~= ourSource and src ~= "=[C]" then
            local clean = src:gsub("^[@=]", "")
            return {path = clean, line = info.currentline or 0}
        end
    end
    return nil
end

local function installProfilerHook()
    if Profiler.installed or Profiler.hook ~= nil or Profiler.detachFailed then return false, "unavailable" end
    if Profiler.state ~= "installing" and Profiler.state ~= "resuming" then return false, "unavailable" end
    if shutdownRequested then return false, "unavailable" end
    if not features.getrawmetatable or not features.setreadonly or not hasNamecallMethod then return false, "unavailable" end
    local ok, mt = pcall(getrawmt, game)
    if not ok or not mt then return false, "unavailable" end
    local old = mt.__namecall
    if type(old) ~= "function" then return false, "unavailable" end
    local hook = newcclosure(function(self, ...)
        -- One instrumentation pass per call; nested namecalls inside it pass straight through.
        if Profiler.active and not Profiler.hookBusy then
            Profiler.hookBusy = true
            local args = table.pack(...)
            local recorded = pcall(function()
                local m = getnamecallmethod()
                if m == "FireServer" or m == "InvokeServer" then
                    local nm = "?"
                    pcall(function() nm = self.Name end)
                    recordCall(nm, m, args, callstackTrace())
                elseif m == "Kick" and self == player then
                    currentSession.endReason = "kicked"
                    currentSession.kickMessage = tostring(args[1] or ""):sub(1, MAX_KICK_TEXT)
                    currentSession.ended = os.time()
                    saveNow()
                end
            end)
            Profiler.hookBusy = false
            if not recorded then Profiler.errors = Profiler.errors + 1 end
        end
        -- Preserve the original method, arguments, errors, and return values exactly.
        return old(self, ...)
    end)
    local unlocked = pcall(setreadonly, mt, false)
    if not unlocked then return false, "unavailable" end
    local assigned = pcall(function() mt.__namecall = hook end)
    local relocked = pcall(setreadonly, mt, true)
    if not assigned then
        if not relocked then return false, "detach failed" end
        return false, "unavailable"
    end
    Profiler.hook, Profiler.original = hook, old
    if not relocked then
        -- Never leave a failed relock unreported: try to roll back, otherwise mark cleanup failed.
        local rollbackUnlocked = pcall(setreadonly, mt, false)
        local rolledBack = rollbackUnlocked and pcall(function() mt.__namecall = old end)
        local rollbackRelocked = pcall(setreadonly, mt, true)
        if rolledBack then
            Profiler.hook, Profiler.original = nil, nil
            Profiler.installed = false
            if rollbackRelocked then return false, "unavailable" end
            return false, "detach failed"
        end
        Profiler.installed = true
        return false, "detach failed"
    end
    Profiler.installed, Profiler.detachFailed = true, false
    Profiler.hookBusy = false
    return true, "on"
end

local function detachProfilerHook()
    -- Detach rule: restore the saved original only when the metatable entry is still our hook.
    -- A changed entry is reported as detach failed and is never overwritten; failed detach blocks new installs.
    Profiler.active = false
    Profiler.hookBusy = false
    if not Profiler.installed then return not Profiler.detachFailed end
    local ok, mt = pcall(getrawmt, game)
    if not ok or not mt or mt.__namecall ~= Profiler.hook then
        Profiler.detachFailed = true
        return false
    end
    if not pcall(setreadonly, mt, false) then
        Profiler.detachFailed = true
        return false
    end
    local restored = pcall(function() mt.__namecall = Profiler.original end)
    local relocked = pcall(setreadonly, mt, true)
    Profiler.placeId = nil
    if restored then
        Profiler.installed, Profiler.hook, Profiler.original = false, nil, nil
        Profiler.detachFailed = not relocked
        return relocked
    end
    Profiler.detachFailed = true
    return false
end

local function onLiveCharacterChanged()
    -- A respawn does not move the game metatable, so the observer stays as it is.
    -- Reset the diff baseline and cancel in-flight outcome monitors to avoid cross-character noise.
    Profiler.lastState = nil
    Outcomes.generation = Outcomes.generation + 1
    Outcomes.active = {}
end
pcall(function() player.CharacterAdded:Connect(onLiveCharacterChanged) end)
pcall(function() player.CharacterRemoving:Connect(onLiveCharacterChanged) end)

-- ============================================================
-- 10. Architecture classifier
-- ============================================================
Arch = {classification="No signals observed", confidence="low", reasons={}}

local function classifyArch()
    local hooks, conns, remotes, sources, correlated = 0, 0, 0, 0, 0
    for _, e in ipairs(findings.hooks or {}) do if e.level == "warn" or e.level == "fail" then hooks = hooks + 1 end end
    for _, e in ipairs(findings.connections or {}) do if e.level == "warn" or e.level == "fail" then conns = conns + 1 end end
    for _, e in ipairs(findings.remotes or {}) do if e.level == "warn" or e.level == "fail" then remotes = remotes + 1 end end
    for _, e in ipairs(findings.scripts or {}) do if e.level == "fail" then sources = sources + 1 end end
    for _, p in pairs(Profiler.remotes) do
        for _, c in pairs(p.corr) do
            if c.total > 0 and c.matched / c.total >= 0.7 and c.matched >= 3 then correlated = correlated + 1 break end
        end
    end
    Arch.reasons = {}
    local score = 0
    if hooks > 0 then score = score + 2; table.insert(Arch.reasons, hooks .. " metatable function finding(s) (heuristic; cause not established)") end
    if conns > 0 then score = score + 2; table.insert(Arch.reasons, conns .. " high-connection signal(s)") end
    if remotes > 0 then score = score + 1; table.insert(Arch.reasons, remotes .. " name-matched remote(s)") end
    if correlated > 0 then score = score + 3; table.insert(Arch.reasons, correlated .. " behavioral co-occurrence observation(s) (not cause)") end
    if sources > 0 then score = score + 2; table.insert(Arch.reasons, sources .. " source match(es)") end
    if score == 0 then Arch.classification, Arch.confidence = "No signals observed", "low"
    elseif hooks > 0 or sources > 0 then
        Arch.classification, Arch.confidence = "Client-side signals", score >= 6 and "medium" or "low"
    elseif conns > 0 then
        Arch.classification, Arch.confidence = "Client-side signals", "low"
    elseif correlated > 0 then
        Arch.classification, Arch.confidence = "Remote/state co-occurrence", "low"
    elseif remotes > 0 then
        Arch.classification, Arch.confidence = "Name-matched remotes", "low"
    else
        Arch.classification, Arch.confidence = "Undetermined", "low"
    end
end

-- ============================================================
-- 11. Recommendation engine
-- ============================================================
local Recommendations = {items = {}}

local function generateRecommendations()
    Recommendations.items = {}

    -- From fingerprint
    if Fingerprint.primary then
        table.insert(Recommendations.items, {
            priority = "high",
            text = "Possible fingerprint: " .. Fingerprint.primary.name ..
                   " (" .. string.format("%.0f%%", Fingerprint.primary.ratio*100) .. " marker match)",
        })
        table.insert(Recommendations.items, {priority="info",
            text="Keyword matches can overlap across systems. Inspect the matching evidence before drawing conclusions."})
    end

    -- From outcomes
    local kickOutcome = currentSession.endReason == "kicked"
    local movementOutcome, positionOutcome = false, false
    for _, e in ipairs(Outcomes.entries) do
        for _, c in ipairs(e.consequences) do
            if c:find("WalkSpeed") or c:find("JumpPower") or c:find("HipHeight") then movementOutcome = true end
            if c:find("teleport") then positionOutcome = true end
            if c:find("kick") then kickOutcome = true end
        end
    end
    if movementOutcome then
        table.insert(Recommendations.items, {priority="high", text="Movement changed near a monitored call. The cause is unverified; inspect the timeline before attributing it."})
    end
    if positionOutcome then
        table.insert(Recommendations.items, {priority="high", text="Large position change observed near a monitored call. Check whether normal movement, a respawn, or a reset explains it."})
    end
    if kickOutcome then
        table.insert(Recommendations.items, {priority="fail", text="Kick observed. Its cause and any server-side action require separate evidence."})
    end
    if #Outcomes.entries > 0 and not (movementOutcome or positionOutcome or kickOutcome) then
        table.insert(Recommendations.items, {priority="info", text="No client-visible consequence was captured in the observation window. Server-side behavior is unknown."})
    end

    -- Local hook checks are diagnostic only; do not suggest concealing or bypassing them.
    if Stealth.total > 0 and (Stealth.score / Stealth.total) < 0.5 then
        table.insert(Recommendations.items, {priority="warn", text="Local hook checks raised visibility flags. Pause Live and detach the observer; results cannot establish how an experience handles the hook."})
    end

    -- From architecture
    if Arch.classification == "Client-side signals" then
        table.insert(Recommendations.items, {priority="info", text="Client-side signals found. Review the matched hook-check and source evidence before assigning an owner."})
    elseif Arch.classification == "Remote/state co-occurrence" then
        table.insert(Recommendations.items, {priority="info", text="Remote calls and state changes co-occurred. This does not establish validation or causation."})
    end

    -- From behavioral
    for name, p in pairs(Profiler.remotes) do
        if p.calls >= 5 then
            for field, c in pairs(p.corr) do
                if c.total > 0 and c.matched / c.total >= 0.7 and c.matched >= 3 then
                    local label = (field == "ws" and "WalkSpeed") or (field == "jp" and "JumpPower")
                        or (field == "hh" and "HipHeight") or (field == "pos" and "position") or field
                    table.insert(Recommendations.items, {priority="info", text=string.format("'%s' co-occurred with %s changes (%d/%d sampled calls). Inspect timing and ordinary gameplay before attribution.", name, label, c.matched, c.total)})
                end
            end
        end
    end

    -- Baseline filter hint
    local noiseCount = 0
    for cat, list in pairs(findings) do
        for _, e in ipairs(list) do
            if (e.level == "warn" or e.level == "fail") and (e.count or 1) <= 1 and not Baseline[findingKey(cat, e)] then
                noiseCount = noiseCount + 1
            end
        end
    end
    if noiseCount >= 5 then
        table.insert(Recommendations.items, {priority="info", text=noiseCount .. " single-observation findings. Shift-click a Detection row to mark it baseline; baseline findings stay visible but add no score."})
    end

    table.insert(Recommendations.items, {priority="info", text="Signal score sums local observations only (0-100); it is not proof about server-side protection or account standing."})

    -- Sort: fail > high > warn > info
    local order = {fail=0, high=1, warn=2, info=3}
    table.sort(Recommendations.items, function(a, b)
        return (order[a.priority] or 99) < (order[b.priority] or 99)
    end)
end

-- ============================================================
-- 12. Local scan probes (read-only)
-- ============================================================
local function pathOf(inst)
    local p, cur, g = {}, inst, 0
    while cur and cur ~= game and g < 40 do table.insert(p, 1, cur.Name); cur = cur.Parent; g = g + 1 end
    return "game." .. table.concat(p, ".")
end
local function fmtAgo(t)
    if not t then return "?" end
    local d = os.time() - t
    if d < 60 then return d .. "s ago" end
    if d < 3600 then return math.floor(d/60) .. "m ago" end
    if d < 86400 then return math.floor(d/3600) .. "h ago" end
    return math.floor(d/86400) .. "d ago"
end

local SIG = {
    remote = {"report","detect","flag","kick","ban","punish","cheat","hack","guard","sentry","trust","security","verify","validate","integrity","audit","suspicious","anomaly","violation","strike","warn","moderat","byfron","hyperion","krampus","anticheat","_ac","ac_","watchdog","monitor","sanction","enforce","patrol","adonis","exploiter","umg_","aa_","walkspeedcheck","speedcheck","jumpcheck"},
    script = {"anti","ac_","_ac","guard","sentry","watch","detect","security","shield","protect","suspicious","moderat","integrity","trust","byfron","hyperion","krampus","watchdog","patrol","enforce","monitor","adonis","umg_","aa_","sirhurt"},
    source = {"anticheat","anti_cheat","anti-cheat","detection","suspicious","violation","integritycheck","integrity_check","tamper","kickplayer","banplayer","flagplayer","reportplayer","hyperion","byfron","krampus","watchdog","humanoidstate","walkspeedcheck","speedcheck","jumpcheck","memoryintegrity","getgc","getloadedmodules","sirhurt","injectdetect"},
    attr = {"detect","flag","kick","report","ban","suspicious","violation","trust","verify","warn","strike","count","score","anomaly"},
    tag = {"anticheat","ac_","_ac","sentry","guard","watch","flagged","suspicious"},
}

local function anyMatch(str, list)
    if not str then return nil end
    local l = str:lower()
    for _, kw in ipairs(list) do if l:find(kw, 1, true) then return kw end end
    return nil
end

local scanPlaceId = nil
local function scanStopReason()
    if shutdownRequested then return "shutdown" end
    if scanPlaceId ~= nil then
        local ok, now = pcall(function() return game.PlaceId end)
        if ok and now ~= scanPlaceId then return "place" end
    end
    return nil
end
local function scanBudgetSpent(startedAt, count)
    return count >= MAX_SCAN_INSTANCES or (os.clock() - startedAt) >= MAX_SCAN_SECONDS
end
local function functionSource(fn)
    if not debug or type(debug.getinfo) ~= "function" then return nil end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if ok and type(info) == "table" and type(info.source) == "string" then return info.source end
    return nil
end

local function probe_hooks()
    if not (features.getrawmetatable and features.setreadonly) then
        push("hooks", "skip", 0, "Skipped: compat failed"); return
    end
    local targets = {{name="game", obj=game}, {name="Player", obj=player}}
    local wsOk, ws = pcall(function() return game:GetService("Workspace") end)
    if wsOk and ws then table.insert(targets, {name="Workspace", obj=ws}) end
    local charOk, char = pcall(function() return player.Character end)
    if charOk and char then
        local humOk, hum = pcall(function() return char:FindFirstChildOfClass("Humanoid") end)
        if humOk and hum then table.insert(targets, {name="Humanoid", obj=hum}) end
    end
    local skipped, firstErr, checked, observed = 0, nil, 0, 0
    local stopped = false
    for _, t in ipairs(targets) do
        if scanStopReason() then stopped = true; break end
        local ok, mt = pcall(getrawmt, t.obj)
        if not ok or type(mt) ~= "table" then
            skipped = skipped + 1
            firstErr = firstErr or tostring(mt)
        else
            for _, key in ipairs({"__namecall", "__index", "__newindex"}) do
                if scanStopReason() then stopped = true; break end
                local keyOk, fn = pcall(rawget, mt, key)
                if not keyOk then
                    skipped = skipped + 1
                    firstErr = firstErr or tostring(fn)
                else
                    checked = checked + 1
                    if type(fn) == "function" and not isC(fn) then
                        observed = observed + 1
                        local names = {}
                        if debug and debug.getupvalue then
                            local i = 1
                            while i <= 40 do
                                local ok2, n = pcall(debug.getupvalue, fn, i)
                                if not ok2 or n == nil then break end
                                if type(n) == "string" and not n:match("^%(") then table.insert(names, n) end
                                i = i + 1
                            end
                        end
                        local src = safe(function() return functionSource(fn) end)
                        local label = string.format("%s.%s — non-C Lua function (heuristic; cause not established)", t.name, key)
                        if src then label = label .. " source=" .. tostring(src) end
                        if #names > 0 then label = label .. " upvalues=" .. table.concat(names, ",") end
                        local attributed, weight = "owner not established", 8
                        for _, kw in ipairs({"reportremote","detectioncallback","flagcallback","kickcallback"}) do
                            for _, n in ipairs(names) do
                                if n:lower():find(kw, 1, true) then attributed, weight = "likely AC (upvalue '" .. n .. "')", 25 break end
                            end
                            if attributed ~= "owner not established" then break end
                        end
                        if attributed == "owner not established" then
                            for _, kw in ipairs({"oldnamecall","orig_namecall","original","hooktarget"}) do
                                for _, n in ipairs(names) do
                                    if n:lower():find(kw, 1, true) then attributed, weight = "likely executor (upvalue '" .. n .. "')", 2 break end
                                end
                                if attributed ~= "owner not established" then break end
                            end
                        end
                        if features.decompile then
                            local dsrc = safe(decompile, fn)
                            if dsrc then
                                local kw = anyMatch(dsrc, SIG.source)
                                if kw then attributed, weight = "source keyword matched '" .. kw .. "'", 12 end
                            end
                        end
                        push("hooks", weight >= 20 and "fail" or (weight >= 5 and "warn" or "info"),
                            weight, label .. " — " .. attributed)
                    end
                end
            end
        end
        if stopped then break end
    end
    if stopped then
        push("hooks", "info", 0, string.format("Hook check stopped after reading %d target key(s); remaining targets/keys skipped", checked))
    end
    if skipped > 0 then
        push("hooks", "warn", 0, string.format("Hook check skipped %d target/key read(s); first error: %s", skipped, tostring(firstErr)))
    end
    push("hooks", "info", 0, string.format("Hook check read %d target key(s), observed %d non-C function(s), skipped %d read(s)", checked, observed, skipped))
end

local function probe_remotes()
    local startedAt = os.clock()
    local ok, descs = pcall(function() return ReplicatedStorage:GetDescendants() end)
    if not ok or type(descs) ~= "table" then
        push("remotes", "fail", 5, "ReplicatedStorage scan failed; all ReplicatedStorage descendants skipped: " .. tostring(descs))
        return
    end
    local hits, total, checked, skipped, firstErr = 0, 0, 0, 0, nil
    local stopped = false
    for _, d in ipairs(descs) do
        if scanBudgetSpent(startedAt, checked) or scanStopReason() then stopped = true; break end
        checked = checked + 1
        local itemOk, itemErr = pcall(function()
            if d:IsA("RemoteEvent") or d:IsA("RemoteFunction") or d:IsA("UnreliableRemoteEvent") then
                total = total + 1
                local kw = anyMatch(d.Name, SIG.remote)
                if kw then
                    hits = hits + 1
                    if hits <= 30 then
                        local p = Profiler.remotes[d.Name]
                        local info = p and string.format(" | %d calls", p.calls) or ""
                        push("remotes", "warn", 4,
                            string.format("'%s' [%s] at %s (kw: %s)%s", d.Name, d.ClassName, pathOf(d), kw, info),
                            {remoteName = d.Name})
                    end
                end
            end
        end)
        if not itemOk then
            skipped = skipped + 1
            firstErr = firstErr or tostring(itemErr)
        end
    end
    if stopped then
        push("remotes", "info", 0, string.format("Scan stopped after checking %d of %d ReplicatedStorage descendant(s); remaining descendants skipped", checked, #descs))
    end
    if skipped > 0 then
        push("remotes", "warn", 0, string.format("Skipped %d ReplicatedStorage descendant(s) after read errors; first error: %s", skipped, tostring(firstErr)))
    end
    if total == 0 and checked == 0 and not stopped and skipped == 0 then
        push("remotes", "skip", 0, "No remotes in RS")
    elseif total == 0 then
        push("remotes", "skip", 0, string.format("No remotes observed in %d checked ReplicatedStorage descendant(s)%s", checked, stopped and "; scan stopped early" or ""))
    elseif hits == 0 then
        push("remotes", "ok", 0, string.format("%d remotes, no name matches", total))
    elseif hits > 30 then
        push("remotes", "warn", 2, string.format("%d more remote name matches not shown (total %d matches across %d remotes)", hits - 30, hits, total))
    end
end

local function probe_scripts()
    local startedAt = os.clock()
    local rootSpecs = {
        {player, "PlayerScripts"}, {player, "PlayerGui"},
        {game, "StarterPlayer"}, {game, "StarterGui"}, {game, "StarterPack"},
    }
    local roots = {}
    local rootSkipped, rootErr = 0, nil
    for _, spec in ipairs(rootSpecs) do
        local ok, root = pcall(function() return spec[1]:FindFirstChild(spec[2]) end)
        if ok and root then roots[#roots+1] = root
        elseif not ok then rootSkipped = rootSkipped + 1; rootErr = rootErr or tostring(root) end
    end
    local scanned, nameHits, srcHits = 0, 0, 0
    local checked, skipped, firstErr, sourceSkipped, firstSourceErr = 0, 0, nil, 0, nil
    local stopped = false
    local budget = 40
    for _, root in ipairs(roots) do
        if scanBudgetSpent(startedAt, checked) or scanStopReason() then stopped = true; break end
        local ok, descs = pcall(function() return root:GetDescendants() end)
        if not ok or type(descs) ~= "table" then
            skipped = skipped + 1
            firstErr = firstErr or tostring(descs)
        else
            for _, d in ipairs(descs) do
                if scanBudgetSpent(startedAt, checked) or scanStopReason() then stopped = true; break end
                checked = checked + 1
                local itemOk, itemErr = pcall(function()
                    if d:IsA("BaseScript") then
                        scanned = scanned + 1
                        local path = pathOf(d)
                        local kw = anyMatch(d.Name, SIG.script)
                        if kw then
                            nameHits = nameHits + 1
                            if nameHits <= 25 then
                                push("scripts", "warn", 3,
                                    string.format("'%s' (%s) at %s (kw: %s)", d.Name, d.ClassName, path, kw),
                                    {scriptPath = path})
                            end
                        end
                        if features.decompile and budget > 0 and d:IsA("LocalScript") then
                            budget = budget - 1
                            local fnSrc
                            -- getscriptclosure only supplies a closure for read-only decompile; the closure is never called.
                            if type(getscriptclosure) == "function" then
                                local okC, fn = pcall(getscriptclosure, d)
                                if okC and type(fn) == "function" then
                                    local okD, sourceText = pcall(decompile, fn)
                                    if okD and type(sourceText) == "string" then
                                        fnSrc = sourceText
                                    else
                                        sourceSkipped = sourceSkipped + 1
                                        firstSourceErr = firstSourceErr or (okD and ("decompile returned " .. type(sourceText)) or tostring(sourceText))
                                    end
                                else
                                    sourceSkipped = sourceSkipped + 1
                                    firstSourceErr = firstSourceErr or (okC and ("getscriptclosure returned " .. type(fn)) or tostring(fn))
                                end
                            else
                                sourceSkipped = sourceSkipped + 1
                                firstSourceErr = firstSourceErr or "getscriptclosure unavailable"
                            end
                            if fnSrc then
                                local kw2 = anyMatch(fnSrc, SIG.source)
                                if kw2 then
                                    srcHits = srcHits + 1
                                    push("scripts", "warn", 8,
                                        string.format("'%s' source matched '%s' at %s", d.Name, kw2, path),
                                        {scriptPath = path})
                                end
                            end
                        end
                    end
                end)
                if not itemOk then
                    skipped = skipped + 1
                    firstErr = firstErr or tostring(itemErr)
                end
            end
        end
        if stopped then break end
    end
    if stopped then
        push("scripts", "info", 0, string.format("Script scan stopped after checking %d script-root descendant(s); remaining roots/descendants skipped", checked))
    end
    if rootSkipped > 0 then
        push("scripts", "warn", 0, string.format("Skipped %d script root lookup(s); their descendants not checked; first error: %s", rootSkipped, tostring(rootErr)))
    end
    if skipped > 0 then
        push("scripts", "warn", 0, string.format("Skipped %d script scan item(s) after read errors; first error: %s", skipped, tostring(firstErr)))
    end
    if sourceSkipped > 0 then
        push("scripts", "warn", 0, string.format("Skipped source read for %d LocalScript(s); first error: %s", sourceSkipped, tostring(firstSourceErr)))
    end
    if scanned == 0 then push("scripts", "skip", 0, string.format("No scripts observed in %d checked descendant(s)", checked))
    else push("scripts", "info", 0, string.format("%d BaseScripts checked across %d descendant(s), %d name matches, %d source matches", scanned, checked, nameHits, srcHits)) end
end

local function probe_character()
    local charOk, char = pcall(function() return player.Character end)
    if not charOk then push("character", "fail", 5, "Character scan failed; character checks skipped: " .. tostring(char)); return end
    if not char then push("character", "skip", 0, "Character not spawned"); return end
    local allowed = {
        Head=true, Torso=true, ["Left Arm"]=true, ["Right Arm"]=true, ["Left Leg"]=true, ["Right Leg"]=true,
        HumanoidRootPart=true, UpperTorso=true, LowerTorso=true, LeftUpperArm=true, LeftLowerArm=true,
        LeftHand=true, RightUpperArm=true, RightLowerArm=true, RightHand=true, LeftUpperLeg=true,
        LeftLowerLeg=true, LeftFoot=true, RightUpperLeg=true, RightLowerLeg=true, RightFoot=true, Handle=true,
    }
    local startedAt = os.clock()
    local childrenOk, children = pcall(function() return char:GetChildren() end)
    if not childrenOk or type(children) ~= "table" then
        push("character", "fail", 5, "Character child scan failed; all character children skipped: " .. tostring(children))
        return
    end
    local extra, hidden, checked, skipped, firstErr = 0, 0, 0, 0, nil
    local stopped = false
    for _, inst in ipairs(children) do
        if scanBudgetSpent(startedAt, checked) or scanStopReason() then stopped = true; break end
        checked = checked + 1
        local itemOk, info = pcall(function()
            if not inst:IsA("BasePart") then return nil end
            local name = inst.Name
            if allowed[name] then return nil end
            return {
                name = name,
                class = inst.ClassName,
                path = pathOf(inst),
                transparency = inst.Transparency,
                canCollide = inst.CanCollide,
            }
        end)
        if not itemOk then
            skipped = skipped + 1
            firstErr = firstErr or tostring(info)
        elseif type(info) == "table" then
            extra = extra + 1
            if extra <= 8 then
                push("character", "warn", 4,
                    string.format("Unexpected character part '%s' [%s] at %s", info.name, info.class, info.path))
            end
            if info.transparency >= 1 and info.canCollide == false then
                hidden = hidden + 1
                if hidden <= 8 then
                    push("character", "warn", 6,
                        string.format("Non-colliding fully transparent character part '%s' [%s] at %s (Transparency=%s CanCollide=%s)",
                            info.name, info.class, info.path, tostring(info.transparency), tostring(info.canCollide)))
                end
            end
        end
    end
    if stopped then
        push("character", "info", 0, string.format("Character scan stopped after checking %d of %d child(ren); remaining children skipped", checked, #children))
    end
    if skipped > 0 then
        push("character", "warn", 0, string.format("Character scan skipped %d child/read item(s); first error: %s", skipped, tostring(firstErr)))
    end
    if extra > 8 then
        push("character", "info", 0, string.format("%d more unexpected character part(s) not listed (total %d)", extra - 8, extra))
    end
    if hidden > 8 then
        push("character", "info", 0, string.format("%d more non-colliding transparent part(s) not listed (total %d)", hidden - 8, hidden))
    end
    local humOk, hum = pcall(function() return char:FindFirstChildOfClass("Humanoid") end)
    if not humOk then
        push("character", "warn", 0, "Humanoid lookup failed; Humanoid checks skipped: " .. tostring(hum))
    elseif hum then
        local readOk, ws, jp, hh = pcall(function() return hum.WalkSpeed, hum.JumpPower, hum.HipHeight end)
        if not readOk then
            push("character", "warn", 0, "Humanoid property read failed; WalkSpeed/JumpPower/HipHeight checks skipped: " .. tostring(ws))
        else
            push("character", "info", 0, string.format("WS=%s JP=%s HipH=%s",
                tostring(ws), tostring(jp), tostring(hh ~= nil and hh or "?")))
            if type(ws) == "number" and ws > 32 then
                push("character", "warn", 6, string.format("WalkSpeed observed %s (> 32)", tostring(ws)))
            end
        end
    else push("character", "warn", 5, "No Humanoid") end
end

local function probe_attributes()
    local startedAt = os.clock()
    local scanned, hits, skipped, firstErr = 0, 0, 0, nil
    local checked = 0
    local stopped = false
    local function scan(inst, label)
        local ok, attrs = pcall(function() return inst:GetAttributes() end)
        if not ok or type(attrs) ~= "table" then
            skipped = skipped + 1
            firstErr = firstErr or (label .. ": " .. tostring(attrs))
            return
        end
        for name in pairs(attrs) do
            if scanBudgetSpent(startedAt, checked) or scanStopReason() then stopped = true; break end
            checked = checked + 1
            if type(name) ~= "string" then
                skipped = skipped + 1
                firstErr = firstErr or (label .. ": non-string attribute name (" .. type(name) .. ")")
            else
                scanned = scanned + 1
                local kw = anyMatch(name, SIG.attr)
                if kw then
                    hits = hits + 1
                    if hits <= 25 then push("attributes", "warn", 4, string.format("%s.%s (kw: %s)", label, name, kw)) end
                end
            end
        end
    end
    local playerOk, playerErr = pcall(scan, player, "Player")
    if not playerOk then skipped = skipped + 1; firstErr = firstErr or ("Player scan: " .. tostring(playerErr)) end
    if not stopped then
        local charOk, char = pcall(function() return player.Character end)
        if not charOk then
            skipped = skipped + 1
            firstErr = firstErr or ("Character read: " .. tostring(char))
        elseif char then
            local scanOk, scanErr = pcall(scan, char, "Character")
            if not scanOk then skipped = skipped + 1; firstErr = firstErr or ("Character scan: " .. tostring(scanErr)) end
        end
    end
    if stopped then
        push("attributes", "info", 0, string.format("Attribute scan stopped after checking %d attribute(s); remaining attributes skipped", checked))
    end
    if skipped > 0 then
        push("attributes", "warn", 0, string.format("Attribute scan skipped %d container/item read(s); first error: %s", skipped, tostring(firstErr)))
    end
    if hits > 25 then
        push("attributes", "info", 0, string.format("%d more attribute name matches not shown (total %d)", hits - 25, hits))
    end
    push("attributes", "info", 0, string.format("%d attrs checked, %d keyword matches", scanned, hits))
end

local function probe_tags()
    local startedAt = os.clock()
    local ok, all = pcall(function() return CollectionService:GetAllTags() end)
    if not ok or type(all) ~= "table" then
        push("tags", "skip", 0, "CollectionService tag list unavailable; tag scan skipped: " .. tostring(all))
        return
    end
    local hits, checked, skipped, firstErr = 0, 0, 0, nil
    local stopped = false
    for i = 1, #all do
        if scanBudgetSpent(startedAt, checked) or scanStopReason() then stopped = true; break end
        checked = checked + 1
        local tagOk, tag = pcall(function() return all[i] end)
        if not tagOk then
            skipped = skipped + 1
            firstErr = firstErr or tostring(tag)
        elseif type(tag) ~= "string" then
            skipped = skipped + 1
            firstErr = firstErr or ("non-string tag (" .. type(tag) .. ")")
        else
            local kw = anyMatch(tag, SIG.tag)
            if kw then
                hits = hits + 1
                if hits <= 20 then push("tags", "warn", 3, string.format("Tag '%s' (kw: %s)", tag, kw)) end
            end
        end
    end
    if stopped then
        push("tags", "info", 0, string.format("Tag scan stopped after checking %d of %d tag(s); remaining tags skipped", checked, #all))
    end
    if skipped > 0 then
        push("tags", "warn", 0, string.format("Tag scan skipped %d item read(s); first error: %s", skipped, tostring(firstErr)))
    end
    if hits > 20 then
        push("tags", "info", 0, string.format("%d more tag matches not shown (total %d)", hits - 20, hits))
    elseif hits == 0 then
        push("tags", "ok", 0, string.format("%d tags checked, no keyword matches", checked))
    end
end

local function probe_connections()
    if not features.getconnections then
        push("connections", "skip", 0, "getconnections unavailable; connection scan skipped")
        return
    end
    local targets = {}
    local charOk, char = pcall(function() return player.Character end)
    if not charOk then
        push("connections", "warn", 0, "Character read failed; character signal checks skipped: " .. tostring(char))
    elseif char then
        local gatherOk, gatherErr = pcall(function()
            local hum = char:FindFirstChildOfClass("Humanoid")
            if hum then
                table.insert(targets, {name="Humanoid.Changed", signal=hum.Changed})
                table.insert(targets, {name="Humanoid.StateChanged", signal=hum.StateChanged})
            end
            local hrp = char:FindFirstChild("HumanoidRootPart")
            if hrp then
                table.insert(targets, {name="HRP.Touched", signal=hrp.Touched})
            end
        end)
        if not gatherOk then
            push("connections", "warn", 0, "Some character signal targets could not be read; those checks skipped: " .. tostring(gatherErr))
        end
    end
    for _, t in ipairs(targets) do
        local ok, conns = pcall(getconnections, t.signal)
        if not ok or type(conns) ~= "table" then
            push("connections", "warn", 0, string.format("Connection check skipped for %s: %s", t.name, tostring(conns)))
        else
            push("connections", #conns > 25 and "warn" or "ok", #conns > 25 and 4 or 0,
                string.format("%s: %d connection(s) observed", t.name, #conns))
        end
    end
    if #targets == 0 then push("connections", "skip", 0, "No character signals to inspect") end
end

local function probe_behavioral()
    for name, p in pairs(Profiler.remotes) do
        if p.calls >= 3 then
            for field, c in pairs(p.corr) do
                if c.total > 0 and c.matched / c.total >= 0.6 and c.matched >= 3 then
                    push("remotes", "warn", 5, string.format(
                        "Behavioral: '%s' calls co-occurred with %s changes in %d/%d snapshots (observation only; cause not established)",
                        name, field, c.matched, c.total),
                        {remoteName = name})
                end
            end
        end
    end
end

-- ============================================================
-- 13. GUI — window, tabs, rows, and per-tab renderers
-- ============================================================
local screenGui = Instance.new("ScreenGui")
screenGui.Name = "ACProbeV7_" .. math.random(1000, 9999)
screenGui.ResetOnSpawn = false
screenGui.IgnoreGuiInset = true
local okP = pcall(function()
    local parent = nil
    if type(gethui) == "function" then
        local hui = safe(gethui)
        if typeof(hui) == "Instance" then parent = hui end
    end
    if not parent then parent = game:GetService("CoreGui") end
    if not parent then error("no GUI parent available") end
    screenGui.Parent = parent
end)
if not okP then
    local playerGui = player:FindFirstChildOfClass("PlayerGui")
    if playerGui then
        screenGui.Parent = playerGui
    else
        if type(warn) == "function" then
            pcall(warn, "Anticheat Probe: no GUI parent available (gethui, CoreGui, and PlayerGui all failed)")
        end
        return
    end
end

local GUI_WIDTH, GUI_HEIGHT = 940, 680
local main = Instance.new("Frame")
main.Size = UDim2.new(0, GUI_WIDTH, 0, GUI_HEIGHT)
main.AnchorPoint = Vector2.new(0.5, 0.5)
main.Position = UDim2.new(0.5, 0, 0.5, 0)
main.BackgroundColor3 = Color3.fromRGB(18, 18, 22)
main.BorderSizePixel = 0
main.Active = true
main.Draggable = true
main.Parent = screenGui
Instance.new("UICorner", main).CornerRadius = UDim.new(0, 8)
local mainScale = Instance.new("UIScale")
mainScale.Parent = main
local function updateWindowScale()
    local viewport = workspace and workspace.CurrentCamera and workspace.CurrentCamera.ViewportSize
        or Vector2.new(GUI_WIDTH, GUI_HEIGHT)
    local scale = math.min(1, (viewport.X - 16) / GUI_WIDTH, (viewport.Y - 16) / GUI_HEIGHT)
    mainScale.Scale = math.max(0.3, scale)
end
updateWindowScale()
local viewportConn
pcall(function()
    viewportConn = workspace.CurrentCamera:GetPropertyChangedSignal("ViewportSize"):Connect(updateWindowScale)
end)

local titleBar = Instance.new("Frame")
titleBar.Size = UDim2.new(1, 0, 0, 72)
titleBar.BackgroundColor3 = Color3.fromRGB(28, 28, 34)
titleBar.BorderSizePixel = 0
titleBar.Parent = main
Instance.new("UICorner", titleBar).CornerRadius = UDim.new(0, 8)

local titleLabel = Instance.new("TextLabel")
titleLabel.Text = "  Anticheat Probe v7"
titleLabel.Size = UDim2.new(1, -16, 0, 48)
titleLabel.Position = UDim2.new(0, 8, 0, 20)
titleLabel.BackgroundTransparency = 1
titleLabel.TextColor3 = Color3.fromRGB(230, 230, 235)
titleLabel.TextXAlignment = Enum.TextXAlignment.Left
titleLabel.TextYAlignment = Enum.TextYAlignment.Top
titleLabel.TextWrapped = true
titleLabel.Font = Enum.Font.GothamBold
titleLabel.TextSize = 12
titleLabel.Parent = titleBar

local headerInfo = Instance.new("TextLabel")
headerInfo.Text = ""
headerInfo.Size = UDim2.new(1, -16, 0, 18)
headerInfo.Position = UDim2.new(0, 8, 0, 2)
headerInfo.BackgroundTransparency = 1
headerInfo.TextColor3 = Color3.fromRGB(140, 160, 210)
headerInfo.TextXAlignment = Enum.TextXAlignment.Right
headerInfo.TextTruncate = Enum.TextTruncate.AtEnd
headerInfo.Font = Enum.Font.Code
headerInfo.TextSize = 11
headerInfo.Parent = titleBar

local summaryBar = Instance.new("Frame")
summaryBar.Size = UDim2.new(1, -16, 0, 56)
summaryBar.Position = UDim2.new(0, 8, 0, 78)
summaryBar.BackgroundColor3 = Color3.fromRGB(14, 14, 18)
summaryBar.BorderSizePixel = 0
summaryBar.Parent = main
Instance.new("UICorner", summaryBar).CornerRadius = UDim.new(0, 6)

local threatFill = Instance.new("Frame")
threatFill.Size = UDim2.new(0, 0, 1, 0)
threatFill.BackgroundColor3 = Color3.fromRGB(80, 200, 120)
threatFill.BorderSizePixel = 0
threatFill.Parent = summaryBar
Instance.new("UICorner", threatFill).CornerRadius = UDim.new(0, 6)

local threatLabel = Instance.new("TextLabel")
threatLabel.Text = "  Signal score: --"
threatLabel.Size = UDim2.new(1, -8, 0, 24)
threatLabel.BackgroundTransparency = 1
threatLabel.TextColor3 = Color3.fromRGB(240, 240, 245)
threatLabel.TextXAlignment = Enum.TextXAlignment.Left
threatLabel.Font = Enum.Font.GothamBold
threatLabel.TextSize = 13
threatLabel.ZIndex = 2
threatLabel.Parent = summaryBar

local archLabel = Instance.new("TextLabel")
archLabel.Text = "  Architecture: --"
archLabel.Size = UDim2.new(1, -8, 0, 24)
archLabel.Position = UDim2.new(0, 0, 0, 26)
archLabel.BackgroundTransparency = 1
archLabel.TextColor3 = Color3.fromRGB(200, 200, 215)
archLabel.TextXAlignment = Enum.TextXAlignment.Left
archLabel.Font = Enum.Font.GothamMedium
archLabel.TextSize = 12
archLabel.ZIndex = 2
archLabel.Parent = summaryBar

local tabBar = Instance.new("Frame")
tabBar.Size = UDim2.new(1, -16, 0, 30)
tabBar.Position = UDim2.new(0, 8, 0, 140)
tabBar.BackgroundTransparency = 1
tabBar.Parent = main
local tabLayout = Instance.new("UIListLayout")
tabLayout.FillDirection = Enum.FillDirection.Horizontal
tabLayout.Padding = UDim.new(0, 3)
tabLayout.Parent = tabBar

local tabs = {"Recs","Overview","Changes","Outcomes","Detections","Probes","Live","Hook Checks","Test","Fingerprint"}
local tabButtons, tabContents = {}, {}

local contentHolder = Instance.new("Frame")
contentHolder.Size = UDim2.new(1, -16, 1, -272)
contentHolder.Position = UDim2.new(0, 8, 0, 176)
contentHolder.BackgroundTransparency = 1
contentHolder.Parent = main

local function makeTab(name)
    local b = Instance.new("TextButton")
    b.Text = name
    b.Size = UDim2.new(0, 89, 1, 0)
    b.BackgroundColor3 = Color3.fromRGB(28, 28, 34)
    b.TextColor3 = Color3.fromRGB(200, 200, 210)
    b.Font = Enum.Font.GothamSemibold
    b.TextSize = 11
    b.BorderSizePixel = 0
    b.Parent = tabBar
    Instance.new("UICorner", b).CornerRadius = UDim.new(0, 6)
    tabButtons[name] = b
    local sf = Instance.new("ScrollingFrame")
    sf.Size = UDim2.new(1, 0, 1, 0)
    sf.BackgroundColor3 = Color3.fromRGB(14, 14, 18)
    sf.BorderSizePixel = 0
    sf.ScrollBarThickness = 6
    sf.CanvasSize = UDim2.new(0, 0, 0, 0)
    sf.AutomaticCanvasSize = Enum.AutomaticSize.Y
    sf.Visible = false
    sf.Parent = contentHolder
    Instance.new("UICorner", sf).CornerRadius = UDim.new(0, 6)
    local ll = Instance.new("UIListLayout", sf)
    ll.Padding = UDim.new(0, 2)
    ll.SortOrder = Enum.SortOrder.LayoutOrder
    tabContents[name] = sf
end
for _, n in ipairs(tabs) do makeTab(n) end

local function setTab(name)
    for n, b in pairs(tabButtons) do
        b.BackgroundColor3 = (n == name) and Color3.fromRGB(50, 90, 70) or Color3.fromRGB(28, 28, 34)
        b.TextColor3 = (n == name) and Color3.fromRGB(240, 240, 245) or Color3.fromRGB(200, 200, 210)
    end
    for n, sf in pairs(tabContents) do sf.Visible = (n == name) end
end
for name, btn in pairs(tabButtons) do
    btn.MouseButton1Click:Connect(function() setTab(name) end)
end

local bottom = Instance.new("Frame")
bottom.Size = UDim2.new(1, -16, 0, 40)
bottom.Position = UDim2.new(0, 8, 1, -48)
bottom.BackgroundTransparency = 1
bottom.Parent = main

local function makeButton(text, xScale, xOffset, color)
    local b = Instance.new("TextButton")
    b.Text = text
    b.Size = UDim2.new(xScale, xOffset, 1, 0)
    b.BackgroundColor3 = color or Color3.fromRGB(45, 45, 55)
    b.TextColor3 = Color3.fromRGB(230, 230, 235)
    b.Font = Enum.Font.GothamSemibold
    b.TextSize = 12
    b.BorderSizePixel = 0
    b.Parent = bottom
    Instance.new("UICorner", b).CornerRadius = UDim.new(0, 6)
    return b
end

local runBtn    = makeButton("Run All",   0.14, -2, Color3.fromRGB(40, 120, 80));  runBtn.Position    = UDim2.new(0,    0, 0, 0)
local probeBtn  = makeButton("Probe",     0.11, -2, Color3.fromRGB(180, 120, 40)); probeBtn.Position  = UDim2.new(0.14, 2, 0, 0)
local liveBtn   = makeButton("Live: Off", 0.12, -2, Color3.fromRGB(45, 45, 55)); liveBtn.Position   = UDim2.new(0.25, 4, 0, 0)
local exportBtn = makeButton("JSON",      0.10, -2, Color3.fromRGB(45, 100, 150));  exportBtn.Position = UDim2.new(0.37, 6, 0, 0)
local wipeBtn   = makeButton("Wipe",      0.10, -2, Color3.fromRGB(100, 50, 50));   wipeBtn.Position   = UDim2.new(0.47, 8, 0, 0)
local closeBtn  = makeButton("Close",     0.10, -2, Color3.fromRGB(120, 50, 50));   closeBtn.Position  = UDim2.new(0.88, 14, 0, 0)

-- Render helpers
-- Forward declaration: AutoProbe is assigned in section 14; renderers read its results.
local AutoProbe
local levels = {
    ok={icon="✓",color=Color3.fromRGB(80,200,120)}, info={icon="•",color=Color3.fromRGB(140,160,210)},
    warn={icon="!",color=Color3.fromRGB(230,180,80)}, fail={icon="✗",color=Color3.fromRGB(230,90,90)},
    skip={icon="─",color=Color3.fromRGB(120,120,130)},
}
local orderCounter = 0
local function nextOrder() orderCounter = orderCounter + 1; return orderCounter end
local function clearTab(name)
    for _, c in ipairs(tabContents[name]:GetChildren()) do
        if c:IsA("Frame") or c:IsA("TextButton") then c:Destroy() end
    end
end
local function addHeader(tab, text)
    local h = Instance.new("Frame")
    h.Size = UDim2.new(1, 0, 0, 24)
    h.BackgroundColor3 = Color3.fromRGB(24, 24, 30)
    h.BorderSizePixel = 0
    h.Parent = tabContents[tab]
    h.LayoutOrder = nextOrder()
    local l = Instance.new("TextLabel")
    l.Text = "  " .. text
    l.Size = UDim2.new(1, 0, 1, 0)
    l.BackgroundTransparency = 1
    l.TextColor3 = Color3.fromRGB(200, 200, 220)
    l.TextXAlignment = Enum.TextXAlignment.Left
    l.Font = Enum.Font.GothamBold
    l.TextSize = 12
    l.Parent = h
end
local function rowHeightFor(text, hasMeta)
    local limit = hasMeta and 64 or 78
    local lines = 0
    local value = tostring(text) .. "\n"
    for line in value:gmatch("(.-)\n") do
        lines = lines + math.max(1, math.ceil(#line / limit))
    end
    if lines < 1 then lines = 1 end
    return math.max(20, lines * 15 + 5)
end
local function addRow(tab, level, text, meta, onClick)
    local info = levels[level] or levels.info
    local btn = Instance.new("TextButton")
    btn.Size = UDim2.new(1, 0, 0, rowHeightFor(text, meta ~= nil))
    btn.BackgroundColor3 = Color3.fromRGB(18, 18, 22)
    btn.BorderSizePixel = 0
    btn.AutoButtonColor = onClick ~= nil
    btn.Text = ""
    btn.Parent = tabContents[tab]
    btn.LayoutOrder = nextOrder()
    if onClick then btn.MouseButton1Click:Connect(onClick) end

    local icon = Instance.new("TextLabel")
    icon.Text = info.icon
    icon.Size = UDim2.new(0, 22, 1, 0)
    icon.Position = UDim2.new(0, 4, 0, 0)
    icon.BackgroundTransparency = 1
    icon.TextColor3 = info.color
    icon.Font = Enum.Font.Code
    icon.TextSize = 12
    icon.Parent = btn

    local lbl = Instance.new("TextLabel")
    lbl.Text = text
    lbl.Size = UDim2.new(1, meta and -170 or -30, 1, 0)
    lbl.Position = UDim2.new(0, 26, 0, 0)
    lbl.BackgroundTransparency = 1
    lbl.TextColor3 = Color3.fromRGB(210, 210, 220)
    lbl.TextXAlignment = Enum.TextXAlignment.Left
    lbl.Font = Enum.Font.Code
    lbl.TextSize = 11
    lbl.TextWrapped = true
    lbl.Parent = btn

    if meta then
        local m = Instance.new("TextLabel")
        m.Text = meta
        m.Size = UDim2.new(0, 140, 1, 0)
        m.Position = UDim2.new(1, -142, 0, 0)
        m.BackgroundTransparency = 1
        m.TextColor3 = Color3.fromRGB(140, 150, 170)
        m.TextXAlignment = Enum.TextXAlignment.Right
        m.Font = Enum.Font.Code
        m.TextSize = 10
        m.Parent = btn
    end
end

local function entryMeta(e)
    local parts = {}
    if (e.count or 1) > 1 then parts[#parts+1] = "×" .. e.count end
    if e.firstSeen and (os.time() - e.firstSeen) > 60 then parts[#parts+1] = fmtAgo(e.firstSeen) end
    return #parts > 0 and table.concat(parts, " · ") or nil
end

local function scoreAll()
    local t = 0
    for cat, list in pairs(findings) do
        for _, f in ipairs(list) do
            if not Baseline[findingKey(cat, f)] then
                local w = f.weight or 0
                if w > 0 then t = t + w end
            end
        end
    end
    return math.max(0, math.min(100, t))
end
local function threatBand(s)
    if s < 15 then return "No scored signals", Color3.fromRGB(80,200,120)
    elseif s < 35 then return "Low signals", Color3.fromRGB(90,160,230)
    elseif s < 60 then return "Some signals", Color3.fromRGB(230,190,80)
    elseif s < 85 then return "Many signals", Color3.fromRGB(230,130,70)
    else return "Numerous signals", Color3.fromRGB(230,80,80) end
end

local function renderRecommendations()
    addHeader("Recs", "Recommended next steps")
    if #Recommendations.items == 0 then
        addRow("Recs", "info", "No recommendations yet — recommendations come from scan results, outcomes, and local hook checks")
    else
        for _, r in ipairs(Recommendations.items) do
            local lvl = (r.priority == "fail" and "fail") or (r.priority == "high" and "warn")
                        or (r.priority == "warn" and "warn") or "info"
            addRow("Recs", lvl, r.text)
        end
        addHeader("Recs", "Quick actions")
        addRow("Recs", "info", "→ Probe tab: authorized-only property tests with conditional cleanup")
        addRow("Recs", "info", "→ Hook Checks tab: local results are heuristics, not assurance about detection")
        addRow("Recs", "info", "→ Detections tab: click to cycle reputation; Shift-click to toggle baseline")
    end
    addHeader("Recs", "Controls (bottom bar, left to right)")
    addRow("Recs", "info", "Run All — scan again now; refused while startup, a scan, or a Probe runs")
    addRow("Recs", "info", "Probe — click twice within 5 s: first arms Confirm probe; next raises WalkSpeed +20%, JumpPower +50%, HipHeight +3 for 2 s each, then restores unchanged values")
    addRow("Recs", "info", "Live: Off / On / Paused — opt-in local observer; Pause tries to remove it")
    addRow("Recs", "info", "JSON — copy the current snapshot to the clipboard; nothing is uploaded")
    addRow("Recs", "info", "Wipe — click twice within 3 s: first arms Confirm wipe; next stops Live, clears memory and pending outcome monitors, and tries to delete the saved file")
    addRow("Recs", "info", "Close — stop work, clean up, save, and remove this window")
end

local function renderOverview()
    local score = scoreAll()
    local band, color = threatBand(score)
    threatFill.Size = UDim2.new(score / 100, 0, 1, 0)
    threatFill.BackgroundColor3 = color
    threatLabel.Text = string.format("  Signal score: %d / 100  —  %s", score, band)
    if Fingerprint.primary then
        archLabel.Text = string.format("  Candidate: %s (%s heuristic confidence)  ·  Architecture: %s",
            Fingerprint.primary.name, Fingerprint.confidence, Arch.classification)
    else
        archLabel.Text = string.format("  Architecture: %s (%s confidence)", Arch.classification, Arch.confidence)
    end

    addHeader("Overview", "Executor + Compat")
    addRow("Overview", Compat.score >= 80 and "ok" or (Compat.score >= 50 and "warn" or "fail"),
        string.format("%s v%s · %s", Executor.name, Executor.version, Executor.os),
        string.format("compat %d%%", Compat.score))
    addRow("Overview", sUNC.count >= sUNC.total * 0.9 and "ok" or "warn",
        string.format("sUNC: %d/%d functions present", sUNC.count, sUNC.total),
        sUNC.count == sUNC.total and "full" or "partial")

    addHeader("Overview", "Analysis")
    addRow("Overview", score >= 60 and "fail" or (score >= 30 and "warn" or "ok"),
        string.format("%s · %d reasons · %d sessions loaded",
            Arch.classification, #Arch.reasons, #sessionHistory + 1))
    for _, r in ipairs(Arch.reasons) do addRow("Overview", "info", "  · " .. r) end

    addHeader("Overview", "Category weights")
    for _, cat in ipairs(CATEGORIES) do
        local list = findings[cat]
        local w, bad = 0, 0
        for _, f in ipairs(list) do
            if not Baseline[findingKey(cat, f)] then
                local fw = f.weight or 0
                if fw > 0 then w = w + fw end
                if f.level == "warn" or f.level == "fail" then bad = bad + 1 end
            end
        end
        addRow("Overview", bad > 0 and "warn" or "ok",
            string.format("%-12s  %d findings, %d flagged, weight %d", cat, #list, bad, w))
    end

    addHeader("Overview", "Session history")
    if loadNotice then addRow("Overview", "warn", "Saved snapshot not loaded: " .. loadNotice) end
    local allS = {}
    for _, s in ipairs(sessionHistory) do allS[#allS+1] = s end
    if not table.find(allS, currentSession) then allS[#allS+1] = currentSession end
    table.sort(allS, function(a, b) return (a.started or 0) > (b.started or 0) end)
    for i = 1, math.min(6, #allS) do
        local s = allS[i]
        local status = s.endReason or "open"
        if status == "open" and s.id ~= sessionId then status = "unknown" end
        local ts = s.started and os.date("%m-%d %H:%M", s.started) or "?"
        addRow("Overview", (status == "kicked" and "fail") or "info",
            string.format("%s  %s  %s  %d findings  %s",
                ts, (s.account or "?"):sub(1, 10), (s.executor or "?"):sub(1, 14), s.findingCount or 0, status))
    end
end

local function renderComparison()
    addHeader("Changes", "Current session vs previous saved session")
    if not currentSession.scanComplete then
        addRow("Changes", "skip", "Run All must complete before comparing sessions")
        return
    end
    local previous
    for _, session in ipairs(sessionHistory) do
        if type(session.findingsByKey) == "table" and session.scanComplete and session.detailsOmitted ~= true and
           (not previous or (session.started or 0) > (previous.started or 0)) then
            previous = session
        end
    end
    if not previous then
        addRow("Changes", "skip", "No compatible previous session. Run once more after rejoining to compare.")
        return
    end
    local old = previous.findingsByKey
    local now = currentSession.findingsByKey
    local changes = {}
    for key, entry in pairs(now) do
        local prior = old[key]
        if not prior then
            changes[#changes+1] = {kind="New", level="warn", key=key, entry=entry}
        elseif prior.level ~= entry.level or prior.weight ~= entry.weight then
            changes[#changes+1] = {kind="Changed", level="info", key=key, entry=entry,
                meta=string.format("%s/%s → %s/%s", prior.level or "?", prior.weight or 0,
                    entry.level or "?", entry.weight or 0)}
        end
    end
    for key, entry in pairs(old) do
        if not now[key] then changes[#changes+1] = {kind="Absent", level="info", key=key, entry=entry} end
    end
    table.sort(changes, function(a, b) return a.key < b.key end)
    addRow("Changes", "info", string.format("Previous: %s · %d change(s)",
        os.date("%Y-%m-%d %H:%M", previous.started or os.time()), #changes))
    if #changes == 0 then addRow("Changes", "ok", "No differences in recorded findings") end
    for i = 1, math.min(80, #changes) do
        local change = changes[i]
        addRow("Changes", change.level,
            string.format("%s [%s] %s", change.kind, change.entry.category or "?",
                change.entry.text or change.key), change.meta)
    end
    if #changes > 80 then addRow("Changes", "info", string.format("%d more changes omitted", #changes - 80)) end
    addRow("Changes", "info", "Absent means not observed this session; it does not prove removal.")
end

local function renderOutcomes()
    if #Outcomes.entries == 0 then
        addHeader("Outcomes", "Outcomes")
        addRow("Outcomes", "skip", "No outcomes yet — enable Live only in an authorized test environment")
        addRow("Outcomes", "info", "Outcomes record client-visible changes within 4 s of a name-matched remote call; cause is unknown.")
        addRow("Outcomes", "info", "Recorded changes: position >15 studs, WalkSpeed, JumpPower, HipHeight, health drop, tool removal, PlayerGui count, character removed.")
        return
    end
    addHeader("Outcomes", string.format("%d outcome(s) captured", #Outcomes.entries))
    for i = #Outcomes.entries, 1, -1 do
        local e = Outcomes.entries[i]
        local lvl = "info"
        for _, c in ipairs(e.consequences) do
            if c:find("kick") or c:find("teleport") then lvl = "fail" break end
            if c:find("WalkSpeed") or c:find("JumpPower") or c:find("HipHeight") or c:find("health") then lvl = "warn" end
        end
        addRow("Outcomes", lvl, string.format("%s  →  %s", e.remote, table.concat(e.consequences, " · ")),
            os.date("%H:%M:%S", e.at))
    end
end

-- Forward declaration: renderAll is assigned after the renderers below.
local renderAll
local function notify(text)
    titleLabel.Text = "  Anticheat Probe v7 — " .. text
end

local function reportFailure(label, err, suffix)
    titleLabel.Text = "  Anticheat Probe v7 — " .. label .. (suffix and ("; " .. suffix) or "")
    if type(warn) == "function" then pcall(warn, "Anticheat Probe " .. label .. ": " .. tostring(err)) end
end

local function renderDetections()
    local all = {}
    for _, cat in ipairs(CATEGORIES) do
        for _, f in ipairs(findings[cat] or {}) do
            local key = findingKey(cat, f)
            if f.level == "warn" or f.level == "fail" or Reputation.Get(key) == "confirmed_benign" then
                all[#all+1] = {cat=cat, f=f}
            end
        end
    end
    table.sort(all, function(a, b) return (a.f.weight or 0) > (b.f.weight or 0) end)

    if #all == 0 then
        addHeader("Detections", "Detections")
        addRow("Detections", "ok", "No active detections")
        return
    end
    addHeader("Detections", string.format("%d reviewable · click: reputation, Shift-click: baseline", #all))
    for i = 1, math.min(60, #all) do
        local it = all[i]
        local key = findingKey(it.cat, it.f)
        local rep = Reputation.Get(key)
        local base = Baseline[key]
        local tag = ""
        if rep ~= "unknown" then tag = "[" .. rep .. "] " end
        if base then tag = tag .. "[baseline] " end
        addRow("Detections", it.f.level, tag .. "[" .. it.cat .. "] " .. it.f.text, entryMeta(it.f),
            function()
                local shiftDown = safe(function()
                    return UserInputService:IsKeyDown(Enum.KeyCode.LeftShift)
                        or UserInputService:IsKeyDown(Enum.KeyCode.RightShift)
                end) == true
                if shiftDown then
                    if Baseline[key] then
                        Baseline[key] = nil
                        local finding = findingsIndex[key]
                        if finding then applyFindingState(finding, key) end
                    elseif countKeys(Baseline) < MAX_BASELINE then
                        Baseline[key] = true
                        local finding = findingsIndex[key]
                        if finding then applyFindingState(finding, key) end
                    else
                        notify("baseline limit reached; no change made")
                        return
                    end
                else
                    local cur = Reputation.Get(key)
                    local nxt = cur == "unknown" and "suspect"
                        or cur == "suspect" and "confirmed_ac"
                        or cur == "confirmed_ac" and "confirmed_benign"
                        or "unknown"
                    Reputation.Set(key, nxt)
                end
                local saved, saveErr = saveNow()
                renderAll()
                if not saved then reportFailure("detections save failed", saveErr) end
            end)
    end
    if #all > 60 then
        addRow("Detections", "info", string.format("  … and %d more detections not shown", #all - 60))
    end
    addHeader("Detections", "Baseline controls")
    addRow("Detections", "info", "Shift-click any row to mark/unmark baseline (excluded from score).")
    addRow("Detections", "info", string.format("Baseline count: %d", countKeys(Baseline)))
end

local function renderProbes()
    addHeader("Probes", "Temporary property tests (conditional cleanup)")
    if #AutoProbe.results == 0 then
        addRow("Probes", "skip", "No probes run yet — click Probe twice within 5 seconds to confirm")
        addRow("Probes", "warn", "Use only in an experience you own or are authorized to test.")
        addRow("Probes", "info", "Temporary local state changes are restored only if the value was not changed independently.")
        addRow("Probes", "info", "Remote calls in the observation window are not attributed to the state change.")
        return
    end
    for _, r in ipairs(AutoProbe.results) do
        local lvl = (r.level == "warn" and "warn") or (r.level == "fail" and "fail")
                    or (r.level == "skip" and "skip") or (r.level == "info" and "info") or "ok"
        addRow("Probes", lvl, r.name .. " — " .. (r.msg or ""))
    end
    addRow("Probes", "info", "Remote-call timing is observational, not evidence of causation.")
end

local function renderLive()
    addHeader("Live", "Behavioral profiles + callstack")
    local hookStatus = Profiler.detachFailed and "detach failed; observer inactive"
        or (Profiler.installed and "attached" or "not installed")
    local errorText = string.format("profiler errors: %d", Profiler.errors)
    if Profiler.renderErrors > 0 then
        errorText = errorText .. string.format(" · render errors: %d", Profiler.renderErrors)
    end
    addRow("Live", "info", string.format("Hook: %s · state: %s · recording: %s · %s",
        hookStatus, Profiler.state, Profiler.active and "on" or "paused", errorText))
    local sorted = {}
    for _, p in pairs(Profiler.remotes) do if p.calls >= 1 then sorted[#sorted+1] = p end end
    table.sort(sorted, function(a, b) return a.calls > b.calls end)
    if #sorted == 0 then addRow("Live", "skip", "No remote calls observed"); return end
    for i = 1, math.min(20, #sorted) do
        local p = sorted[i]
        local shapeCount = countKeys(p.shapes)
        local corrStr = ""
        for field, c in pairs(p.corr) do
            if c.total > 0 and c.matched / c.total >= 0.5 then
                corrStr = corrStr .. string.format(" %s=%d%%", field, math.floor(c.matched/c.total*100))
            end
        end
        addRow("Live", p.suspicious and "warn" or "info",
            string.format("%s  calls=%d shapes=%d%s",
                p.name, p.calls, shapeCount, corrStr))
        local callers = {}
        for path, count in pairs(p.callers) do table.insert(callers, {path=path, count=count}) end
        table.sort(callers, function(a, b) return a.count > b.count end)
        for i2 = 1, math.min(2, #callers) do
            addRow("Live", "info", string.format("  ← %s (%d×)", callers[i2].path, callers[i2].count))
        end
    end
    if #sorted > 20 then
        addRow("Live", "info", string.format("  … and %d more profiles not shown", #sorted - 20))
    end
end

local function renderStealth()
    runStealth()
    addHeader("Hook Checks", string.format("Local heuristics: %d/%d passed",
        Stealth.score, Stealth.total))
    if #Stealth.tests == 0 then
        addRow("Hook Checks", "skip", "No local hook checks available")
        return
    end
    for _, t in ipairs(Stealth.tests) do
        addRow("Hook Checks", t.ok and "ok" or (t.weight >= 3 and "warn" or "info"),
            string.format("[w%d] %s — %s", t.weight, t.name, t.msg))
    end
    addHeader("Hook Checks", "Interpretation")
    addRow("Hook Checks", "info", "These report local function properties only; they do not predict experience-side detection.")
    addRow("Hook Checks", "info", "Live installs a temporary local observer. Pause Live to stop recording and attempt to detach it.")
end

local function renderTest()
    addHeader("Test", string.format("Compat %d/%d (%d%%) · sUNC %d/%d",
        Compat.passed, Compat.total, Compat.score, sUNC.count, sUNC.total))
    addRow("Test", sUNC.count == sUNC.total and "ok" or "warn",
        string.format("sUNC: %d/%d present", sUNC.count, sUNC.total),
        sUNC.count == sUNC.total and "full sUNC" or "partial")
    if #sUNC.missing > 0 then
        addRow("Test", "info", "sUNC missing: " .. table.concat(sUNC.missing, ", "))
    end
    addHeader("Test", "Detailed")
    for _, r in ipairs(Compat.results) do
        addRow("Test", r.ok and "ok" or "fail",
            string.format("[w%d] %s — %s", r.weight, r.name, r.msg),
            r.ok and "pass" or "FAIL")
    end
end

local function renderFingerprint()
    addHeader("Fingerprint", "Candidate matches; coverage is not proof of identity")
    if #Fingerprint.matches == 0 then
        addRow("Fingerprint", "skip", "No fingerprint matches yet")
        return
    end
    for _, m in ipairs(Fingerprint.matches) do
        local lvl = (m.ratio >= 0.5 and m.matched >= 2) and "warn" or "info"
        addRow("Fingerprint", lvl,
            string.format("%s — %d/%d markers (%.0f%%)", m.name, m.matched, m.total, m.ratio*100))
        for _, hit in ipairs(m.hits) do
            addRow("Fingerprint", "info", "  · " .. hit)
        end
    end
    addHeader("Fingerprint", "How it works")
    addRow("Fingerprint", "info", "Markers read flagged non-baseline findings: remote names, script names, source keywords and globals.")
    addRow("Fingerprint", "info", "Generic keywords overlap; matches are leads, not identifications.")
end

renderAll = function()
    orderCounter = 0
    for _, t in ipairs(tabs) do clearTab(t) end
    classifyArch()
    classifyFingerprint()
    generateRecommendations()
    headerInfo.Text = string.format("%s · %s · sUNC %d/%d · compat %d%%",
        Executor.name, Executor.os, sUNC.count, sUNC.total, Compat.score)
    renderRecommendations()
    renderOverview()
    renderComparison()
    renderOutcomes()
    renderDetections()
    renderProbes()
    renderLive()
    renderStealth()
    renderTest()
    renderFingerprint()
end

-- ============================================================
-- 14. AutoProbe (explicitly confirmed, cancellable, conditional cleanup)
-- ============================================================
AutoProbe = {results = {}, running = false, cancelRequested = false, autoLive = false, liveGeneration = 0}
-- Shared Live state read by Probe auto-live and the Live buttons.
local liveOn = false
local liveGeneration = 0
-- Forward declaration: stopLive is assigned in section 15; runAutoProbes and Close call it.
local stopLive

local function snapshotCounts()
    local counts = {}
    for name, profile in pairs(Profiler.remotes) do counts[name] = profile.calls end
    return counts
end

local function probeOne(name, setup, teardown, waitSec)
    if shutdownRequested or AutoProbe.cancelRequested then
        return {name=name, level="skip", msg="cancelled before start"}
    end
    local before = snapshotCounts()
    local setupOk, setupErr = pcall(setup)
    local cancelled = false
    if setupOk then
        local startedAt = os.clock()
        local attempts = 0
        local maxAttempts = math.ceil((waitSec or 2) / 0.05) + 1
        while os.clock() - startedAt < (waitSec or 2) and attempts < maxAttempts do
            if shutdownRequested or AutoProbe.cancelRequested then
                cancelled = true
                break
            end
            attempts = attempts + 1
            task.wait(0.05)
        end
    end
    local after = snapshotCounts()
    -- Always run cleanup, including after setup errors and close/cancel requests.
    local cleanupCallOk, cleanupResult, cleanupDetail = pcall(teardown)
    local cleanupOk = cleanupCallOk and cleanupResult ~= false
    if not cleanupCallOk then cleanupDetail = tostring(cleanupResult) end

    local observed = {}
    for remoteName, calls in pairs(after) do
        local delta = calls - (before[remoteName] or 0)
        if delta > 0 then observed[remoteName] = delta end
    end
    local summary, count = {}, 0
    for remoteName, calls in pairs(observed) do
        summary[#summary+1] = remoteName .. "(" .. calls .. ")"
        count = count + calls
    end
    table.sort(summary)

    local level, message
    if not setupOk then
        level, message = "fail", "setup failed: " .. tostring(setupErr)
    elseif not cleanupOk then
        level, message = "fail", "cleanup failed: " .. tostring(cleanupDetail or "unknown error")
    elseif cancelled then
        level, message = "skip", "cancelled; cleanup completed"
    else
        level = count > 0 and "info" or "ok"
        message = count > 0
            and ("remote calls during observation window (not attributed): " .. table.concat(summary, ", "))
            or "no remote calls observed during window"
    end
    if not cleanupOk and not setupOk then message = message .. "; cleanup failed: " .. tostring(cleanupDetail or "unknown error") end
    if cleanupOk and type(cleanupDetail) == "string" then message = message .. "; " .. cleanupDetail end
    return {name=name, level=level, msg=message, observed=observed, count=count, cancelled=cancelled}
end

local function runPropertyProbe(name, char, target, property, transform, waitSec)
    local original, probeValue, applied
    return probeOne(name, function()
        if not char.Parent or player.Character ~= char or target.Parent ~= char
           or char:FindFirstChildOfClass("Humanoid") ~= target then
            error("character changed before probe")
        end
        original = target[property]
        probeValue = transform(original)
        target[property] = probeValue
        applied = true
    end, function()
        -- Restore rule: restore only when this is still the active character's current Humanoid
        -- and the value still equals our probe value; otherwise preserve the newer value.
        -- Read the value back and report a failure if the restore does not hold.
        if not applied then return true end
        if not char.Parent or player.Character ~= char or target.Parent ~= char
           or char:FindFirstChildOfClass("Humanoid") ~= target then
            return true, "character changed; old object left untouched"
        end
        local readOk, current = pcall(function() return target[property] end)
        if not readOk then return false, "could not read value during cleanup" end
        if current ~= probeValue then return true, "value changed independently; preserved" end
        local restoreOk, restoreErr = pcall(function() target[property] = original end)
        if not restoreOk then return false, tostring(restoreErr) end
        local verifyOk, restored = pcall(function() return target[property] end)
        if not verifyOk then return false, "could not verify restored value" end
        if restored ~= original then
            return false, string.format("restore did not hold: %s ~= %s", tostring(restored), tostring(original))
        end
        return true
    end, waitSec)
end

local function runAutoProbes()
    if AutoProbe.running or shutdownRequested then return end
    AutoProbe.running = true
    AutoProbe.cancelRequested = false
    AutoProbe.results = {}
    titleLabel.Text = "  Anticheat Probe v7 — Probe running: WalkSpeed +20%, JumpPower +50%, HipHeight +3, 2 s each; restoring only unchanged values..."

    local runOk, runErr = pcall(function()
        local char, _, hum = getCharacterParts()
        if not char then
            table.insert(AutoProbe.results, {name="init", level="fail", msg="no character"})
            return
        end
        local probesToRun = {
            function() return runPropertyProbe("WalkSpeed +20%", char, hum, "WalkSpeed", function(value) return value * 1.2 end, 2) end,
            function() return runPropertyProbe("JumpPower +50%", char, hum, "JumpPower", function(value) return value * 1.5 end, 2) end,
            function() return runPropertyProbe("HipHeight +3", char, hum, "HipHeight", function(value) return value + 3 end, 2) end,
        }
        for index, runProbe in ipairs(probesToRun) do
            if shutdownRequested or AutoProbe.cancelRequested then break end
            if not char.Parent or player.Character ~= char then
                table.insert(AutoProbe.results, {name="remaining probes", level="skip", msg="character changed; sequence stopped"})
                break
            end
            table.insert(AutoProbe.results, runProbe())
            if index < #probesToRun and not shutdownRequested and not AutoProbe.cancelRequested then task.wait(0.5) end
        end
    end)
    if not runOk then
        table.insert(AutoProbe.results, {name="runner", level="fail", msg=tostring(runErr)})
    end
    AutoProbe.running = false
    -- If Probe turned Live on for this sequence and the user did not change it,
    -- detach the observer when the sequence ends. Close performs its own detach.
    local detachReport = nil
    if AutoProbe.autoLive and not shutdownRequested and liveOn
       and liveGeneration == AutoProbe.liveGeneration then
        if not stopLive() then
            detachReport = "observer could not be detached; reload the client"
        end
    end
    AutoProbe.autoLive = false
    local failure = nil
    for _, r in ipairs(AutoProbe.results) do
        if r.level == "fail" then failure = r.name .. " — " .. tostring(r.msg or "failed"); break end
    end
    if not shutdownRequested then
        local saved, saveErr = false, nil
        local finishOk, finishErr = pcall(function()
            saved, saveErr = saveNow()
            renderAll()
        end)
        if not finishOk then
            reportFailure("probe display failed", finishErr, detachReport or failure)
        elseif not saved then
            reportFailure("probe save failed", saveErr, detachReport or failure)
        elseif failure then
            notify("probe failure: " .. failure .. (detachReport and ("; " .. detachReport) or ""))
        elseif detachReport then
            notify(detachReport)
        else
            titleLabel.Text = "  Anticheat Probe v7"
        end
    end
end

-- ============================================================
-- 15. Runner + Live + Buttons
-- ============================================================
local running = false
local startupRunning = false
local function waitForIdle(timeoutSeconds)
    local limit = timeoutSeconds or 10
    local deadline = os.clock() + limit
    local attempts = 0
    local maxAttempts = math.ceil(limit / 0.05) + 1
    while (AutoProbe.running or running or startupRunning) and attempts < maxAttempts and os.clock() < deadline do
        attempts = attempts + 1
        task.wait(0.05)
    end
    return not (AutoProbe.running or running or startupRunning)
end
local probes = {
    {"hooks", probe_hooks, "hooks"}, {"remotes", probe_remotes, "remotes"}, {"scripts", probe_scripts, "scripts"},
    {"character", probe_character, "character"}, {"attributes", probe_attributes, "attributes"},
    {"tags", probe_tags, "tags"}, {"connections", probe_connections, "connections"},
    {"behavioral", probe_behavioral, "remotes"},
}

local function runAll()
    if shutdownRequested then return end
    if AutoProbe.running then notify("Run All refused: a probe sequence is running"); return end
    if running then notify("Run All refused: a scan is already running"); return end
    if startupRunning then notify("Run All refused: startup checks are still running"); return end
    running = true
    currentSession.scanComplete = false
    local placeOk, scanPlace = pcall(function() return game.PlaceId end)
    scanPlaceId = placeOk and scanPlace or nil
    local scanOk = true
    local stopReason = nil
    local loopOk, loopErr = pcall(function()
        for i, p in ipairs(probes) do
            stopReason = scanStopReason()
            if stopReason then scanOk = false; break end
            titleLabel.Text = string.format("  Anticheat Probe v7 — %d/%d: %s", i, #probes, p[1])
            local ok, err = pcall(p[2])
            if not ok then
                scanOk = false
                -- Crashed probes report into a declared category so the snapshot keeps them.
                push(p[3] or p[1], "fail", 5, "Probe '" .. p[1] .. "' crashed: " .. tostring(err) .. "; remaining checks in this probe skipped")
            end
            stopReason = scanStopReason()
            if stopReason then scanOk = false; break end
            saveNow()
            task.wait()
        end
    end)
    if not loopOk then
        scanOk = false
        pcall(push, "environment", "fail", 5, "Scan loop crashed: " .. tostring(loopErr) .. "; remaining probes skipped")
    end
    if not stopReason then
        stopReason = scanStopReason()
        if stopReason then scanOk = false end
    end
    scanPlaceId = nil
    running = false
    currentSession.scanComplete = scanOk
    if stopReason == "place" then
        notify("Scan stopped: place changed; remaining probes skipped and results not saved")
        return
    end
    if shutdownRequested or stopReason == "shutdown" then return end
    local saved, saveErr = false, nil
    local finishOk, finishErr = pcall(function()
        runStealth()
        saved, saveErr = saveNow()
        renderAll()
    end)
    if not finishOk then
        reportFailure("scan display failed", finishErr)
    elseif not saved then
        reportFailure("save failed", saveErr)
    else
        titleLabel.Text = "  Anticheat Probe v7"
    end
end

local function startLive()
    if liveOn or shutdownRequested then return false end
    if Profiler.detachFailed then
        liveBtn.Text = "Detach failed"
        notify("Live refused: the observer is not detached safely; reload the client")
        return false
    end
    if Profiler.state ~= "off" and Profiler.state ~= "paused" then
        if Profiler.state == "detach failed" then
            liveBtn.Text = "Detach failed"
            notify("Live refused: the observer is not detached safely; reload the client")
        else
            notify("Live refused: observer is busy (" .. tostring(Profiler.state) .. ")")
        end
        return false
    end
    local fromPaused = Profiler.state == "paused"
    if not moveLiveState(fromPaused and "resuming" or "installing") then return false end
    local installedOk, installState = installProfilerHook()
    if not installedOk then
        if installState == "detach failed" then
            Profiler.detachFailed = true
            moveLiveState("detach failed")
            liveBtn.Text = "Detach failed"
            notify("Live refused: observer could not be installed and relocked safely; reload the client")
        else
            moveLiveState(fromPaused and "paused" or "off")
            liveBtn.Text = "Hook unavailable"
            notify("Live refused: observer hook unavailable in this executor")
        end
        return false
    end
    if not Profiler.installed then
        moveLiveState(fromPaused and "paused" or "off")
        liveBtn.Text = "Hook unavailable"
        notify("Live refused: observer hook unavailable in this executor")
        return false
    end
    if not moveLiveState("on") then
        detachProfilerHook()
        return false
    end
    liveOn = true
    Profiler.active = true
    Profiler.hookBusy = false
    Profiler.placeId = game.PlaceId
    liveGeneration = liveGeneration + 1
    local generation = liveGeneration
    snapState()
    task.spawn(function()
        while liveOn and generation == liveGeneration and not shutdownRequested and screenGui.Parent ~= nil do
            local placeOk, placeNow = pcall(function() return game.PlaceId end)
            if placeOk and placeNow ~= Profiler.placeId then
                if not stopLive() then
                    notify("Live paused: place changed and observer could not be detached; reload the client")
                else
                    notify("Live paused: place changed; observer detached")
                end
                if not pcall(renderAll) then Profiler.renderErrors = Profiler.renderErrors + 1 end
                break
            end
            snapState()
            if not pcall(renderAll) then Profiler.renderErrors = Profiler.renderErrors + 1 end
            task.wait(2)
        end
    end)
    liveBtn.Text = "Live: On"
    liveBtn.BackgroundColor3 = Color3.fromRGB(40, 120, 80)
    return true
end
stopLive = function()
    liveGeneration = liveGeneration + 1
    liveOn = false
    Profiler.active = false
    -- Pause, Wipe, and Close share this detach path; failed detach blocks another install.
    local state = Profiler.state
    local detached
    if state == "on" then
        if not moveLiveState("pausing") then
            detached = false
        elseif not moveLiveState("detaching") then
            detached = false
        else
            detached = detachProfilerHook()
            if detached then
                moveLiveState("paused")
            else
                Profiler.detachFailed = true
                moveLiveState("detach failed")
            end
        end
    elseif state == "off" or state == "paused" then
        detached = true
    else
        detached = false
    end
    liveBtn.Text = detached and "Live: Paused" or "Detach failed"
    liveBtn.BackgroundColor3 = detached and Color3.fromRGB(45, 45, 55) or Color3.fromRGB(140, 65, 45)
    return detached
end

local function handleObserverShutdown(reason)
    shutdownRequested = true
    AutoProbe.cancelRequested = true
    if viewportConn then
        pcall(function() viewportConn:Disconnect() end)
        viewportConn = nil
    end
    local state = Profiler.state
    if state == "on" then
        if not stopLive() then
            if type(warn) == "function" then
                pcall(warn, "Anticheat Probe: observer could not be detached after " .. reason .. "; reload the client")
            end
        end
    end
    state = Profiler.state
    if state == "detach failed" then
        if type(warn) == "function" then
            pcall(warn, "Anticheat Probe: GUI ended while observer detach failed after " .. reason .. "; reload the client")
        end
        return
    end
    if state == "off" or state == "paused" then
        if moveLiveState("closed") then clearLoadedGuard() end
    elseif state == "on" or state == "installing" or state == "resuming" or state == "pausing" or state == "detaching" then
        if type(warn) == "function" then
            pcall(warn, "Anticheat Probe: GUI ended during Live state " .. state .. "; reload the client")
        end
    end
end
pcall(function() screenGui.Destroying:Connect(function() handleObserverShutdown("GUI destroy") end) end)
pcall(function() game.Destroying:Connect(function() handleObserverShutdown("game unload") end) end)

runBtn.MouseButton1Click:Connect(runAll)
local probeArmedUntil, probeArmToken = 0, 0
probeBtn.MouseButton1Click:Connect(function()
    if shutdownRequested then return end
    if AutoProbe.running or running or startupRunning then
        probeArmedUntil = 0
        probeArmToken = probeArmToken + 1
        probeBtn.Text = "Probe"
        local reason = AutoProbe.running and "a probe sequence is already running"
            or (running and "a scan is running")
            or "startup checks are still running"
        notify("Probe refused: " .. reason)
        return
    end
    if os.clock() > probeArmedUntil then
        probeArmedUntil = os.clock() + 5
        probeArmToken = probeArmToken + 1
        local token = probeArmToken
        local armedText = "  Anticheat Probe v7 — Probe armed: click Confirm probe within 5 s to raise local WalkSpeed by 20%, JumpPower by 50%, and HipHeight by 3, one at a time for 2 s each (about 7 s total); each value is restored only if the same character is active and the value still equals the probe value."
        probeBtn.Text = "Confirm probe"
        titleLabel.Text = armedText
        task.delay(5, function()
            if token == probeArmToken and not AutoProbe.running and probeBtn.Parent then
                probeArmedUntil = 0
                probeBtn.Text = "Probe"
                if titleLabel.Text == armedText then titleLabel.Text = "  Anticheat Probe v7" end
            end
        end)
        return
    end
    probeArmedUntil = 0
    probeArmToken = probeArmToken + 1
    probeBtn.Text = "Probe"
    local autoLive = false
    if not liveOn then
        if not startLive() then return end
        autoLive = true
    end
    AutoProbe.autoLive = autoLive
    AutoProbe.liveGeneration = liveGeneration
    task.spawn(runAutoProbes)
end)
liveBtn.MouseButton1Click:Connect(function()
    if shutdownRequested then return end
    if liveOn then
        if not stopLive() then notify("Live pause failed: observer could not be detached; reload the client") end
    else startLive() end
end)
exportBtn.MouseButton1Click:Connect(function()
    if not features.setclipboard then
        exportBtn.Text = "No clip"
        notify("JSON refused: clipboard unavailable in this executor")
        task.wait(1); exportBtn.Text = "JSON"; return
    end
    local snapOk, payload = pcall(buildSnapshot)
    if not snapOk or type(payload) ~= "table" then
        exportBtn.Text = "Snap err"
        notify("JSON failed: snapshot build failed: " .. tostring(payload))
        task.wait(1); exportBtn.Text = "JSON"; return
    end
    local score = scoreAll()
    payload.score = score
    payload.band = (threatBand(score))
    payload.sUNCStatus = {present=sUNC.present, missing=sUNC.missing, count=sUNC.count, total=sUNC.total}
    payload.fingerprintMatches = Fingerprint.matches
    payload.recommendations = Recommendations.items
    payload.compat = {score=Compat.score, passed=Compat.passed, failed=Compat.failed, results=Compat.results}
    payload.exportedAt = os.time()
    local ok, json = pcall(HttpService.JSONEncode, HttpService, payload)
    if not ok then
        exportBtn.Text = "Enc err"
        notify("JSON failed: encode failed: " .. tostring(json))
        task.wait(1); exportBtn.Text = "JSON"; return
    end
    -- Explicit-only rule: copy the JSON report only from this user click.
    local copied, copyErr = pcall(setclipboard, json)
    if not copied then
        exportBtn.Text = "Copy err"
        notify("JSON failed: clipboard copy failed: " .. tostring(copyErr))
        task.wait(1); exportBtn.Text = "JSON"; return
    end
    exportBtn.Text = "Copied!"
    task.wait(1); exportBtn.Text = "JSON"
end)
local wipeArmedUntil, wipeArmToken = 0, 0
wipeBtn.MouseButton1Click:Connect(function()
    if shutdownRequested then return end
    if os.clock() > wipeArmedUntil then
        wipeArmedUntil = os.clock() + 3
        wipeArmToken = wipeArmToken + 1
        local token = wipeArmToken
        local armedText = "  Anticheat Probe v7 — Wipe armed: click Confirm wipe within 3 s to stop Live, clear in-memory data and pending outcome monitors, and try to delete the saved snapshot and any leftover temporary file for this place."
        wipeBtn.Text = "Confirm wipe"
        titleLabel.Text = armedText
        task.delay(3, function()
            if token == wipeArmToken and not shutdownRequested and wipeBtn.Parent then
                wipeArmedUntil = 0
                wipeBtn.Text = "Wipe"
                if titleLabel.Text == armedText then titleLabel.Text = "  Anticheat Probe v7" end
            end
        end)
        return
    end
    wipeArmedUntil = 0
    wipeArmToken = wipeArmToken + 1
    if running or AutoProbe.running or startupRunning then
        wipeBtn.Text = "Busy"
        notify("Wipe refused: a scan or probe is running")
        task.delay(1, function() if wipeBtn.Parent and wipeBtn.Text == "Busy" then wipeBtn.Text = "Wipe" end end)
        return
    end
    wipeBtn.Text = "Wiping..."
    local hookDetached = true
    if liveOn or Profiler.installed or Profiler.detachFailed then hookDetached = stopLive() end
    Outcomes.generation = Outcomes.generation + 1
    Outcomes.active = {}
    local fileDeleted, deleteErr = persistDelete()
    local compatDeleted, compatErr = true, nil
    if compatTempLeftover then
        if type(delfile) ~= "function" or type(isfile) ~= "function" then
            compatDeleted = false
            compatErr = "file deletion unavailable"
        else
            local okDel, delErr = pcall(delfile, compatTempLeftover)
            local okCheck, stillExists = pcall(isfile, compatTempLeftover)
            if okCheck and stillExists == false then
                compatTempLeftover = nil
            else
                local reason = "file still exists"
                if not okDel then reason = tostring(delErr)
                elseif not okCheck then reason = "could not check file"
                elseif stillExists ~= false then reason = "file still exists" end
                compatDeleted = false
                compatErr = reason
            end
        end
    end
    for _, c in ipairs(CATEGORIES) do
        for i = #findings[c], 1, -1 do findings[c][i] = nil end
    end
    findingsIndex = {}; sessionHistory = {}
    Reputation.entries = {}; Baseline = {}
    currentSession.findingsByKey = {}
    currentSession.findingCount = 0
    currentSession.scanComplete = false
    findingsVersion = findingsVersion + 1
    Profiler.remotes = {}; Profiler.lastState = nil
    Profiler.remoteKinds = 0
    Profiler.suspiciousNames = {}; Profiler.suspiciousVersion = -1
    Profiler.errors, Profiler.renderErrors = 0, 0
    Outcomes.entries = {}; Outcomes.active = {}; AutoProbe.results = {}
    local fullyWiped = fileDeleted and compatDeleted
    renderAll()
    wipeBtn.Text = fullyWiped and "Wiped" or "Memory only"
    local issues = {}
    if not fileDeleted then issues[#issues+1] = "saved file not deleted: " .. tostring(deleteErr or "unknown reason") end
    if not compatDeleted then issues[#issues+1] = "compatibility temporary file not deleted: " .. tostring(compatErr or "unknown reason") .. " (" .. tostring(compatTempLeftover) .. ")" end
    if not hookDetached then issues[#issues+1] = "observer could not be detached; reload the client" end
    if #issues > 0 then
        titleLabel.Text = "In-memory data cleared; " .. table.concat(issues, "; ") .. "."
    else
        titleLabel.Text = "  Anticheat Probe v7 — in-memory data cleared; no saved snapshot remains"
    end
    task.wait(1)
    if wipeBtn.Parent then wipeBtn.Text = "Wipe" end
end)
local closePending, closeAnywayAvailable, closeWithoutSaveAvailable = false, false, false
closeBtn.MouseButton1Click:Connect(function()
    if closePending then return end
    if closeAnywayAvailable then
        -- The observer is inactive, but another hook may have replaced our metatable entry.
        -- Keep the load guard set so this session cannot stack another observer.
        moveLiveState("closed")
        screenGui:Destroy()
        return
    end
    if closeWithoutSaveAvailable then
        clearLoadedGuard()
        moveLiveState("closed")
        screenGui:Destroy()
        return
    end
    closePending = true
    shutdownRequested = true
    AutoProbe.cancelRequested = true
    closeBtn.Text = "Stopping..."
    task.spawn(function()
        if not waitForIdle(10) then
            closePending = false
            closeBtn.Text = "Close"
            notify("Close timed out while work was still stopping; click Close again")
            return
        end
        local detached = stopLive()
        if not detached then
            local saved, saveErr = saveNow()
            local detachMsg = "Could not detach the observer safely. Close anyway and reload the client."
            if not saved then detachMsg = detachMsg .. " Snapshot save failed: " .. tostring(saveErr) .. "." end
            titleLabel.Text = detachMsg
            closeBtn.Text = "Close anyway"
            closeAnywayAvailable = true
            closePending = false
            return
        end
        currentSession.endReason = "closed"
        currentSession.ended = os.time()
        local saved, saveErr = saveNow()
        if not saved then
            currentSession.endReason = nil
            currentSession.ended = nil
            notify("close save failed: " .. tostring(saveErr) .. ". Observer detached. Click Close again to close without saving.")
            closeBtn.Text = "Close anyway"
            closeWithoutSaveAvailable = true
            closePending = false
            return
        end
        clearLoadedGuard()
        moveLiveState("closed")
        screenGui:Destroy()
    end)
end)

-- ============================================================
-- 16. Kickoff — load guard, startup checks, first scan
-- ============================================================
setTab("Recs")
titleLabel.Text = "  Anticheat Probe v7 — compat test..."
if type(globalEnv) == "table" then pcall(function() globalEnv.ACProbeV7Loaded = loadedMarker end) end
startupRunning = true

task.spawn(function()
    local startupOk, startupErr = pcall(function()
        runCompat()
        runSUNC()
        currentSession.compatScore = Compat.score
        currentSession.sUNC = sUNC.count .. "/" .. sUNC.total

        local loaded, loadErr = persistLoad()
        loadNotice = loadErr
        local merged = 0
        if loaded then merged = mergeLoaded(loaded) end

        -- The global observer hook is intentionally installed only after Live is enabled.
        runStealth()
        renderAll()

        if merged > 0 then
            titleLabel.Text = string.format("  Anticheat Probe v7 — resumed %d findings", merged)
            task.wait(2)
        end
    end)
    startupRunning = false
    if startupOk then
        if not shutdownRequested then task.spawn(runAll) end
        return
    end
    shutdownRequested = true
    AutoProbe.cancelRequested = true
    closePending = true
    reportFailure("startup failed", startupErr, "see executor error output")
    task.spawn(function()
        if not waitForIdle(10) then
            titleLabel.Text = "Startup failed; cleanup timed out while work was still stopping. Click Close again or reload the client."
            closeBtn.Text = "Close"
            closePending = false
            return
        end
        if stopLive() then
            clearLoadedGuard()
            moveLiveState("closed")
            screenGui:Destroy()
        else
            titleLabel.Text = "Startup failed; observer could not be detached. Reload the client."
            closeBtn.Text = "Close anyway"
            closeAnywayAvailable = true
            closePending = false
        end
    end)
end)
