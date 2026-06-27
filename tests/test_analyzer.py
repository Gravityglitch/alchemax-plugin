"""Tests for source analysis."""

import tempfile
from pathlib import Path
import json
from alchemax_plugin.analyzer import SourceAnalyzer


def test_analyze_node():
    """Analyze Node.js project."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        source.joinpath("package.json").write_text('{"dependencies": {"next": "latest"}}')
        
        result = SourceAnalyzer.analyze(source)
        
        assert result["language"] == "node"
        assert result["framework"] == "next"


def test_analyze_python():
    """Analyze Python project."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        source.joinpath("requirements.txt").write_text("django==4.2")
        
        result = SourceAnalyzer.analyze(source)
        
        assert result["language"] == "python"
        assert result["framework"] == "django"


def test_analyze_go():
    """Analyze Go project."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        source.joinpath("go.mod").write_text("module example.com/app")
        
        result = SourceAnalyzer.analyze(source)
        
        assert result["language"] == "go"


def test_analyze_with_dockerfile():
    """Dockerfile present."""
    with tempfile.TemporaryDirectory() as tmpdir:
        source = Path(tmpdir)
        source.joinpath("Dockerfile").write_text("FROM alpine")
        
        result = SourceAnalyzer.analyze(source)
        
        assert result["has_dockerfile"] is True
        assert result["language"] is None
