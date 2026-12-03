"""Host-side controller for the isolated checkout demonstration."""

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
from http.client import HTTPConnection
from pathlib import Path
from time import monotonic, sleep
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FILES = ("compose.yaml", "compose.incidents.yaml", "compose.logs.yaml", "compose.recovery.yaml")
HEALTHY = "checkout"
TARGET = "checkout-fault"
PAYLOAD = {"sku": "demo-widget", "unit_price_cents": 1000, "quantity": 2}


def docker_command(*arguments: str, env: dict[str, str] | None = None) -> str:
    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker is required")
    return subprocess.run(  # noqa: S603 - fixed commands; identifiers are validated before use
        [docker, *arguments],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        text=True,
        check=True,
        timeout=50,
    ).stdout.strip()


def request_json(
    port: int, path: str, *, authorization: str = "", payload: dict[str, object] | None = None
) -> tuple[int, dict[str, Any]]:
    connection = HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        headers = {"Authorization": authorization} if authorization else {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload)
        connection.request("POST" if body else "GET", path, body, headers)
        response = connection.getresponse()
        result = json.loads(response.read(65_537))
        if not isinstance(result, dict):
            raise RuntimeError("Unexpected local service response")
        return response.status, result
    finally:
        connection.close()


def require_success(response: tuple[int, dict[str, Any]]) -> dict[str, Any]:
    status, body = response
    if status != 200:
        raise RuntimeError(f"Local operation returned HTTP {status}. {body.get('detail', '')}")
    return body


def credential(name: str) -> str:
    return (ROOT / ".local" / f"{name}-token").read_text(encoding="utf-8").strip()


class Controller:
    def __init__(self, project: str, incident_ref: str) -> None:
        files = tuple(part for path in FILES for part in ("-f", path))
        self.compose = ("compose", "-p", project, "--profile", "fault", *files)
        self.project = project
        self.incident = f"/api/v1/incidents/{incident_ref}"
        self.api_port = self.port("api", "8080")
        basic = base64.b64encode(f"viewer:{credential('dashboard')}".encode()).decode()
        self.viewer = f"Basic {basic}"
        self.bearer = f"Bearer {credential('recovery-controller')}"

    def port(self, service: str, container_port: str) -> int:
        value = docker_command(*self.compose, "port", service, container_port)
        if re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}", value) is None:
            raise RuntimeError("The demo service must publish a single loopback port")
        return int(value.rsplit(":", 1)[1])

    def image(self, service: str) -> tuple[str, dict[str, str]]:
        container = docker_command(*self.compose, "ps", "-q", service)
        if re.fullmatch(r"[0-9a-f]{12,64}", container) is None:
            raise RuntimeError(f"Expected one running container for {service}")
        data = json.loads(docker_command("inspect", "--type", "container", container))[0]
        labels = data["Config"]["Labels"]
        image = data["Image"]
        if (
            labels.get("com.docker.compose.project") != self.project
            or labels.get("com.docker.compose.service") != service
            or not data["State"]["Running"]
            or re.fullmatch(r"sha256:[0-9a-f]{64}", image) is None
        ):
            raise RuntimeError("Unexpected Docker project, service, or image identity")
        settings = dict(item.split("=", 1) for item in data["Config"]["Env"])
        expected_service = "checkout-demo" if service == HEALTHY else "checkout-demo-fault"
        if (
            settings.get("APP_ENV") != "sandbox"
            or settings.get("DEMO_MODE") != "true"
            or settings.get("CHECKOUT_ENVIRONMENT") != "sandbox"
            or settings.get("CHECKOUT_SERVICE_NAME") != expected_service
        ):
            raise RuntimeError("Only the synthetic sandbox can be recovered here")
        return image, settings

    def current(self) -> dict[str, Any]:
        view = require_success(
            request_json(self.api_port, f"{self.incident}/recovery", authorization=self.viewer)
        )
        if not view["enabled"] or view["recovery"] is None:
            raise RuntimeError("There is no recovery proposal for this incident")
        return view["recovery"]

    def action(self, action: str, image: str) -> tuple[int, dict[str, Any]]:
        detail = require_success(
            request_json(self.api_port, self.incident, authorization=self.viewer)
        )
        return request_json(
            self.api_port,
            f"{self.incident}/recovery/{action}",
            authorization=self.bearer,
            payload={"state_version": detail["state_version"], "image_id": image},
        )

    def propose(self) -> dict[str, Any]:
        image, settings = self.image(HEALTHY)
        if settings.get("CHECKOUT_FAULT_MODE") != "none":
            raise RuntimeError("The baseline checkout must use the stable profile")
        receipt = require_success(
            request_json(self.port(HEALTHY, "8000"), "/checkout", payload=PAYLOAD)
        )
        if receipt.get("total_cents") != 2000:
            raise RuntimeError("The baseline image failed its checkout probe")
        return require_success(self.action("propose", image))

    def observe(self, image: str) -> dict[str, Any]:
        actual, settings = self.image(TARGET)
        if (
            actual != image
            or settings.get("CHECKOUT_FAULT_MODE") != "none"
            or settings.get("CHECKOUT_VERSION") != version(image)
        ):
            raise RuntimeError(
                "The running checkout does not match the approved recovery image and profile"
            )
        return require_success(self.action("observe", actual))

    def apply(self, image: str) -> dict[str, Any]:
        baseline, settings = self.image(HEALTHY)
        if baseline != image or settings.get("CHECKOUT_FAULT_MODE") != "none":
            raise RuntimeError("The local baseline has changed since the proposal")
        _, target_settings = self.image(TARGET)
        if target_settings.get("CHECKOUT_FAULT_MODE") != "absent_discount":
            raise RuntimeError("The service must be running the original synthetic fault profile")
        checkout_port = self.port(TARGET, "8000")
        docker_command("image", "inspect", "--format", "{{.Id}}", image)
        require_success(self.action("begin", image))
        # Once intent is consumed, uncertain Docker outcomes require read-only reconciliation.
        docker_command(
            *self.compose,
            "-f",
            "compose.recovered.yaml",
            "up",
            "-d",
            "--wait",
            "--wait-timeout",
            "30",
            "--no-deps",
            "--no-build",
            "--pull",
            "never",
            TARGET,
            env={
                **os.environ,
                "OPSGUARDIAN_CHECKOUT_PORT": str(checkout_port),
                "OPSGUARDIAN_RECOVERY_IMAGE": image,
                "OPSGUARDIAN_RECOVERY_VERSION": version(image),
            },
        )
        return self.observe(image)

    def verify(self, image: str) -> dict[str, Any]:
        checkout_port = self.port(TARGET, "8000")
        deadline = monotonic() + 94
        while monotonic() < deadline:
            actual, settings = self.image(TARGET)
            if (
                actual != image
                or settings.get("CHECKOUT_VERSION") != version(image)
                or settings.get("CHECKOUT_FAULT_MODE") != "none"
            ):
                raise RuntimeError("The running checkout changed during verification")
            for _ in range(10):
                request_json(checkout_port, "/checkout", payload=PAYLOAD)
                sleep(0.4)
            status, body = self.action("verify", image)
            if status == 200:
                return body
            if (
                status != 409
                or body.get("detail")
                != "Waiting for a full healthy window with fresh checkout traffic"
            ):
                return require_success((status, body))
        raise RuntimeError("Verification stopped before a final health decision")


