"""Keep container workspace writers on the host user's numeric identity."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_openhands_workspace_services_use_the_configured_host_uid():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    user = 'user: "${OPENHANDS_UID:-1000}:${OPENHANDS_WORKSPACE_GID:-1000}"'

    assert compose.count(user) >= 3
    assert "OPENHANDS_UID: ${OPENHANDS_UID:-1000}" in compose


def test_install_and_workspace_preparation_set_the_host_uid_contract():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    preparation = (ROOT / "scripts/openhands/prepare-openhands-workspace.sh").read_text(
        encoding="utf-8"
    )
    dockerfile = (ROOT / "services/openhands/Dockerfile").read_text(encoding="utf-8")

    assert "OPENHANDS_UID=1000" in example
    assert '"OPENHANDS_UID": ("1000", str(os.getuid()))' in installer
    assert '"OPENHANDS_UID": str(os.getuid())' in preparation
    assert 'ARG OPENHANDS_UID=1000' in dockerfile
    assert 'usermod --non-unique --uid "${OPENHANDS_UID}" openhands' in dockerfile
