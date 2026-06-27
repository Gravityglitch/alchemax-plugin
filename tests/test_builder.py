"""Tests for Docker builder."""

import tempfile
from pathlib import Path
import pytest
from alchemax_plugin.builder import DockerBuilder, AnalysisResult


def test_analyze_with_dockerfile():
    """Analyze source with existing Dockerfile."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        (source / "Dockerfile").write_text("FROM python:3.13")
        
        builder = DockerBuilder()
        analysis = builder.analyze(str(source))
        
        assert analysis.has_dockerfile is True
        assert analysis.language is None
        assert analysis.framework is None


def test_analyze_node_project():
    """Detect Node.js + Express."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        source.joinpath("package.json").write_text('{"dependencies": {"express": "^4.0"}}')
        
        builder = DockerBuilder()
        analysis = builder.analyze(str(source))
        
        assert analysis.has_dockerfile is False
        assert analysis.language == "node"
        assert analysis.framework == "express"
        assert analysis.suggested_dockerfile is not None


def test_analyze_python_project():
    """Detect Python + FastAPI."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        source.joinpath("requirements.txt").write_text("fastapi==0.104.0")
        
        builder = DockerBuilder()
        analysis = builder.analyze(str(source))
        
        assert analysis.has_dockerfile is False
        assert analysis.language == "python"
        assert analysis.framework == "fastapi"
        assert analysis.suggested_dockerfile is not None


def test_analyze_no_language():
    """No Dockerfile or detected language."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        (source / "README.md").write_text("# Test")
        
        builder = DockerBuilder()
        analysis = builder.analyze(str(source))
        
        assert analysis.has_dockerfile is False
        assert analysis.language is None
        assert analysis.framework is None
        assert analysis.suggested_dockerfile is None
