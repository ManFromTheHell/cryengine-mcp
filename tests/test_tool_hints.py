#!/usr/bin/env python3
"""Regression test for the MCP safety hints (tools/tool_hints.json -> server._install_tool_hints): every registered tool carries all four annotations, the table has no stale names,
and the table obeys the rules a client relies on (a read-only tool is never destructive; tools that change the editor, the project or run arbitrary code are not read-only).

Starts nothing and needs no editor: it asks the FastMCP object which tools it registered.

    test_tool_hints.py        # exit 1 on any failure
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import _paths  # noqa: F401,E402  (puts every tool folder on sys.path; _paths.ROOT is the repository root)
import asyncio
import json
import os
import sys

os.environ.setdefault("CLAUDE_AUTO_RECOVER", "0")
HERE = _paths.ROOT
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("  %s %-120s %s" % ("ok  " if ok else "FAIL", name, str(detail)[:90]))


def main():
    import server
    table = json.load(open(os.path.join(HERE, "tools", "tool_hints.json"), encoding="utf-8"))
    meta = json.load(open(os.path.join(HERE, "tools", "tool_meta.json"), encoding="utf-8"))
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}

    check("the server registers tools (%d)" % len(tools), len(tools) >= 150, len(tools))
    no_ann = [n for n, t in tools.items() if t.annotations is None]
    check("every registered tool has annotations", not no_ann, no_ann[:5])
    bad = [n for n, t in tools.items() if t.annotations is not None and not all(isinstance(getattr(t.annotations, k), bool) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"))]
    check("all four hints are explicit booleans on every tool", not bad, bad[:5])
    check("the hints table has an entry for every registered tool", not (set(tools) - set(table)), sorted(set(tools) - set(table))[:5])
    check("the hints table names no tool that does not exist", not (set(table) - set(tools)), sorted(set(table) - set(tools))[:5])
    check("the registered annotations are the table's values", all(
        n in table and all(getattr(t.annotations, k) == table[n][k] for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")) for n, t in tools.items() if t.annotations is not None))

    ro = [n for n, h in table.items() if h["readOnlyHint"]]
    check("a read-only tool is never destructive and is idempotent", all(not table[n]["destructiveHint"] and table[n]["idempotentHint"] for n in ro), [n for n in ro if table[n]["destructiveHint"]][:5])
    check("every entry says why (one sentence)", all(len(h.get("why", "")) > 20 for h in table.values()), [n for n, h in table.items() if len(h.get("why", "")) <= 20][:5])

    # tools that close the editor, launch the game or can run arbitrary code are never read-only
    risky = [n for n, m in meta.items() if n in table and (m.get("closes") not in ("no", None) or m.get("launches") not in ("no", None))]
    check("tools that close the editor or launch the game are not read-only", all(not table[n]["readOnlyHint"] for n in risky), [n for n in risky if table[n]["readOnlyHint"]][:5])
    arbitrary = ["execute_python", "execute_python_script", "run_console_command", "execute_editor_command"]
    check("the four arbitrary-execution tools are destructive and open-world", all(table[n]["destructiveHint"] and table[n]["openWorldHint"] and not table[n]["readOnlyHint"] for n in arbitrary))
    check("no other tool is open-world", sorted(n for n, h in table.items() if h["openWorldHint"]) == sorted(arbitrary), [n for n, h in table.items() if h["openWorldHint"]])
    must_change = ["use_project", "delete_objects", "restore_files", "save_level", "start_job", "stop_job", "place_object", "create_object", "set_cvar", "load_level", "export_level",
                   "generate_terrain_height", "terrain_hole", "snapshot_project", "click_dialog_button", "editor_undo", "new_level"]
    check("the tools that change state say so (not read-only)", all(not table[n]["readOnlyHint"] for n in must_change), [n for n in must_change if table[n]["readOnlyHint"]])
    must_destroy = ["delete_objects", "restore_files", "save_level", "use_project", "stop_job", "generate_terrain_height", "export_level", "load_level", "click_dialog_button"]
    check("the tools that delete, overwrite or discard say so (destructive)", all(table[n]["destructiveHint"] for n in must_destroy), [n for n in must_destroy if not table[n]["destructiveHint"]])
    must_read = ["ping", "get_cvar", "list_objects", "list_jobs", "job_status", "query_knowledge", "search_manual", "cvar_search", "tool_guide", "health_check", "server_info"]
    check("plain readers are read-only", all(table[n]["readOnlyHint"] for n in must_read), [n for n in must_read if not table[n]["readOnlyHint"]])

    d = tools["use_project"].description or ""
    check("use_project's description says it writes AND deletes (it is not a reader)", "active_project.txt" in d and "DELETES" in d and "not read-only" in d, d[:60])

    bad = results.count(False)
    print("tool hints test: %s (%d checks)" % ("PASS" if not bad else "%d FAILED" % bad, len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
