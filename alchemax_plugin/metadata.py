"""Project metadata (alchemax.json) parsing and validation."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class AppConfig:
    """Single app configuration."""
    id: str
    port: int
    path: str = "."
    dockerfile: str = "Dockerfile"
    tag: str = "latest"
    health_check: Optional[str] = None
    env: dict[str, str] = field(default_factory=dict)
    secrets: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)

    @property
    def container_name(self) -> str:
        """Deployed container name in docker-compose."""
        return self.id

    def validate(self) -> list[str]:
        """Validate config. Return list of errors."""
        errors = []
        if not self.id:
            errors.append("app.id is required")
        if self.port < 1 or self.port > 65535:
            errors.append(f"app.port {self.port} out of range")
        if not self.path:
            errors.append("app.path is required")
        if not self.tag:
            errors.append("app.tag is required")
        return errors


@dataclass
class WorkspaceConfig:
    """Workspace-level configuration."""
    region: str = "us-east-1"
    instance_type: str = "t3.micro"
    ebs_volume_size: int = 10
    env: dict[str, str] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """Validate config."""
        errors = []
        if self.region not in [
            "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"
        ]:
            errors.append(f"workspace.region {self.region} not supported")
        if self.instance_type not in ["t3.micro", "t3.small", "t3.medium"]:
            errors.append(f"workspace.instance_type {self.instance_type} not supported")
        if self.ebs_volume_size < 1 or self.ebs_volume_size > 1000:
            errors.append(f"workspace.ebs_volume_size {self.ebs_volume_size} out of range")
        return errors


@dataclass
class ProjectMetadata:
    """Full project metadata from alchemax.json."""
    name: str
    apps: list[AppConfig] = field(default_factory=list)
    workspace: WorkspaceConfig = field(default_factory=WorkspaceConfig)

    def validate(self) -> list[str]:
        """Validate entire manifest."""
        errors = []
        if not self.name:
            errors.append("name is required")
        if not self.apps:
            errors.append("at least one app is required")

        # Validate each app
        app_ids = set()
        for i, app in enumerate(self.apps):
            app_errors = app.validate()
            errors.extend([f"apps[{i}]: {e}" for e in app_errors])
            
            if app.id in app_ids:
                errors.append(f"apps[{i}]: duplicate id '{app.id}'")
            app_ids.add(app.id)

            # Validate depends_on references
            for dep in app.depends_on:
                if dep not in app_ids and dep not in [a.id for a in self.apps]:
                    errors.append(f"apps[{i}]: depends_on '{dep}' not found")

        # Validate workspace
        ws_errors = self.workspace.validate()
        errors.extend([f"workspace: {e}" for e in ws_errors])

        return errors

    def deployment_order(self) -> list[str]:
        """Return app IDs in dependency order (topological sort)."""
        visited = set()
        order = []

        def visit(app_id: str) -> None:
            if app_id in visited:
                return
            visited.add(app_id)

            app = next((a for a in self.apps if a.id == app_id), None)
            if not app:
                return

            for dep in app.depends_on:
                visit(dep)

            order.append(app_id)

        for app in self.apps:
            visit(app.id)

        return order


def load_metadata(project_path: Path) -> Optional[ProjectMetadata]:
    """Load alchemax.json from project. Return None if not found."""
    manifest_file = Path(project_path) / "alchemax.json"
    if not manifest_file.exists():
        return None

    try:
        data = json.loads(manifest_file.read_text())
        return parse_metadata(data)
    except Exception:
        return None


def parse_metadata(data: dict[str, Any]) -> ProjectMetadata:
    """Parse metadata dict. Raise on invalid."""
    name = data.get("name", "")
    
    workspace_data = data.get("workspace", {})
    workspace = WorkspaceConfig(
        region=workspace_data.get("region", "us-east-1"),
        instance_type=workspace_data.get("instance_type", "t3.micro"),
        ebs_volume_size=workspace_data.get("ebs_volume_size", 10),
        env=workspace_data.get("env", {}),
    )

    apps = []
    for app_data in data.get("apps", []):
        app = AppConfig(
            id=app_data.get("id", ""),
            port=app_data.get("port", 8000),
            path=app_data.get("path", "."),
            dockerfile=app_data.get("dockerfile", "Dockerfile"),
            tag=app_data.get("tag", "latest"),
            health_check=app_data.get("health_check"),
            env=app_data.get("env", {}),
            secrets=app_data.get("secrets", []),
            depends_on=app_data.get("depends_on", []),
        )
        apps.append(app)

    metadata = ProjectMetadata(name=name, apps=apps, workspace=workspace)
    
    errors = metadata.validate()
    if errors:
        raise ValueError(f"Invalid metadata:\n" + "\n".join(errors))

    return metadata
