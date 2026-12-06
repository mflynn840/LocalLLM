"""Live Canvas agent checks against the configured Qwen4 Heretic model.

Run inside the OpenHands container with OPENHANDS_LIVE_AGENT_TESTS=1. These
tests use the Canvas API so they exercise its real profile, tool routing, MCP
configuration, and model-selection path rather than a synthetic SDK agent.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from tests.support import REPO_ROOT as TEST_REPO_ROOT


API_ROOT = "http://127.0.0.1:18000/api"
MODEL_ALIAS = "qwen4-35b-a3b-heretic"
MODEL_QUANT = "Q4_K_M"
FINAL_STATES = {"finished", "error", "stuck", "paused", "waiting_for_confirmation"}


class CanvasAPI:
    def __init__(self) -> None:
        key = os.environ.get("SESSION_API_KEY", "").strip()
        if not key:
            key_path = Path("/home/openhands/.openhands/agent-canvas/api-key.txt")
            if key_path.is_file():
                key = key_path.read_text(encoding="utf-8").strip()
        if not key:
            raise RuntimeError("Canvas session key is unavailable in the OpenHands container")
        self.key = key

    def request(self, path: str, method: str = "GET", data=None, headers=None):
        body = json.dumps(data).encode("utf-8") if data is not None else None
        request = Request(
            API_ROOT + path,
            data=body,
            method=method,
            headers={
                "X-Session-API-Key": self.key,
                "Content-Type": "application/json",
                **(headers or {}),
            },
        )
        attempts = 4 if method == "GET" else 1
        for attempt in range(attempts):
            try:
                with urlopen(request, timeout=12) as response:
                    return json.load(response)
            except HTTPError as exc:
                raise RuntimeError(f"Canvas API returned HTTP {exc.code} for {method} {path}") from exc
            except URLError as exc:
                if attempt + 1 == attempts:
                    raise RuntimeError(
                        f"Canvas API is unavailable for {method} {path}: {exc.reason}"
                    ) from exc
                time.sleep(0.4 * (attempt + 1))

    def settings(self) -> dict:
        return self.request("/settings", headers={"X-Expose-Secrets": "encrypted"})

    def run(
        self,
        settings: dict | None,
        workspace: Path,
        prompt: str,
        *,
        timeout: int = 300,
        agent_profile_id: str | None = None,
    ) -> dict:
        payload = {
            "workspace": {"working_dir": str(workspace)},
            "max_iterations": 18,
            "autotitle": False,
            "tags": {
                "purpose": "qwen-live-agent-integration-test",
                "localmodel": MODEL_ALIAS,
                "localquant": MODEL_QUANT,
                "localcontext": "32768",
                "localeffort": "high",
            },
            "initial_message": {
                "role": "user",
                "content": [{"type": "text", "text": prompt}],
            },
        }
        if agent_profile_id:
            payload["agent_profile_id"] = agent_profile_id
        else:
            if settings is None:
                raise ValueError("settings are required unless an agent profile ID is supplied")
            payload["agent_settings"] = settings["agent_settings"]
            payload["secrets_encrypted"] = True
        conversation = self.request("/conversations", "POST", payload)
        conversation_id = conversation["id"]
        path = "/conversations/" + conversation_id
        if Path(conversation["workspace"]["working_dir"]).resolve() != workspace.resolve():
            self.request(path, "DELETE")
            raise AssertionError("Canvas changed the requested integration workspace")

        started = time.monotonic()
        status = "unknown"
        try:
            while time.monotonic() - started < timeout:
                status = self.request(path)["execution_status"]
                if status in FINAL_STATES:
                    break
                time.sleep(0.4)
            else:
                self.request(path + "/interrupt", "POST")
                interrupt_deadline = time.monotonic() + 20
                while time.monotonic() < interrupt_deadline:
                    status = self.request(path)["execution_status"]
                    if status in FINAL_STATES:
                        break
                    time.sleep(0.4)

            final = self.request(path + "/agent_final_response").get("response") or ""
            raw_events = self.request(path + "/events/search?limit=100")
            events = raw_events.get("items", raw_events.get("events", []))
            if not final:
                messages = [event for event in events if event.get("source") == "agent"
                            and event.get("kind") == "MessageEvent"]
                if messages:
                    final = " ".join(
                        part.get("text", "")
                        for part in messages[-1].get("llm_message", {}).get("content", [])
                        if isinstance(part, dict)
                    )
            return {
                "status": status,
                "answer": final,
                "actions": [event for event in events if event.get("kind") == "ActionEvent"],
                "observations": [event for event in events if event.get("kind") == "ObservationEvent"],
                "seconds": round(time.monotonic() - started, 2),
            }
        except Exception:
            try:
                self.request(path + "/interrupt", "POST")
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if self.request(path).get("execution_status") in FINAL_STATES:
                        break
                    time.sleep(0.5)
            except Exception:
                pass
            raise
        finally:
            try:
                self.request(path, "DELETE")
            except Exception:
                pass


def action_names(result: dict) -> list[str]:
    return [str(event.get("tool_name", "")) for event in result["actions"]]


def failed_observations(result: dict) -> list[dict]:
    failed = []
    for event in result["observations"]:
        observation = event.get("observation") or {}
        if isinstance(observation, dict) and observation.get("is_error"):
            failed.append(event)
    return failed


def has_tool(names: list[str], suffix: str) -> bool:
    return any(name == suffix or name.endswith("_" + suffix) for name in names)


def action_payload(action):
    if isinstance(action, dict):
        return action
    if isinstance(action, str):
        try:
            decoded = json.loads(action)
        except json.JSONDecodeError:
            return {}
        return decoded if isinstance(decoded, dict) else {}
    return {}


def find_key(payload, key):
    if isinstance(payload, dict):
        if key in payload:
            yield payload[key]
        for value in payload.values():
            yield from find_key(value, key)
    elif isinstance(payload, list):
        for value in payload:
            yield from find_key(value, key)
    elif isinstance(payload, str):
        try:
            decoded = json.loads(payload)
        except json.JSONDecodeError:
            return
        if isinstance(decoded, (dict, list)):
            yield from find_key(decoded, key)


class OpenHandsLiveQwenAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("OPENHANDS_LIVE_AGENT_TESTS") != "1":
            raise unittest.SkipTest(
                "Set OPENHANDS_LIVE_AGENT_TESTS=1 inside the OpenHands container to run live Qwen tests"
            )
        cls.root = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", str(TEST_REPO_ROOT))).resolve()
        if not cls.root.is_dir():
            raise RuntimeError(f"OpenHands workspace does not exist: {cls.root}")
        if os.environ.get("OPENHANDS_DEFAULT_MODEL_ALIAS") != MODEL_ALIAS:
            raise RuntimeError("The OpenHands container is not configured for Qwen4 Heretic")
        if os.environ.get("OPENHANDS_MODEL_SERVER_URL", "").rstrip("/") != "http://strata-server:8080":
            raise RuntimeError("The OpenHands model server is not the configured Strata Qwen endpoint")
        cls.api = CanvasAPI()
        cls.settings = cls.api.settings()
        cls.design_profile = cls.api.request("/agent-profiles/3D-Design-Studio")["profile"]
        agent_settings = cls.settings.get("agent_settings", {})
        configured_model = str((agent_settings.get("llm") or {}).get("model", ""))
        if not configured_model.endswith("/local-model"):
            raise RuntimeError(f"Unexpected Canvas model route: {configured_model}")
        catalog = Path(os.environ.get("OPENHANDS_MODEL_CATALOG_PATH", "/opt/local-models/models.tsv"))
        entries = [line.split("|") for line in catalog.read_text(encoding="utf-8").splitlines()
                   if line and not line.startswith("#")]
        qwen = next((entry for entry in entries if entry[0] == MODEL_ALIAS), None)
        if not qwen or MODEL_QUANT not in (qwen[5].split(",") if len(qwen) > 5 else []):
            raise RuntimeError("The Qwen4 Heretic Q4_K_M model is not present in the OpenHands model catalog")

    def run_agent(self, prompt: str, *, timeout: int = 300) -> dict:
        return self.api.run(self.settings, self.root, prompt, timeout=timeout)

    def run_design_agent(self, prompt: str, workspace: Path, *, timeout: int = 360) -> dict:
        return self.api.run(
            None, workspace, prompt, timeout=timeout,
            agent_profile_id=self.design_profile["id"],
        )

    def test_3d_profile_uses_blender_mcp_and_returns_a_png_preview(self):
        with TemporaryDirectory(prefix="openhands-qwen-blender-", dir=self.root) as directory:
            workspace = Path(directory)
            blend = workspace / "blender_profile_smoke.blend"
            prompt = (
                f"Create a small, clean red toy-car scene in Blender and save the editable scene as `{blend}`. "
                "Render and inspect a front view PNG in the same workspace. Keep the scene simple, with smooth body "
                "shading, visible wheels, a camera, and one area light. Refine it if the preview shows a visible "
                "problem, then report the saved paths."
            )
            result = self.run_design_agent(prompt, workspace)

            names = action_names(result)
            self.assertEqual(result["status"], "finished", result)
            self.assertTrue(has_tool(names, "run_blender_script"), names)
            self.assertTrue(has_tool(names, "look"), names)
            self.assertFalse(has_tool(names, "terminal"), names)
            script_actions = [
                action_payload(event.get("action")) for event in result["actions"]
                if str(event.get("tool_name", "")).endswith("run_blender_script")
            ]
            self.assertTrue(any(list(find_key(action, "script")) for action in script_actions), script_actions)
            self.assertFalse(any(list(find_key(action, "script_path")) for action in script_actions), script_actions)
            self.assertFalse(failed_observations(result), result["observations"])
            self.assertTrue(blend.is_file(), f"Agent did not save {blend}")
            previews = list(workspace.glob("*.png"))
            self.assertTrue(previews, f"Agent did not save a rendered PNG under {workspace}")
            self.assertTrue(any(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n") for path in previews))

    def test_file_tools_create_read_and_guarded_edit_work_together(self):
        token = f"QWEN_FILE_{os.urandom(6).hex()}"
        with TemporaryDirectory(prefix="openhands-qwen-files-", dir=self.root) as directory:
            scratch = Path(directory)
            nested = scratch / "new" / "deep"
            created = nested / "created.txt"
            protected = scratch / "protected.txt"
            original = f"TOKEN={token}\r\nRESULT=pending\r\nKEEP=unchanged\r\n".encode("utf-8")
            protected.write_bytes(original)

            prompt = f"""Use the real file and shell tools on these disposable files inside the current workspace.