def version(image: str) -> str:
    return f"recovery-{image.removeprefix('sha256:')}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("propose", "apply", "observe", "verify"))
    parser.add_argument("incident", help="Incident reference such as INC001")
    parser.add_argument("--project", help="Local Compose project name")
    args = parser.parse_args()
    project_file = ROOT / ".local" / "demo-project"
    selected_project = project_file.read_text().strip() if project_file.is_file() else "opsguardian"
    project = args.project or os.environ.get("OPSGUARDIAN_DEMO_PROJECT") or selected_project
    if (
        re.fullmatch(r"INC[0-9]{3,19}", args.incident) is None
        or re.fullmatch(r"opsguardian(?:-[a-z0-9-]+)?", project) is None
    ):
        parser.error("Use an OpsGuardian demo project and a canonical incident reference")
    try:
        if os.environ.get("DOCKER_CONTEXT") and os.environ.get("DOCKER_HOST"):
            raise RuntimeError("Select a single local Docker context or socket")
        endpoint = os.environ.get("DOCKER_HOST") or docker_command(
            "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
        )
        if not endpoint.startswith(("unix://", "npipe://")):
            raise RuntimeError("Only a local Docker socket is supported")
        controller = Controller(project, args.incident)
        if args.action == "propose":
            result = controller.propose()
        else:
            recovery = controller.current()
            image = recovery["image_id"]
            if not isinstance(image, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", image) is None:
                raise RuntimeError("Invalid recovery image ID")
            if (
                args.action != "apply"
                and recovery["status"]
                != {"observe": "deploying", "verify": "verifying"}[args.action]
            ):
                raise RuntimeError("The incident is in a different recovery stage")
            operation = {
                "apply": controller.apply,
                "observe": controller.observe,
                "verify": controller.verify,
            }[args.action]
            result = operation(image)
        print(json.dumps(result, indent=2))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
