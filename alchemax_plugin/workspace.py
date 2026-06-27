"""Workspace management: ~/.alp/<workspace> state and apps.json."""

import json
from pathlib import Path
from typing import Any, Optional


class Workspace:
    """Manages workspace state at ~/.alp/<workspace>/."""

    def __init__(self, workspace: str, region: str = "us-east-1"):
        self.name = workspace
        self.region = region
        self.base_dir = Path.home() / ".alp" / workspace
        self.terraform_dir = self.base_dir / "terraform"
        self.apps_file = self.base_dir / "apps.json"

    def init(self) -> None:
        """Initialize workspace directories."""
        self.terraform_dir.mkdir(parents=True, exist_ok=True)
        if not self.apps_file.exists():
            self.apps_file.write_text(json.dumps({"apps": [], "region": self.region}))

    def load_apps(self) -> list[dict[str, Any]]:
        """Load apps list from apps.json."""
        if not self.apps_file.exists():
            return []
        data = json.loads(self.apps_file.read_text())
        return data.get("apps", [])

    def save_apps(self, apps: list[dict[str, Any]]) -> None:
        """Save apps list to apps.json."""
        data = {"apps": apps, "region": self.region}
        self.apps_file.write_text(json.dumps(data, indent=2))

    def get_app(self, app_name: str) -> Optional[dict[str, Any]]:
        """Get app by name."""
        apps = self.load_apps()
        for app in apps:
            if app["name"] == app_name:
                return app
        return None

    def add_app(self, name: str, image: str, port: int, env: Optional[dict] = None) -> None:
        """Add or update app."""
        apps = self.load_apps()
        env = env or {}
        app = {"name": name, "image": image, "port": port, "env": env}
        
        existing = next((i for i, a in enumerate(apps) if a["name"] == name), None)
        if existing is not None:
            apps[existing] = app
        else:
            apps.append(app)
        
        self.save_apps(apps)

    def remove_app(self, app_name: str) -> bool:
        """Remove app by name. Return True if removed."""
        apps = self.load_apps()
        original_len = len(apps)
        apps = [a for a in apps if a["name"] != app_name]
        if len(apps) < original_len:
            self.save_apps(apps)
            return True
        return False
