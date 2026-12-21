"""Static helper checks for main.lua that do not need a Lua parser.

A small tokenizer removes comments and string literals. The checker then
collects local function definitions, local names, parameters and loop
variables, and compares them with every bare ``name(`` call. It does not model
block scope or shadowing, so it is a coarse check, but it catches a call to a
helper that is not defined, a helper that is never used, and a helper defined
twice.
"""
from pathlib import Path
import re
import unittest


SOURCE = (Path(__file__).resolve().parents[1] / "main.lua").read_text(encoding="utf-8")

KEYWORDS = {
    "and", "break", "do", "else", "elseif", "end", "false", "for", "function",
    "goto", "if", "in", "local", "nil", "not", "or", "repeat", "return", "then",
    "true", "until", "while",
}

GLOBALS = {
    "assert", "collectgarbage", "error", "getmetatable", "ipairs", "next", "pairs",
    "pcall", "print", "rawequal", "rawget", "rawlen", "rawset", "require", "select",
    "setmetatable", "tonumber", "tostring", "type", "unpack", "warn", "xpcall",
    "typeof", "newproxy", "tick", "time", "wait", "spawn", "delay", "settings",
    "shared", "Instance", "Color3", "UDim2", "UDim", "Vector2", "Vector3", "CFrame",
    "Enum", "TweenInfo", "NumberRange", "Ray", "Rect", "Region3", "game", "workspace",
    "script", "debug", "os", "math", "string", "table", "utf8", "coroutine", "bit32",
    "newcclosure", "getnamecallmethod", "iscclosure", "checkcaller", "gethui",
    "getgenv", "getfenv", "setfenv", "identifyexecutor", "getexecutorname",
    "getrawmetatable", "setreadonly", "hookfunction", "hookmetamethod",
    "getconnections", "getscriptclosure", "decompile", "setclipboard", "toclipboard",
    "isfile", "isfolder", "readfile", "writefile", "delfile", "makefolder",
}


def strip_lua(source: str) -> str:
    """Remove Lua comments and string literals, keeping code shape."""
    out = []
    i, n = 0, len(source)
    while i < n:
        c = source[i]
        if source.startswith("--", i):
            long_comment = re.match(r"--\[(=*)\[", source[i:])
            if long_comment:
                closing = "]" + long_comment.group(1) + "]"
                end = source.find(closing, i + long_comment.end())
                i = n if end == -1 else end + len(closing)
            else:
                end = source.find("\n", i)
                i = n if end == -1 else end
            out.append(" ")
        elif c in "\"'":
            quote = c
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                if source[i] == "\n":
                    break
                i += 1
            out.append(" ")
        elif c == "[":
            long_string = re.match(r"\[(=*)\[", source[i:])
            if long_string:
                closing = "]" + long_string.group(1) + "]"
                end = source.find(closing, i + long_string.end())
                i = n if end == -1 else end + len(closing)
                out.append(" ")
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def analyze(source: str) -> dict:
    code = strip_lua(source)
    local_functions = re.findall(r"\blocal\s+function\s+([A-Za-z_]\w*)\s*\(", code)
    local_function_values = re.findall(r"\blocal\s+([A-Za-z_]\w*)\s*=\s*function\b", code)
    table_functions = re.findall(r"\bfunction\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)\s*\(", code)
    defined = local_functions + local_function_values
    duplicates = sorted({name for name in defined if defined.count(name) > 1})
    duplicate_table_functions = sorted({name for name in table_functions if table_functions.count(name) > 1})

    locals_ = set(local_functions)
    for match in re.finditer(r"\blocal\s+(?!function\b)([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)", code):
        for name in match.group(1).split(","):
            locals_.add(name.strip())
    for match in re.finditer(r"\bfunction\b[^(\n]*\(([^)]*)\)", code):
        for param in match.group(1).split(","):
            param = param.strip()
            if re.fullmatch(r"[A-Za-z_]\w*", param):
                locals_.add(param)
    for match in re.finditer(r"\bfor\s+([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*(?:=|\bin\b)", code):
        for name in match.group(1).split(","):
            locals_.add(name.strip())

    # Blank out definition headers so `function name(` is not read as a call.
    without_defs = re.sub(r"\bfunction\s+[A-Za-z_][\w.:]*\s*\(", "function (", code)
    calls = set()
    for match in re.finditer(r"(?<![.:\w])([A-Za-z_]\w*)\s*\(", without_defs):
        name = match.group(1)
        if name not in KEYWORDS:
            calls.add(name)

    missing = sorted(name for name in calls if name not in locals_ and name not in GLOBALS)
    unused = sorted(
        name for name in defined
        if len(re.findall(r"\b" + re.escape(name) + r"\b", code)) <= defined.count(name)
    )
    return {
        "defined": defined,
        "duplicates": duplicates,
        "duplicate_table_functions": duplicate_table_functions,
        "calls": calls,
        "missing": missing,
        "unused": unused,
    }


class SourceHelperTests(unittest.TestCase):
    def test_every_local_helper_is_defined_once(self) -> None:
        result = analyze(SOURCE)
        self.assertEqual(result["duplicates"], [])
        self.assertEqual(result["duplicate_table_functions"], [])

    def test_every_local_helper_is_used(self) -> None:
        result = analyze(SOURCE)
        self.assertEqual(result["unused"], [])

    def test_every_bare_call_is_a_defined_local_or_known_global(self) -> None:
        result = analyze(SOURCE)
        self.assertEqual(result["missing"], [])

    def test_probe_helpers_are_defined_and_referenced(self) -> None:
        code = strip_lua(SOURCE)
        defined = set(re.findall(r"\blocal\s+function\s+(probe_\w+)\s*\(", code))
        referenced = set(re.findall(r"\b(probe_\w+)\b", code))
        self.assertEqual(len(defined), 8)
        self.assertEqual(sorted(referenced - defined), [])
        self.assertIn("probe_behavioral", referenced)

    def test_checker_catches_planted_errors(self) -> None:
        sample = "\n".join([
            "local function twice() end",
            "local function twice() end",
            "local function caller()",
            "    twice()",
            "    notDefinedAnywhere()",
            "end",
            "local function neverUsed() end",
            "-- local function commentedOut() end",
            'local text = "notARealCall()"',
        ])
        result = analyze(sample)
        self.assertEqual(result["duplicates"], ["twice"])
        self.assertIn("notDefinedAnywhere", result["missing"])
        self.assertIn("neverUsed", result["unused"])
        self.assertNotIn("notARealCall", result["missing"])
        self.assertNotIn("commentedOut", result["defined"])

    def test_checker_accepts_params_loop_vars_and_table_fields(self) -> None:
        sample = "\n".join([
            "local function run(fn, ...)",
            "    fn(1)",
            "    for _, item in ipairs({}) do item() end",
            "    game:GetService('Players')",
            "    table.insert({}, 1)",
            "end",
            "run(function() end)",
        ])
        result = analyze(sample)
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["unused"], [])


if __name__ == "__main__":
    unittest.main()
