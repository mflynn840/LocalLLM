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
        max_iterations: int = 18,
        preserve_conversation: bool = False,
    ) -> dict:
        payload = {
            "workspace": {"working_dir": str(workspace)},
            "max_iterations": max_iterations,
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
        if payload["tags"].get("purpose") == "qwen-live-agent-integration-test":
            print(f"LIVE_CONVERSATION_ID={conversation_id}", flush=True)
        if Path(conversation["workspace"]["working_dir"]).resolve() != workspace.resolve():
            self.request(path, "DELETE")
            raise AssertionError("Canvas changed the requested integration workspace")

        started = time.monotonic()
        status = "unknown"
        next_progress = 20
        try:
            while time.monotonic() - started < timeout:
                status = self.request(path)["execution_status"]
                if status in FINAL_STATES:
                    break
                elapsed = time.monotonic() - started
                if elapsed >= next_progress:
                    print(
                        f"LIVE_AGENT_STATUS={status} ELAPSED_SECONDS={int(elapsed)}",
                        flush=True,
                    )
                    next_progress += 20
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
                "observations": [event for event in events if event.get("kind") in {
                    "ObservationEvent", "AgentErrorEvent",
                }],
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
            if not preserve_conversation:
                try:
                    self.request(path, "DELETE")
                except Exception:
                    pass


def action_names(result: dict) -> list[str]:
    return [str(event.get("tool_name", "")) for event in result["actions"]]


def failed_observations(result: dict) -> list[dict]:
    failed = []
    for event in result["observations"]:
        if event.get("kind") == "AgentErrorEvent":
            failed.append(event)
            continue
        observation = event.get("observation") or {}
        if isinstance(observation, dict) and observation.get("is_error"):
            failed.append(event)
    return failed


def has_tool(names: list[str], suffix: str) -> bool:
    return any(name == suffix or name.endswith("_" + suffix) for name in names)


def compact_result(result: dict) -> str:
    errors = []
    for event in result.get("observations", []):
        observation = event.get("observation") or {}
        if event.get("kind") == "AgentErrorEvent" or (
            isinstance(observation, dict) and observation.get("is_error")
        ):
            errors.append(observation_text(event)[:300] or str(event.get("error", ""))[:300])
    return (
        f"status={result.get('status')}, seconds={result.get('seconds')}, "
        f"tools={action_names(result)}, errors={errors}"
    )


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


def observation_text(event: dict) -> str:
    observation = event.get("observation") or {}
    content = observation.get("content", []) if isinstance(observation, dict) else []
    return "\n".join(
        part.get("text", "") for part in content
        if isinstance(part, dict) and part.get("type") == "text"
    )


def observation_json(event: dict) -> dict:
    observation = event.get("observation") or {}
    content = observation.get("content", []) if isinstance(observation, dict) else []
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "text":
            continue
        text = part.get("text", "").strip()
        candidates = [text]
        brace = text.find("{")
        if brace > 0:
            candidates.append(text[brace:])
        for candidate in candidates:
            try:
                value = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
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

    def run_design_agent(
        self, prompt: str, workspace: Path, *, timeout: int = 360,
        preserve_conversation: bool = False,
    ) -> dict:
        return self.api.run(
            None, workspace, prompt, timeout=timeout,
            agent_profile_id=self.design_profile["id"],
            max_iterations=180,
            preserve_conversation=preserve_conversation,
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
            self.assertEqual(result["status"], "finished", compact_result(result))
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

    def test_3d_profile_builds_stylized_game_car_and_sprite(self):
        project = self.root / "game_assets" / "stylized_car_retry"
        project.mkdir(parents=True, exist_ok=True)
        blend = project / "stylized_game_car_retry.blend"
        sprite = project / "stylized_game_car_retry_sprite.png"
        tool_project = project.relative_to(self.root).as_posix()
        tool_blend = f"{tool_project}/{blend.name}"
        tool_sprite = f"{tool_project}/{sprite.name}"
        self.assertFalse(blend.exists(), "The game asset test must create a fresh scene")
        self.assertFalse(sprite.exists(), "The sprite test must create a fresh PNG")

        prompt = f"""Create a polished, stylized low-to-mid-poly compact rally car as a reusable game asset. Start from an empty Blender scene; do not open or restore any prior .blend. Save the editable scene at the workspace-relative path `{tool_blend}` and its hero sprite at `{tool_sprite}`.

Art direction: friendly, chunky proportions with a strong thumbnail silhouette, a short rounded body, exaggerated fenders, four oversized fitted tires, simple readable windows and lamps, and a playful two-color body palette with tasteful dark trim. Make it feel intentionally designed and polished, not like stacked primitives or a photoreal car. Separate and name the body, glass, wheels, lights and trim. Put the origin at the ground center, make Z up, set the vehicle front toward -Y, and use a sensible roughly 3-meter scale.

Use only the single `local-blender` MCP. First call `blender_info` and use the reported Blender version; do not assume an API that version lacks. Pass Blender Python inline in the required `script` argument to `run_blender_script`; never write a .py file through terminal, shell heredoc or Blender CLI. Keep each Blender script at or below 1,800 characters and each call focused on one feature. Blender MCP paths use the mounted `/projects` workspace, so use the relative paths above and never `/home/michael/...`. Omit `blend_file` only for the first fresh scene; after its first save, pass `{tool_blend}` as `blend_file` on every edit. For Blender 4.2.5, do not use `Mesh.use_auto_smooth`; set `polygon.use_smooth` on supported meshes. Never call `bpy.ops.wm.open_mainfile` from the script. Use smooth shading on curved body surfaces, clean bevels and deliberate material regions. Create a simple studio setup with an orthographic three-quarter camera, readable key/fill/rim lighting, a 512x512 transparent RGBA render, and no opaque ground plane in the sprite.

Required checklist:
1. Build a complete car silhouette and save the fresh `.blend` early.
2. Add wheels/tires, windows, lamps, grille, bumpers and restrained game-scale details with clear names and materials.
3. Add the orthographic hero camera and studio lights, set transparent film and an RGBA output for the sprite.
4. Reopen and inspect `{tool_blend}` with `get_scene_info` or `inspect_blend`.
5. Call `look(path="{tool_blend}", mode="angles", views=["front-right", "left"], output_prefix="stylized_review")`; inspect the actual returned pixels, correct framing and silhouette, then repeat the render-and-refine pass at least twice after blockout.
6. Render the final sprite PNG to `{tool_sprite}` with `render_blend` using the saved hero camera. Inspect its pixels, check the car is fully framed and that transparent pixels remain around it, then save the `.blend` and report both paths honestly.

If an MCP call returns an error, use its text to correct the next call and continue from the last saved scene. Do not stop until every checklist item is complete."""

        result = self.run_design_agent(
            prompt, self.root, timeout=3600, preserve_conversation=True,
        )
        names = action_names(result)
        self.assertEqual(result["status"], "finished", compact_result(result))
        self.assertGreaterEqual(sum(name.endswith("run_blender_script") for name in names), 3, names)
        self.assertTrue(has_tool(names, "blender_info"), names)
        self.assertTrue(has_tool(names, "look"), names)
        self.assertTrue(has_tool(names, "render_blend"), names)
        self.assertTrue(has_tool(names, "inspect_blend") or has_tool(names, "get_scene_info"), names)
        self.assertFalse(has_tool(names, "terminal"), names)
        self.assertFalse(any("upstream-blender" in name for name in names), names)

        observations_by_call = {event.get("tool_call_id"): event for event in result["observations"]}
        blender_actions = [
            event for event in result["actions"]
            if str(event.get("tool_name", "")).endswith("run_blender_script")
        ]
        blender_arguments = [action_payload(event.get("action")) for event in blender_actions]
        self.assertTrue(any(list(find_key(action, "script")) for action in blender_arguments), names)
        self.assertFalse(any(list(find_key(action, "script_path")) for action in blender_arguments), names)
        scripts = [
            script
            for action in blender_arguments
            for script in find_key(action, "script")
            if isinstance(script, str)
        ]
        self.assertTrue(scripts, "No inline Blender scripts were submitted")
        for script in scripts:
            self.assertLessEqual(len(script), 1800, "Blender scripts should stay short and focused")
            self.assertNotIn("use_auto_smooth", script)
            self.assertNotIn("bpy.ops.wm.open_mainfile", script)
        script_results = [
            (action, observation_json(observations_by_call.get(action.get("tool_call_id"), {})))
            for action in blender_actions
        ]
        saved_indexes = [
            index for index, (_, output) in enumerate(script_results)
            if output.get("exit_code") == 0 and blend.name in output.get("output", "")
        ]
        self.assertTrue(saved_indexes, script_results)
        for action, _ in script_results[saved_indexes[0] + 1:]:
            args = action_payload(action.get("action")).get("data", {})
            self.assertTrue(
                args.get("blend_file", "").endswith(blend.name)
                or args.get("path", "").endswith(blend.name),
                f"Later Blender edit did not reopen its saved scene: {args}",
            )
        self.assertGreaterEqual(sum(output.get("exit_code") == 0 for _, output in script_results), 3)

        successful_angle_preview = False
        successful_sprite_render = False
        for action in result["actions"]:
            name = str(action.get("tool_name", ""))
            args = action_payload(action.get("action")).get("data", {})
            observation = observations_by_call.get(action.get("tool_call_id"), {})
            if not observation or (observation.get("observation") or {}).get("is_error", False):
                continue
            if name.endswith("look") and args.get("mode") == "angles":
                successful_angle_preview = True
            if name.endswith("render_blend") and args.get("output_path", "").endswith(sprite.name):
                successful_sprite_render = True
        self.assertTrue(successful_angle_preview, "No successful multi-angle Blender pixel review")
        self.assertTrue(successful_sprite_render, "No successful saved-camera sprite render")
        self.assertTrue(blend.is_file(), f"Agent did not create {blend} from scratch")
        self.assertTrue(sprite.is_file(), f"Agent did not create {sprite}")
        sprite_bytes = sprite.read_bytes()
        self.assertTrue(sprite_bytes.startswith(b"\x89PNG\r\n\x1a\n"), sprite)
        self.assertEqual(sprite_bytes[25], 6, "The hero sprite PNG should contain RGBA pixels")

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
