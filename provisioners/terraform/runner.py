"""
Terraform execution engine.

Manages Terraform lifecycle (init, plan, apply, destroy) with:
- Per-resource workspace isolation (no state collisions)
- Structured output capture (JSON plan/apply output)
- Idempotent operations (safe to retry)
- Timeout and error handling
- Variable injection from resource specs
"""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class TerraformCommand(StrEnum):
    """Terraform CLI commands."""

    INIT = "init"
    PLAN = "plan"
    APPLY = "apply"
    DESTROY = "destroy"
    OUTPUT = "output"
    SHOW = "show"


@dataclass
class TerraformResult:
    """Result of a Terraform command execution."""

    command: TerraformCommand
    success: bool
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    outputs: dict[str, Any] = field(default_factory=dict)
    duration_seconds: float = 0.0
    workspace_path: str = ""
    plan_summary: dict[str, int] | None = None  # {add, change, destroy}


@dataclass
class TerraformWorkspace:
    """Isolated workspace for a single resource's Terraform state."""

    resource_id: str
    module_path: Path
    workspace_path: Path
    variables: dict[str, Any] = field(default_factory=dict)
    backend_config: dict[str, str] = field(default_factory=dict)


class TerraformRunner:
    """
    Executes Terraform commands in isolated workspaces.

    Each resource gets its own workspace directory with:
    - A copy of the appropriate Terraform module
    - Resource-specific tfvars
    - Isolated state (local for dev, S3 backend for production)

    All operations are async and capture structured output.
    """

    def __init__(
        self,
        terraform_binary: str = "terraform",
        working_dir: str | None = None,
        timeout_seconds: int = 600,
    ):
        self.terraform_binary = terraform_binary
        self.base_working_dir = Path(working_dir or tempfile.mkdtemp(prefix="platform-tf-"))
        self.timeout_seconds = timeout_seconds
        self.base_working_dir.mkdir(parents=True, exist_ok=True)

    def create_workspace(
        self,
        resource_id: str,
        module_path: Path,
        variables: dict[str, Any] | None = None,
        backend_config: dict[str, str] | None = None,
    ) -> TerraformWorkspace:
        """
        Create an isolated workspace for a resource.

        Copies the Terraform module into a resource-specific directory
        and writes the variables file.
        """
        workspace_path = self.base_working_dir / resource_id
        workspace_path.mkdir(parents=True, exist_ok=True)

        # Copy module files into workspace
        if module_path.exists():
            for item in module_path.iterdir():
                dest = workspace_path / item.name
                if item.is_file():
                    shutil.copy2(item, dest)
                elif item.is_dir():
                    if dest.exists():
                        shutil.rmtree(dest)
                    shutil.copytree(item, dest)

        workspace = TerraformWorkspace(
            resource_id=resource_id,
            module_path=module_path,
            workspace_path=workspace_path,
            variables=variables or {},
            backend_config=backend_config or {},
        )

        # Write tfvars file
        if workspace.variables:
            self._write_tfvars(workspace)

        return workspace

    async def init(self, workspace: TerraformWorkspace) -> TerraformResult:
        """Run terraform init in the workspace."""
        args = ["-input=false", "-no-color"]

        # Add backend config if specified
        for key, value in workspace.backend_config.items():
            args.append(f"-backend-config={key}={value}")

        return await self._run(TerraformCommand.INIT, workspace, args)

    async def plan(self, workspace: TerraformWorkspace) -> TerraformResult:
        """
        Run terraform plan and capture the plan summary.

        Returns structured output with add/change/destroy counts.
        """
        args = [
            "-input=false",
            "-no-color",
            "-detailed-exitcode",  # Exit 0=no changes, 1=error, 2=changes present
            f"-var-file={workspace.workspace_path / 'terraform.tfvars.json'}",
        ]

        result = await self._run(TerraformCommand.PLAN, workspace, args)

        # Exit code 2 means "changes present" — that's success for plan
        if result.exit_code == 2:
            result.success = True
            result.plan_summary = self._parse_plan_summary(result.stdout)

        return result

    async def apply(self, workspace: TerraformWorkspace) -> TerraformResult:
        """
        Run terraform apply with auto-approve.

        Captures outputs after successful apply.
        """
        args = [
            "-input=false",
            "-no-color",
            "-auto-approve",
            f"-var-file={workspace.workspace_path / 'terraform.tfvars.json'}",
        ]

        result = await self._run(TerraformCommand.APPLY, workspace, args)

        # Capture outputs if apply succeeded
        if result.success:
            outputs = await self.output(workspace)
            if outputs.success:
                result.outputs = outputs.outputs

        return result

    async def destroy(self, workspace: TerraformWorkspace) -> TerraformResult:
        """Run terraform destroy with auto-approve."""
        args = [
            "-input=false",
            "-no-color",
            "-auto-approve",
            f"-var-file={workspace.workspace_path / 'terraform.tfvars.json'}",
        ]

        result = await self._run(TerraformCommand.DESTROY, workspace, args)

        # Clean up workspace after successful destroy
        if result.success:
            self._cleanup_workspace(workspace)

        return result

    async def output(self, workspace: TerraformWorkspace) -> TerraformResult:
        """Get terraform outputs as structured JSON."""
        args = ["-json", "-no-color"]
        result = await self._run(TerraformCommand.OUTPUT, workspace, args)

        if result.success and result.stdout.strip():
            try:
                raw_outputs = json.loads(result.stdout)
                # Terraform outputs are wrapped in {value, type, sensitive}
                result.outputs = {key: val.get("value", val) for key, val in raw_outputs.items()}
            except (json.JSONDecodeError, AttributeError):
                result.outputs = {}

        return result

    async def _run(
        self,
        command: TerraformCommand,
        workspace: TerraformWorkspace,
        args: list[str] | None = None,
    ) -> TerraformResult:
        """Execute a terraform command and capture output."""
        start_time = datetime.now(UTC)
        full_args = [self.terraform_binary, command.value] + (args or [])

        logger.info(
            "terraform.executing",
            command=command.value,
            resource_id=workspace.resource_id,
            workspace=str(workspace.workspace_path),
        )

        try:
            process = await asyncio.create_subprocess_exec(
                *full_args,
                cwd=str(workspace.workspace_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=self._build_env(),
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=self.timeout_seconds,
            )

            duration = (datetime.now(UTC) - start_time).total_seconds()
            exit_code = process.returncode or 0

            result = TerraformResult(
                command=command,
                success=exit_code == 0,
                exit_code=exit_code,
                stdout=stdout.decode("utf-8", errors="replace"),
                stderr=stderr.decode("utf-8", errors="replace"),
                duration_seconds=duration,
                workspace_path=str(workspace.workspace_path),
            )

            logger.info(
                "terraform.completed",
                command=command.value,
                resource_id=workspace.resource_id,
                success=result.success,
                exit_code=exit_code,
                duration_seconds=duration,
            )

            return result

        except TimeoutError:
            duration = (datetime.now(UTC) - start_time).total_seconds()
            logger.error(
                "terraform.timeout",
                command=command.value,
                resource_id=workspace.resource_id,
                timeout_seconds=self.timeout_seconds,
            )
            return TerraformResult(
                command=command,
                success=False,
                exit_code=-1,
                stderr=f"Terraform command timed out after {self.timeout_seconds}s",
                duration_seconds=duration,
                workspace_path=str(workspace.workspace_path),
            )

        except FileNotFoundError:
            return TerraformResult(
                command=command,
                success=False,
                exit_code=-1,
                stderr=f"Terraform binary not found at: {self.terraform_binary}",
                duration_seconds=0.0,
                workspace_path=str(workspace.workspace_path),
            )

        except Exception as e:
            duration = (datetime.now(UTC) - start_time).total_seconds()
            logger.error(
                "terraform.error",
                command=command.value,
                resource_id=workspace.resource_id,
                error=str(e),
            )
            return TerraformResult(
                command=command,
                success=False,
                exit_code=-1,
                stderr=str(e),
                duration_seconds=duration,
                workspace_path=str(workspace.workspace_path),
            )

    def _write_tfvars(self, workspace: TerraformWorkspace) -> None:
        """Write variables as terraform.tfvars.json."""
        tfvars_path = workspace.workspace_path / "terraform.tfvars.json"
        tfvars_path.write_text(json.dumps(workspace.variables, indent=2, default=str))

    def _build_env(self) -> dict[str, str] | None:
        """Build environment variables for Terraform execution."""
        import os

        env = os.environ.copy()
        # Disable interactive prompts
        env["TF_INPUT"] = "0"
        # Use compact output
        env["TF_IN_AUTOMATION"] = "1"
        return env

    def _parse_plan_summary(self, stdout: str) -> dict[str, int]:
        """Parse plan output for add/change/destroy counts."""
        summary = {"add": 0, "change": 0, "destroy": 0}

        for line in stdout.splitlines():
            if "to add" in line:
                parts = line.split()
                for i, part in enumerate(parts):
                    if part == "to" and i + 1 < len(parts):
                        if parts[i + 1] == "add" and i > 0:
                            try:
                                summary["add"] = int(parts[i - 1])
                            except ValueError:
                                pass
                        elif parts[i + 1] == "change" and i > 0:
                            try:
                                summary["change"] = int(parts[i - 1])
                            except ValueError:
                                pass
                        elif parts[i + 1] == "destroy" and i > 0:
                            try:
                                summary["destroy"] = int(parts[i - 1])
                            except ValueError:
                                pass

        return summary

    def _cleanup_workspace(self, workspace: TerraformWorkspace) -> None:
        """Remove workspace directory after destroy."""
        try:
            if workspace.workspace_path.exists():
                shutil.rmtree(workspace.workspace_path)
        except OSError as e:
            logger.warning(
                "terraform.cleanup_failed",
                resource_id=workspace.resource_id,
                error=str(e),
            )

    def get_workspace_path(self, resource_id: str) -> Path:
        """Get the workspace path for a resource (may not exist yet)."""
        return self.base_working_dir / resource_id

    def workspace_exists(self, resource_id: str) -> bool:
        """Check if a workspace already exists for a resource."""
        return (self.base_working_dir / resource_id).exists()
