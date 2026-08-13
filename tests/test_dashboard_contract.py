"""The project side of the dashboard workload contract: the declaration this repository owns, and
the deployment wiring that provisions the control token without ever holding its value."""
import json
import re
from pathlib import Path

from unflincher.routes.dash_control import QUIESCE_PATH, RESUME_PATH

ROOT = Path(__file__).resolve().parents[1]
DECLARATION_PATH = ROOT / "ops" / "dashboard" / "workload.declaration.json"
QUADLET = ROOT / "deploy" / "quadlet" / "unflincher.container"
DEPLOY_README = ROOT / "deploy" / "README.md"

DEPLOY_SCRIPT = ROOT / "deploy" / "scripts" / "deploy-unflincher.sh"
DEPLOYMENT_DOC = ROOT / "docs" / "deployment.md"

SECRET_NAME = "unflincher-dash-control-token"
SECRET_MOUNT_PATH = "/run/secrets/dash-control-token"
TOKEN_FILE_VARIABLE = "UNFLINCHER_DASH_CONTROL_TOKEN_FILE"


def _declaration() -> dict:
    return json.loads(DECLARATION_PATH.read_text(encoding="utf-8"))


def test_declaration_identifies_this_workload():
    declaration = _declaration()

    assert declaration["apiVersion"] == "dash.shunlyu.com/v1alpha1"
    assert declaration["kind"] == "WorkloadDeclaration"
    assert declaration["metadata"] == {"name": "diary", "displayName": "Diary"}


def test_declaration_requests_one_web_lifecycle_role():
    lifecycle = _declaration()["spec"]["capabilities"]["core.lifecycle"]

    assert lifecycle == {"version": 1, "roles": ["web"]}


def test_declaration_quiesce_capability_matches_the_implemented_routes():
    quiesce = _declaration()["spec"]["capabilities"]["core.quiesce"]

    assert quiesce == {
        "version": 1,
        "port": "http",
        "pausePath": "/internal/dash-control/quiesce",
        "statusPath": "/internal/dash-control/quiesce",
        "resumePath": "/internal/dash-control/resume",
    }
    # The declaration is a promise about this application's own routes, so it must not drift
    # away from the paths the router actually serves.
    assert quiesce["pausePath"] == QUIESCE_PATH
    assert quiesce["statusPath"] == QUIESCE_PATH
    assert quiesce["resumePath"] == RESUME_PATH


def test_declaration_health_check_uses_the_existing_healthz_endpoint():
    health = _declaration()["spec"]["capabilities"]["core.health"]

    assert health == {
        "version": 1,
        "checks": [
            {
                "name": "ready",
                "kind": "http",
                "port": "http",
                "path": "/healthz",
                "expectStatus": 200,
                "timeoutSeconds": 5,
            }
        ],
    }


def test_declaration_publishes_only_the_logical_container_port():
    declaration = _declaration()

    assert declaration["spec"]["ports"] == {"http": {"containerPort": 8000}}
    # The logical port must be the port the container actually listens on, not the host port.
    assert "127.0.0.1:8096:8000" in QUADLET.read_text(encoding="utf-8")


def test_declaration_declares_no_host_resources():
    text = DECLARATION_PATH.read_text(encoding="utf-8")
    declaration = _declaration()

    for forbidden in (
        ".service",
        ".container",
        "unflincher",
        "systemctl",
        "podman",
        "secret",
        "8096",
        "/run/",
        "/data",
        "Exec",
        "command",
    ):
        assert forbidden not in text, forbidden

    assert set(declaration["spec"]) == {"capabilities", "ports"}
    assert set(declaration["spec"]["capabilities"]) == {
        "core.lifecycle",
        "core.quiesce",
        "core.health",
    }


def test_quadlet_mounts_the_control_token_secret_as_a_file():
    text = QUADLET.read_text(encoding="utf-8")

    assert f"Secret={SECRET_NAME},type=mount,target={SECRET_MOUNT_PATH}" in text
    assert f"Environment={TOKEN_FILE_VARIABLE}={SECRET_MOUNT_PATH}" in text


def test_quadlet_never_carries_the_token_value_in_the_environment():
    text = QUADLET.read_text(encoding="utf-8")

    assert f"Secret={SECRET_NAME},type=env" not in text
    assert "UNFLINCHER_DASH_CONTROL_TOKEN=" not in text
    assert re.search(rf"{TOKEN_FILE_VARIABLE}=(?!{re.escape(SECRET_MOUNT_PATH)})", text) is None


def test_deploy_readme_documents_creation_rotation_and_verification():
    text = DEPLOY_README.read_text(encoding="utf-8")

    for token in (
        f"podman secret create {SECRET_NAME}",
        "--replace",
        "podman secret rm unflincher-dash-control-token",
        SECRET_MOUNT_PATH,
        TOKEN_FILE_VARIABLE,
        "systemctl --user restart unflincher.service",
        "X-Dash-Control-Token",
        QUIESCE_PATH,
        RESUME_PATH,
    ):
        assert token in text, token

    assert "never be committed" in text
    assert "never be passed as an environment variable" in text


def test_no_deployment_file_contains_token_material():
    """Only the secret NAME and its mount path may appear in the repository."""
    for path in (QUADLET, DEPLOY_README, DECLARATION_PATH):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"X-Dash-Control-Token:\s*[A-Za-z0-9+/=_-]{8,}", text), path
        assert not re.search(
            r"(?i)dash[_-]control[_-]token\s*=\s*['\"]?[A-Za-z0-9+/=_-]{16,}", text
        ), path


def test_deploy_refuses_before_touching_a_deployment_without_the_control_secret():
    text = DEPLOY_SCRIPT.read_text(encoding="utf-8")

    assert "DASH_CONTROL_SECRET_NAME" in text
    assert f'UNFLINCHER_DASH_CONTROL_SECRET:-{SECRET_NAME}' in text
    assert 'podman secret exists "$DASH_CONTROL_SECRET_NAME"' in text
    assert text.index("DASH_CONTROL_SECRET_NAME") < text.index("preflight_images_and_service()")


def test_deployment_doc_requires_the_control_secret_before_the_first_start():
    text = DEPLOYMENT_DOC.read_text(encoding="utf-8")

    assert f"podman secret create {SECRET_NAME}" in text
    assert SECRET_MOUNT_PATH in text
    assert text.index(f"podman secret create {SECRET_NAME}") < text.index(
        "systemctl --user start unflincher.service"
    )
