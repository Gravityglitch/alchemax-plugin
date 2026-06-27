"""Terraform state management: apps.json → terraform.tfvars.json."""

import json
from pathlib import Path
from typing import Any


def apps_to_tfvars(apps: list[dict[str, Any]], region: str) -> dict[str, Any]:
    """Convert apps list to Terraform variables format."""
    tfvars_apps = []
    for app in apps:
        tfvars_apps.append({
            "name": app["name"],
            "image": app["image"],
            "port": app["port"],
            "env": app.get("env", {}),
        })
    
    return {
        "apps": tfvars_apps,
        "region": region,
    }


def write_tfvars(workspace_dir: Path, apps: list[dict[str, Any]], region: str) -> None:
    """Write terraform.tfvars.json."""
    tfvars_path = workspace_dir / "terraform.tfvars.json"
    tfvars = apps_to_tfvars(apps, region)
    tfvars_path.write_text(json.dumps(tfvars, indent=2))


def read_tfvars(workspace_dir: Path) -> dict[str, Any]:
    """Read terraform.tfvars.json."""
    tfvars_path = workspace_dir / "terraform.tfvars.json"
    if not tfvars_path.exists():
        return {}
    return json.loads(tfvars_path.read_text())
