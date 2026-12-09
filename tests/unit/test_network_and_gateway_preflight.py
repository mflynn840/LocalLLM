from __future__ import annotations

import os
import subprocess

from tests.support import REPO_ROOT


def test_litellm_preflight_rejects_placeholder_and_short_master_keys():
    script = REPO_ROOT / "scripts/litellm-entrypoint.sh"
    for value in ("sk-local-dev-change-me", "short"):
        environment = {**os.environ, "LITELLM_MASTER_KEY": value}
        result = subprocess.run(
            ["sh", str(script), "--help"],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0
        assert "LITELLM_MASTER_KEY must" in result.stderr


def test_ingress_preflight_rejects_lan_bind_without_explicit_opt_in():
    script = REPO_ROOT / "ingress/entrypoint.sh"
    environment = {
        **os.environ,
        "BACKEND_BIND_ADDRESS": "0.0.0.0",
        "ALLOW_LAN_EXPOSURE": "false",
    }
    result = subprocess.run(
        ["sh", str(script)],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "LAN LiteLLM binding requires ALLOW_LAN_EXPOSURE=true" in result.stderr
