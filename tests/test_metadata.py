"""Tests for project metadata (alchemax.json)."""

import json
import tempfile
from pathlib import Path
import pytest
from alchemax_plugin.metadata import (
    load_metadata,
    parse_metadata,
    AppConfig,
    WorkspaceConfig,
    ProjectMetadata,
)


def test_load_metadata_not_found():
    """Metadata file doesn't exist."""
    with tempfile.TemporaryDirectory() as tmpdir:
        result = load_metadata(Path(tmpdir))
        assert result is None


def test_parse_metadata_minimal():
    """Minimal valid metadata."""
    data = {
        "name": "test-project",
        "apps": [
            {
                "id": "backend",
                "port": 8000,
            }
        ],
    }
    
    metadata = parse_metadata(data)
    assert metadata.name == "test-project"
    assert len(metadata.apps) == 1
    assert metadata.apps[0].id == "backend"
    assert metadata.apps[0].port == 8000
    assert metadata.workspace.region == "us-east-1"


def test_parse_metadata_with_env_secrets():
    """Metadata with env and secrets split."""
    data = {
        "name": "cloud-suite",
        "apps": [
            {
                "id": "backend",
                "port": 8000,
                "path": "./api",
                "tag": "v1.0.0",
                "env": {"LOG_LEVEL": "info"},
                "secrets": ["DATABASE_URL", "API_KEY"],
            }
        ],
    }
    
    metadata = parse_metadata(data)
    app = metadata.apps[0]
    assert app.env == {"LOG_LEVEL": "info"}
    assert app.secrets == ["DATABASE_URL", "API_KEY"]
    assert app.tag == "v1.0.0"


def test_parse_metadata_with_dependencies():
    """Metadata with app dependencies."""
    data = {
        "name": "complex-project",
        "apps": [
            {"id": "backend", "port": 8000},
            {"id": "worker", "port": 8001, "depends_on": ["backend"]},
            {"id": "scheduler", "port": 8002, "depends_on": ["backend", "worker"]},
        ],
    }
    
    metadata = parse_metadata(data)
    assert metadata.apps[1].depends_on == ["backend"]
    assert metadata.apps[2].depends_on == ["backend", "worker"]


def test_deployment_order():
    """Topological sort of dependencies."""
    data = {
        "name": "complex",
        "apps": [
            {"id": "db", "port": 5432},
            {"id": "api", "port": 8000, "depends_on": ["db"]},
            {"id": "worker", "port": 8001, "depends_on": ["api"]},
            {"id": "frontend", "port": 3000, "depends_on": ["api"]},
        ],
    }
    
    metadata = parse_metadata(data)
    order = metadata.deployment_order()
    
    # db comes first
    assert order.index("db") == 0
    # api comes after db
    assert order.index("api") > order.index("db")
    # worker and frontend come after api
    assert order.index("worker") > order.index("api")
    assert order.index("frontend") > order.index("api")


def test_validate_missing_name():
    """Validation fails without name."""
    data = {
        "apps": [{"id": "backend", "port": 8000}],
    }
    
    with pytest.raises(ValueError, match="name is required"):
        parse_metadata(data)


def test_validate_no_apps():
    """Validation fails without apps."""
    data = {"name": "test"}
    
    with pytest.raises(ValueError, match="at least one app is required"):
        parse_metadata(data)


def test_validate_duplicate_app_ids():
    """Validation fails with duplicate app IDs."""
    data = {
        "name": "test",
        "apps": [
            {"id": "backend", "port": 8000},
            {"id": "backend", "port": 8001},
        ],
    }
    
    with pytest.raises(ValueError, match="duplicate id"):
        parse_metadata(data)


def test_validate_invalid_port():
    """Validation fails with invalid port."""
    data = {
        "name": "test",
        "apps": [{"id": "backend", "port": 99999}],
    }
    
    with pytest.raises(ValueError, match="out of range"):
        parse_metadata(data)


def test_validate_missing_dependency():
    """Validation fails if depends_on references missing app."""
    data = {
        "name": "test",
        "apps": [
            {"id": "backend", "port": 8000, "depends_on": ["nonexistent"]},
        ],
    }
    
    with pytest.raises(ValueError, match="not found"):
        parse_metadata(data)


def test_load_from_file():
    """Load metadata from actual file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        project_path = Path(tmpdir)
        metadata_file = project_path / "alchemax.json"
        
        data = {
            "name": "test-app",
            "apps": [{"id": "main", "port": 8000}],
        }
        metadata_file.write_text(json.dumps(data))
        
        metadata = load_metadata(project_path)
        assert metadata is not None
        assert metadata.name == "test-app"
        assert metadata.apps[0].id == "main"
