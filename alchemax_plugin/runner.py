"""Terraform runner for infrastructure provisioning."""

import json
import subprocess
from pathlib import Path
from typing import Any, Optional


class TerraformError(Exception):
    """Raised when Terraform commands fail."""

    pass


class TerraformRunner:
    """Executes Terraform commands."""

    def __init__(self, workspace_dir: Path):
        self.workspace_dir = Path(workspace_dir)
        if not self.workspace_dir.exists():
            raise TerraformError(f"Workspace directory does not exist: {workspace_dir}")

    def init(self) -> None:
        """Initialize Terraform."""
        cmd = ["terraform", "init"]
        self._run_cmd(cmd, cwd=self.workspace_dir)

    def apply(self, auto_approve: bool = False) -> dict[str, Any]:
        """Apply Terraform changes. Return outputs."""
        cmd = ["terraform", "apply"]
        if auto_approve:
            cmd.append("-auto-approve")
        
        self._run_cmd(cmd, cwd=self.workspace_dir)
        return self.output()

    def destroy(self, auto_approve: bool = False) -> None:
        """Destroy Terraform resources."""
        cmd = ["terraform", "destroy"]
        if auto_approve:
            cmd.append("-auto-approve")
        
        self._run_cmd(cmd, cwd=self.workspace_dir)

    def output(self) -> dict[str, Any]:
        """Get Terraform outputs as JSON."""
        cmd = ["terraform", "output", "-json"]
        result = subprocess.run(
            cmd,
            cwd=self.workspace_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        
        if result.returncode != 0:
            if "no output" in result.stdout.lower() or result.stdout.strip() == "{}":
                return {}
            raise TerraformError(f"Terraform output failed: {result.stderr}")
        
        try:
            data = json.loads(result.stdout)
            # Extract raw values from Terraform output format: {"key": {"value": ...}}
            return {k: v.get("value") if isinstance(v, dict) else v for k, v in data.items()}
        except json.JSONDecodeError:
            return {}

    def validate(self) -> bool:
        """Validate Terraform configuration."""
        cmd = ["terraform", "validate", "-json"]
        result = subprocess.run(
            cmd,
            cwd=self.workspace_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0

    @staticmethod
    def _run_cmd(cmd: list[str], cwd: Path) -> str:
        """Run command and raise on failure."""
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if result.returncode != 0:
            raise TerraformError(f"Command failed: {result.stderr}")
        return result.stdout
