# Local Unity skill changes

This skill is copied from `services/openhands/third_party/unity-mcp/upstream/unity-mcp-skill/`.
The intentional local additions in `SKILL.md` are the **OpenHands adapter notes**: they map the
upstream resource-first workflow to OpenHands' `list_unity_resources` and `read_unity_resource`
tools, explain how to recover when the Unity Editor plugin has no session or a stale state
resource, document the batch-mode `UNITY_MCP_ALLOW_BATCH` startup requirement, and describe that
`file_editor` cannot access WSL host paths outside the `/projects` mount. They also distinguish a
rejected MCP write call from a successful write with a readback mismatch. Keep these notes when
refreshing the copy; the remaining skill content follows the vendored upstream version.
