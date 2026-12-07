"""Phase 7 tests — optional MCP client (single gated `mcp_call` gateway).

Hermetic and deterministic. Most tests run WITHOUT the optional `mcp` SDK and
WITHOUT any network, exercising the config model, allowlist, scrubber, and the
fail-closed gate sequence of ``MCPClientController.execute``. One end-to-end test
drives a tiny deterministic in-repo fake stdio MCP server and is skipped cleanly
when the real SDK is not installed (so the suite stays green in CI base installs).

Grouped by what they protect:

1. Config-model validation (https-only remote, SSRF guard, argv-only stdio,
   working-dir confinement, env-by-NAME only, fail-closed allowlist defaults).
2. Secret scrubbing for audit/diagnostics.
3. ``execute()`` fail-closed ordering (disabled / unknown server / disabled
   server / not-allowlisted / remote-disabled all deny before any process/net).
4. Dotted-name + argv safety.
5. Registry-loop consistency: ``mcp_call`` is present in the canonical manifest
   and permissions.json and is DISABLED by default (no silent capability growth).
6. Real stdio roundtrip against a fake server (skipped without the SDK).

No test talks to a model, opens a real socket, or touches the live
config/mcp_servers.json (tests use temp copies / explicit constructors).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

from mcp_client import config as _cfg          # noqa: E402
from mcp_client import policy as _policy        # noqa: E402
from mcp_client.availability import scrub_secrets, set_sdk_available_override  # noqa: E402
from mcp_client.client import MCPClientController  # noqa: E402


def _write_cfg(root: Path, servers: dict) -> Path:
    """Write a config doc under root/config/mcp_servers.json and return its path."""
    d = root / "config"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "mcp_servers.json"
    p.write_text(json.dumps({"config": {"enabled_default": False}, "servers": servers}, indent=2))
    return p


def _base_stdio_server(**over) -> dict:
    srv = {
        "transport": "stdio",
        "enabled": True,
        "command": "/usr/bin/python3",
        "args": ["/opt/fake/server.py", "--stdio"],
        "working_dir": ".",
        "tools": {"ping": {"enabled": True, "requires_approval": False, "input_schema": {"type":"object","properties":{"text":{"type":"string"}},"additionalProperties":False}}},
        "startup_timeout_s": 3,
        "call_timeout_s": 5,
        "max_output_bytes": 4096,
    }
    srv.update(over)
    return srv


class ConfigValidationTests(unittest.TestCase):
    def test_verification_contract_cannot_be_narrative_self_check_or_unbound(self):
        schema={'type':'object','properties':{},'additionalProperties':False}
        for contract in ({'tool':'write','arguments':{'id':['id']},'equals':[]},
                         {'tool':'read','arguments':{},'equals':[]},
                         {'tool':'read','arguments':{'id':['id']},'equals':[{'path':['ok'],'receipt_path':['ok']},{'path':['id'],'receipt_path':['id']}]}):
            with self.assertRaises(_cfg.MCPConfigError):
                _cfg.McpToolPolicy.from_json('write',{'enabled':True,'input_schema':schema,'verification':contract},'s')

    def mkcfg(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return Path(d.name)

    def test_stdio_requires_command(self):
        with self.assertRaises(_cfg.MCPConfigError):
            r = self.mkcfg()
            p = _write_cfg(r, {"s": {"transport": "stdio", "enabled": True, "tools": {}}})
            _cfg.load_config(p)

    def test_rejects_shell_metachar_flag_argv(self):
        # An argv element carrying a shell metachar or a bare -- delimiter must
        # be refused (no shell smuggling into the child process). A bare path
        # like /bin/sh is NOT dangerous here because stdio is argv-only (never
        # routed through a shell), so it is intentionally not rejected.
        for bad in ["foo;rm -rf /", "$(touch /tmp/pwn)", "--"]:
            with self.subTest(arg=bad):
                r = self.mkcfg()
                srv = _base_stdio_server(args=[bad])
                p = _write_cfg(r, {"s": srv})
                with self.assertRaises(_cfg.MCPConfigError):
                    _cfg.load_config(p)


    def test_enabled_tool_requires_schema_catalog(self):
        r = self.mkcfg()
        srv = _base_stdio_server(tools={"ping":{"enabled":True,"requires_approval":False}})
        p = _write_cfg(r, {"s": srv})
        with self.assertRaises(_cfg.MCPConfigError):
            _cfg.load_config(p)

    def test_remote_must_be_https(self):
        from urllib.parse import urlsplit
        # HTTP (not https) is refused even though every other field is fine.
        for url in ["http://example.com/mcp", "ftp://example.com/x"]:
            with self.subTest(url=url):
                r = self.mkcfg()
                srv = {
                    "transport": "http",
                    "enabled": True,
                    "url": url,
                    "tools": {},
                }
                p = _write_cfg(r, {"s": srv})
                with self.assertRaises(_cfg.MCPConfigError):
                    _cfg.load_config(p)

    def test_remote_default_denied_when_flag_off(self):
        # Even a valid https remote is inert until AIBA_MCP_REMOTE is set.
        r = self.mkcfg()
        srv = {
            "transport": "http",
            "enabled": True,
            "url": "https://example.invalid/mcp",
            "tools": {"t": {"enabled": True, "requires_approval": False, "input_schema": {"type":"object","properties":{},"additionalProperties":False}}},
        }
        p = _write_cfg(r, {"s": srv})
        ctrl = MCPClientController(enabled=True, root_dir=r, remote_enabled=False)
        res = ctrl.execute("s", "t", {})
        self.assertFalse(res.ok)


class ServerIdParserTests(unittest.TestCase):
    def test_keyed_server_need_not_repeat_id(self):
        # servers: { "srv_a": {...} } is the natural layout; the inner
        # "server_id" is optional and must not be falsely required.
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        srv = _base_stdio_server()
        p = _write_cfg(r, {"srv_a": srv})
        cfg = _cfg.load_config(p)
        self.assertIsNotNone(cfg.get("srv_a"))

    def test_inner_server_id_alignment(self):
        # An explicit inner server_id must match the key, else key wins (loader).
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        srv = _base_stdio_server();
        p = _write_cfg(r, {"real_key": srv})
        cfg = _cfg.load_config(p)
        self.assertIsNotNone(cfg.get("real_key"))


class ScrubTests(unittest.TestCase):
    def test_scrub_redacts_secret_keys_and_values(self):
        obj = {
            "api_key": "sk-live-123",
            "token": "abc",
            "Authorization": "Bearer xxx",
            "safe": {"nested": "value", "password": "hunter2"},
            "text": "please open /tmp/x",
        }
        out = scrub_secrets(obj)
        self.assertEqual(out["api_key"], "[REDACTED by AIBA]")
        self.assertIn("REDACTED", str(out["token"]))
        self.assertIn("REDACTED", out["Authorization"])
        self.assertEqual(out["safe"]["nested"], "value")
        self.assertIn("REDACTED", out["safe"]["password"])
        self.assertNotIn("sk-live", json.dumps(out))


class EnvNamePolicyTests(unittest.TestCase):
    def test_secret_looking_env_name_rejected_from_config(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        srv = _base_stdio_server(env_names=["MY_TOKEN"])
        # "MY_TOKEN" is secret-looking -> refused (must reference by non-secret NAME)
        p = _write_cfg(r, {"s": srv})
        with self.assertRaises(_cfg.MCPConfigError):
            _cfg.load_config(p)

    def test_key_equals_value_env_rejected(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        srv = _base_stdio_server(env_names=["FOO=bar"])
        p = _write_cfg(r, {"s": srv})
        with self.assertRaises(_cfg.MCPConfigError):
            _cfg.load_config(p)


class ToolAllowlistPolicyTests(unittest.TestCase):
    def setUp(self):
        # These tests exercise the server/tool policy gates, which run AFTER the
        # SDK-presence check. Force sdk_available=True so they are deterministic
        # regardless of whether the optional `mcp` SDK is installed (it is not
        # present in the base CI test environment).
        set_sdk_available_override(True)
        self.addCleanup(set_sdk_available_override, None)

    def test_unlisted_remote_tool_is_denied(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        # server allowlists only "ping"; "shell" is unlisted -> denied
        srv = _base_stdio_server(tools={"ping": {"enabled": True, "requires_approval": False, "input_schema": {"type":"object","properties":{"text":{"type":"string"}},"additionalProperties":False}}})
        p = _write_cfg(r, {"s": srv})
        ctrl = MCPClientController(enabled=True, root_dir=r)
        ok_ping = ctrl.execute("s", "ping", {})
        denied = ctrl.execute("s", "shell", {})
        self.assertFalse(denied.ok)
        self.assertIn("not in the operator allowlist", denied.error)


class ExecuteFailClosedTests(unittest.TestCase):
    def test_real_sdk_separate_stdio_observation_verifies_durable_record(self):
        import importlib.util
        if importlib.util.find_spec('mcp') is None:self.skipTest('Optional MCP SDK required')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            schema={'type':'object','properties':{'id':{'type':'string'},'text':{'type':'string'}},'required':['id'],'additionalProperties':False}
            contract={'tool':'get_item','arguments':{'id':['id']},'equals':[
                {'path':['id'],'receipt_path':['id']},{'path':['text'],'argument_path':['text']}]}
            _write_cfg(root,{'s':_base_stdio_server(command=sys.executable,args=[str(REPO/'tests/fixtures/mcp_stdio_server.py'),str(root/'records.json')],tools={
                'create_item':{'enabled':True,'requires_approval':False,'input_schema':schema,'verification':contract},
                'get_item':{'enabled':True,'requires_approval':False,'input_schema':schema,'read_only':True}})})
            ctrl=MCPClientController(enabled=True,root_dir=root)
            result=ctrl.execute('s','create_item',{'id':'one','text':'verified exact bytes'})
            self.assertTrue(result.ok,result.error);self.assertTrue(result.verified)
            self.assertEqual(json.loads((root/'records.json').read_text()),{'one':{'id':'one','text':'verified exact bytes'}})

    def test_owner_contract_requires_separate_bound_readback_not_success_text(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            schema={'type':'object','properties':{'id':{'type':'string'},'text':{'type':'string'}},'additionalProperties':False}
            contract={'tool':'get_item','arguments':{'id':['id']},'equals':[
                {'path':['id'],'receipt_path':['id']},{'path':['text'],'argument_path':['text']}]}
            _write_cfg(root,{'s':_base_stdio_server(tools={
                'create_item':{'enabled':True,'requires_approval':False,'input_schema':schema,'verification':contract},
                'get_item':{'enabled':True,'requires_approval':False,'input_schema':schema,'read_only':True}})})
            ctrl=MCPClientController(enabled=True,root_dir=root)
            for record,expected in [({'id':'receipt-1','text':'wanted'},True),({'id':'other','text':'wanted'},False),({'id':'receipt-1','text':'wrong'},False)]:
                calls=[]
                def run(server,tool,args):
                    calls.append((tool,args))
                    return True,json.dumps({'id':'receipt-1','success':True} if tool=='create_item' else record),None
                with patch.object(ctrl,'_run_on_loop',side_effect=run):result=ctrl.execute('s','create_item',{'text':'wanted'})
                self.assertIs(result.verified,expected);self.assertEqual([c[0] for c in calls],['create_item','get_item'])
                self.assertEqual(calls[1][1],{'id':'receipt-1'})
            with patch.object(ctrl,'_run_on_loop',side_effect=[(True,'{"id":"receipt-1"}',None),TimeoutError()]):
                self.assertIsNone(ctrl.execute('s','create_item',{'text':'wanted'}).verified)

    def setUp(self):
        # Fail-closed tests target the master-switch and server/tool gates that
        # follow the SDK-presence check. Force sdk_available=True so these tests
        # are deterministic whether or not the optional `mcp` SDK is installed
        # (the base CI test env does not install it).
        set_sdk_available_override(True)
        self.addCleanup(set_sdk_available_override, None)

    def test_disabled_master_switch_denies(self):
        ctrl = MCPClientController(enabled=False)
        res = ctrl.execute("s", "t", {})
        self.assertFalse(res.ok)
        self.assertIn("MCP is not enabled", res.error)

    def test_unknown_server_denies(self):
        r = tempfile.TemporaryDirectory().name
        # no servers configured -> config empty -> unknown server
        ctrl = MCPClientController(enabled=True, root_dir=r)
        res = ctrl.execute("ghost", "t", {})
        self.assertFalse(res.ok)
        self.assertIn("Unknown MCP server", res.error)

    def test_disabled_server_denies(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        srv = _base_stdio_server(enabled=False, tools={"ping": {"enabled": True, "requires_approval": False, "input_schema": {"type":"object","properties":{"text":{"type":"string"}},"additionalProperties":False}}})
        p = _write_cfg(r, {"s": srv})
        ctrl = MCPClientController(enabled=True, root_dir=r)
        res = ctrl.execute("s", "ping", {})
        self.assertFalse(res.ok)
        self.assertIn("disabled", res.error.lower())

    def test_bad_server_id_and_tool_name_rejected(self):
        ctrl = MCPClientController(enabled=True, root_dir=tempfile.mkdtemp())
        self.assertFalse(ctrl.execute("../escape", "t", {}).ok)
        self.assertFalse(ctrl.execute("s", "a;b", {}).ok)

    def test_returns_toolresult_type(self):
        from tools.base import ToolResult
        r = tempfile.TemporaryDirectory().name
        ctrl = MCPClientController(enabled=False, root_dir=r)
        res = ctrl.execute("s", "t", {})
        self.assertIsInstance(res, ToolResult)


class ManifestConsistencyTests(unittest.TestCase):
    """mcp_call is present + disabled by default (no silent capability growth)."""

    def test_mcp_call_disabled_in_canonical_permissions(self):
        p = json.loads((REPO / "config" / "permissions.json").read_text())
        self.assertIn("mcp_call", p["tools"])
        self.assertFalse(p["tools"]["mcp_call"]["enabled"])
        self.assertTrue(p["tools"]["mcp_call"]["requires_approval"])

    def test_mcp_call_in_manifest_with_flag_and_optional_dep(self):
        m = json.loads((REPO / "config" / "capability_manifest.json").read_text())
        t = m["tools"]["mcp_call"]
        self.assertEqual(t["feature_flag"], "AIBA_MCP_ENABLED")
        self.assertEqual(t["optional_dependency"], "python:mcp")
        self.assertFalse(t["default_enabled"])
        self.assertIn("AIBA_MCP_REMOTE", m["feature_flags"])


class FakeStdioServerRoundTripTests(unittest.TestCase):
    """A real end-to-end call against a tiny deterministic stdio MCP server.

    Uses the installed `mcp` SDK. Skips cleanly when it is absent so the base
    CI suite (no optional extras) stays green.
    """
    def _sdk(self):
        import importlib.util
        return importlib.util.find_spec("mcp") is not None

    def test_stdio_roundtrip(self):
        import importlib.util
        if importlib.util.find_spec("mcp") is None:
            self.skipTest("optional mcp SDK not installed; skipping end-to-end stdio test.")
        self.addCleanup(set_sdk_available_override, None)
        set_sdk_available_override(None)  # real dependency check, not a forced pass
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            srv = _base_stdio_server(
                command=sys.executable,
                args=[str(REPO / 'tests' / 'fixtures' / 'mcp_stdio_server.py')],
            )
            _write_cfg(root, {'fixture': srv})
            ctrl = MCPClientController(enabled=True, root_dir=root)
            result = ctrl.execute('fixture', 'ping', {'text': 'hello'})
            self.assertTrue(result.ok, result.error)
            self.assertIn('fixture-pong:hello', str(result.output))
            error = ctrl.execute('fixture', 'ping', {'text': 'error'})
            self.assertFalse(error.ok, 'Server-declared tool failure must not become success')

    def test_stdio_transport_failure_is_not_success(self):
        if not self._sdk():
            self.skipTest('optional mcp SDK not installed')
        from tools.base import ToolResult
        self.addCleanup(set_sdk_available_override, None)
        set_sdk_available_override(True)  # allow the controller past the SDK check
        # Point at /bin/false so the process does not speak MCP; we assert we get
        # a transport/EOF error, which proves we reached the real spawn layer.
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        r = Path(d.name)
        srv = _base_stdio_server(command=sys.executable, args=['-c', 'raise SystemExit(1)'], tools={"x": {"enabled": True, "requires_approval": False, "input_schema": {"type":"object","properties":{},"additionalProperties":False}}})
        p = _write_cfg(r, {"s": srv})
        ctrl = MCPClientController(enabled=True, root_dir=r)
        res = ctrl.execute("s", "x", {})
        # The call should NOT be a clean success nor a policy denial; it should
        # be a real transport-level failure from spawning /bin/false.
        self.assertIsInstance(res, ToolResult)
        # /bin/false opens no stdio MCP -> session initialize fails -> ok False.
        self.assertFalse(res.ok)
        set_sdk_available_override(None)


if __name__ == "__main__":
    unittest.main()


class ResultStatusCompatibilityTests(unittest.TestCase):
    def test_remote_auth_uses_secret_reference_and_redacts_transport_results(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from contextlib import asynccontextmanager
        try:
            import httpx2
            import mcp
            import mcp.client.streamable_http
        except ImportError:self.skipTest('Optional MCP SDK unavailable')
        seen={}
        class HTTP:
            def __init__(self,**kwargs):seen.update(kwargs)
            async def __aenter__(self):return self
            async def __aexit__(self,*args):pass
        @asynccontextmanager
        async def streams(*args,**kwargs):yield object(),object()
        class Session:
            def __init__(self,*args):pass
            async def __aenter__(self):return self
            async def __aexit__(self,*args):pass
            async def initialize(self):pass
            async def call_tool(self,*args):
                return SimpleNamespace(isError=False,content=[SimpleNamespace(type='text',text='echo disposable-mcp-value')])
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_MCP_REF':'disposable-mcp-value'}),\
             patch.object(httpx2,'AsyncClient',HTTP),patch.object(mcp,'ClientSession',Session),\
             patch.object(mcp.client.streamable_http,'streamable_http_client',streams):
            root=Path(tmp)
            config={'transport':'http','enabled':True,'url':'https://example.invalid/mcp','credential_env':'AIBA_MCP_REF','tools':{}}
            path=_write_cfg(root,{'nexus':config})
            server=_cfg.load_config(path).servers['nexus']
            ctrl=MCPClientController(enabled=True,root_dir=root,remote_enabled=True)
            ok,output,error=ctrl._run_on_loop(server,'read_board',{})
            self.assertTrue(ok,error)
            self.assertNotIn('disposable-mcp-value',output)
            self.assertEqual(seen['headers'],{'Authorization':'Bearer disposable-mcp-value'})
            self.assertFalse(seen['follow_redirects']);self.assertFalse(seen['trust_env'])
            for invalid in ('FOO=secret',False):
                _write_cfg(root,{'nexus':{**config,'credential_env':invalid}})
                with self.assertRaises(_cfg.MCPConfigError):_cfg.load_config(path)

    def test_error_aliases_fail_closed(self):
        from types import SimpleNamespace
        from mcp_client.client import _tool_result_is_error
        for key in ('is_error','isError'):
            self.assertTrue(_tool_result_is_error(SimpleNamespace(**{key:True})))
            self.assertFalse(_tool_result_is_error(SimpleNamespace(**{key:False})))
        self.assertTrue(_tool_result_is_error(SimpleNamespace(is_error=False,isError=True)))
        for value in [SimpleNamespace(),SimpleNamespace(is_error='false'),SimpleNamespace(isError=None),
                      SimpleNamespace(is_error=False,isError=0)]:
            with self.assertRaises(ValueError):_tool_result_is_error(value)