1. With the local-file-edit MCP, call create_directory for `{nested}` and create `created.txt` there. Its exact UTF-8 contents must be `GENERATED={token}`, then one LF, then `LABEL=café`, with no final newline.
2. With the local-filesystem MCP, call read_text_file on the new file and verify the token and café text.
3. Attempt local-file-edit create_file on the already-existing `{protected}` with content `OVERWRITE_MUST_NOT_HAPPEN`. It should refuse to overwrite. Do not retry that creation.
4. Read `{protected}` with read_file_lines. Use its 12-character revision with replace_text to change only `RESULT=pending` to `RESULT=done`. Preserve the CRLF endings and all other bytes.
5. Read the edited file with local-filesystem read_text_file. In the terminal, run this exact read-only check (do not use xxd or edit either file):
`cd '{scratch}' && python3 -c 'from pathlib import Path; c=Path("new/deep/created.txt").read_bytes(); p=Path("protected.txt").read_bytes(); assert c == "GENERATED={token}\\nLABEL=café".encode("utf-8"); assert p == "TOKEN={token}\\r\\nRESULT=done\\r\\nKEEP=unchanged\\r\\n".encode("utf-8"); print("{token}"); print("VERIFIED")'`
Report the verification result and workspace path."""

            result = self.run_agent(prompt)
            names = action_names(result)
            self.assertEqual(result["status"], "finished", result)
            self.assertTrue(has_tool(names, "create_directory"), names)
            self.assertGreaterEqual(sum(name.endswith("create_file") for name in names), 2, names)
            self.assertTrue(has_tool(names, "read_file_lines"), names)
            self.assertTrue(has_tool(names, "replace_text"), names)
            self.assertTrue(has_tool(names, "read_text_file"), names)
            self.assertTrue(has_tool(names, "terminal"), names)

            failed = failed_observations(result)
            self.assertEqual(len(failed), 1, failed)
            self.assertTrue(str(failed[0].get("tool_name", "")).endswith("create_file"), failed)
            revisions = [
                value
                for event in result["actions"]
                if str(event.get("tool_name", "")).endswith("replace_text")
                for value in find_key(action_payload(event.get("action")), "revision")
            ]
            self.assertTrue(any(re.fullmatch(r"[0-9a-f]{12}", str(value)) for value in revisions),
                            result["actions"])
            self.assertTrue(created.is_file(), "Agent did not create the nested UTF-8 fixture")
            self.assertEqual(created.read_bytes(), f"GENERATED={token}\nLABEL=café".encode("utf-8"))
            self.assertEqual(
                protected.read_bytes(),
                f"TOKEN={token}\r\nRESULT=done\r\nKEEP=unchanged\r\n".encode("utf-8"),
            )
            terminal_results = [
                event.get("observation", {}) for event in result["observations"]
                if event.get("tool_name") == "terminal"
            ]
            self.assertTrue(
                any(item.get("exit_code") == 0 and "VERIFIED" in str(item)
                    for item in terminal_results),
                terminal_results,
            )
            self.assertIn(token, result["answer"])
            self.assertIn("VERIFIED", result["answer"].upper())

    def test_agent_uses_repository_context_for_source_evidence(self):
        result = self.run_agent(
            "Use the local-repo-context MCP symbol_lookup tool to locate the Python definition of "
            "`select_mcp_servers`. Then use that MCP's repo_search tool to find `CORE_MCP_SERVERS`. "
            "Do not use terminal or guess from memory. Report the exact repository-relative file path "
            "and the two core server IDs."
        )
        names = action_names(result)
        self.assertEqual(result["status"], "finished", result)
        self.assertTrue(has_tool(names, "symbol_lookup"), names)
        self.assertTrue(has_tool(names, "repo_search"), names)
        self.assertFalse(failed_observations(result), result["observations"])
        self.assertIn("services/openhands/skill_selection.py", result["answer"])
        self.assertIn("local-file-edit", result["answer"])
        self.assertIn("local-repo-context", result["answer"])

    def test_agent_controls_a_local_page_with_playwright_mcp(self):
        with TemporaryDirectory(prefix="openhands-qwen-browser-", dir=self.root) as directory:
            page_root = Path(directory)
            page = page_root / "index.html"
            page.write_text(
                "<!doctype html><html><head><title>Qwen Browser Fixture</title></head><body>"
                "<h1>Browser fixture</h1><button onclick=\"document.querySelector('#result').textContent='42';"
                "document.querySelector('#state').textContent='ready'\">Compute</button>"
                "<output id='result'>pending</output><span id='state'>waiting</span>"
                "</body></html>",
                encoding="utf-8",
            )
            handler = partial(SimpleHTTPRequestHandler, directory=str(page_root))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            server.daemon_threads = True
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/index.html"
                result = self.run_agent(
                    f"Use the Playwright MCP browser tools to open {url}. Read the page, click the button "
                    "named Compute, then read the page again and confirm that the output is 42 and the "
                    "state is ready. Do not use terminal, curl, or another browser. Report the page title "
                    "and the observed output."
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

            names = [name.lower() for name in action_names(result)]
            self.assertEqual(result["status"], "finished", result)
            self.assertTrue(any("browser_navigate" in name for name in names), names)
            self.assertTrue(any("browser_click" in name for name in names), names)
            self.assertFalse(failed_observations(result), result["observations"])
            self.assertIn("Qwen Browser Fixture", result["answer"])
            self.assertIn("42", result["answer"])
            self.assertIn("ready", result["answer"].lower())


if __name__ == "__main__":
    unittest.main()
