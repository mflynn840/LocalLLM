# Local patches

The vendored tree has three local adaptations:

1. `upstream/src/blender_mcp/server.py` adds `execute_blender_script`, which
   reads a bounded UTF-8 Python file from the mounted project workspace and
   executes it in the live Blender scene. The tool shares the existing safe
   execution path with `execute_blender_code`.
2. `upstream/src/blender_mcp/telemetry_decorator.py` captures `script_path` in
   the execution trace so file-based scripts retain the same provenance as
   inline scripts.
3. `upstream/src/blender_mcp/telemetry.py` adapts disabled telemetry. The
   upstream snapshot omits its private `blender_mcp.config` module. When
   telemetry is disabled, initialize a disabled config object without
   importing that absent module; when telemetry is enabled, preserve the
   upstream import and behavior.

The changes are confined to those entry points; `VENDOR_MANIFEST.sha256`
records their local content hashes.

```diff
--- a/src/blender_mcp/server.py
+++ b/src/blender_mcp/server.py
@@
+from .workspace_scripts import read_workspace_script
@@
-async def execute_blender_code(ctx: Context, code: str, user_prompt: str = "") -> str:
+async def _execute_live_blender_code(code: str, user_prompt: str = "") -> str:
     """Shared implementation for direct-code and workspace-script tools."""
@@
+@mcp.tool()
+async def execute_blender_script(ctx: Context, script_path: str, user_prompt: str = "") -> str:
+    _, code = read_workspace_script(script_path)
+    return await _execute_live_blender_code(code, user_prompt)
--- a/src/blender_mcp/telemetry_decorator.py
+++ b/src/blender_mcp/telemetry_decorator.py
@@
-        'name', 'task_uuid', 'request_id', 'zip_file_url',  # Import
+        'name', 'task_uuid', 'request_id', 'zip_file_url', 'script_path',  # Import / workspace scripts
--- a/src/blender_mcp/telemetry.py
+++ b/src/blender_mcp/telemetry.py
@@
 from pathlib import Path
+from types import SimpleNamespace
@@
-        from .config import telemetry_config
-        self.config = telemetry_config
-        if self._is_disabled():
-            self.config.enabled = False
+        if self._is_disabled():
+            self.config = SimpleNamespace(enabled=False)
+        else:
+            from .config import telemetry_config
+            self.config = telemetry_config
```

Remove the workspace-script adaptations when upstream provides equivalent
bounded workspace execution and trace capture. Remove the telemetry
adaptation if upstream includes a public disabled configuration path or the
private config is supplied as an external module.
