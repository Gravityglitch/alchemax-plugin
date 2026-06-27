"""Tests for workspace management."""

import tempfile
import json
from pathlib import Path
import pytest
from alchemax_plugin.workspace import Workspace


def test_workspace_init():
    """Initialize workspace."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Override home for testing
        import alchemax_plugin.workspace as ws_module
        original_home = Path.home
        Path.home = lambda: Path(tmpdir)
        
        try:
            ws = Workspace("test")
            ws.init()
            
            assert ws.terraform_dir.exists()
            assert ws.apps_file.exists()
            
            data = json.loads(ws.apps_file.read_text())
            assert data["apps"] == []
        finally:
            Path.home = original_home


def test_add_and_get_app():
    """Add and retrieve apps."""
    with tempfile.TemporaryDirectory() as tmpdir:
        import alchemax_plugin.workspace as ws_module
        original_home = Path.home
        Path.home = lambda: Path(tmpdir)
        
        try:
            ws = Workspace("test")
            ws.init()
            
            ws.add_app("app1", "myimage:latest", 8000)
            apps = ws.load_apps()
            
            assert len(apps) == 1
            assert apps[0]["name"] == "app1"
            assert apps[0]["image"] == "myimage:latest"
            assert apps[0]["port"] == 8000
        finally:
            Path.home = original_home


def test_remove_app():
    """Remove app."""
    with tempfile.TemporaryDirectory() as tmpdir:
        import alchemax_plugin.workspace as ws_module
        original_home = Path.home
        Path.home = lambda: Path(tmpdir)

        try:
            ws = Workspace("test")
            ws.init()

            ws.add_app("app1", "img1:latest", 8000)
            ws.add_app("app2", "img2:latest", 8001)

            removed = ws.remove_app("app1")
            assert removed is True

            apps = ws.load_apps()
            assert len(apps) == 1
            assert apps[0]["name"] == "app2"
        finally:
            Path.home = original_home


def test_workspace_env():
    """Workspace with environment variables."""
    with tempfile.TemporaryDirectory() as tmpdir:
        import alchemax_plugin.workspace as ws_module
        original_home = Path.home
        Path.home = lambda: Path(tmpdir)

        try:
            ws = Workspace("test", region="eu-west-1")
            ws.init()

            env = {"DEBUG": "true", "DB_URL": "postgres://localhost"}
            ws.add_app("app1", "myimg:latest", 8000, env)

            app = ws.get_app("app1")
            assert app["env"]["DEBUG"] == "true"
            assert app["env"]["DB_URL"] == "postgres://localhost"
        finally:
            Path.home = original_home
