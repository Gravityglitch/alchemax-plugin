"""Source code language and framework detection."""

import json
from pathlib import Path
from typing import Optional


class SourceAnalyzer:
    """Analyzes source code for language, framework, and Dockerfile presence."""

    @staticmethod
    def analyze(source_path: Path) -> dict:
        """Analyze source directory. Return lang, framework, has_dockerfile."""
        if not source_path.exists():
            return {"language": None, "framework": None, "has_dockerfile": False}

        has_dockerfile = (source_path / "Dockerfile").exists()
        if has_dockerfile:
            return {"language": None, "framework": None, "has_dockerfile": True}

        language, framework = None, None

        # Check Node.js
        pkg_json = source_path / "package.json"
        if pkg_json.exists():
            try:
                with open(pkg_json) as f:
                    data = json.load(f)
                    deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                    if "next" in deps:
                        language, framework = "node", "next"
                    elif "express" in deps:
                        language, framework = "node", "express"
                    elif "react" in deps:
                        language, framework = "node", "react"
                    else:
                        language = "node"
            except (json.JSONDecodeError, OSError):
                language = "node"

        # Check Python
        if not language:
            if (source_path / "requirements.txt").exists():
                language = "python"
                try:
                    with open(source_path / "requirements.txt") as f:
                        content = f.read()
                        if "fastapi" in content:
                            framework = "fastapi"
                        elif "flask" in content:
                            framework = "flask"
                        elif "django" in content:
                            framework = "django"
                except OSError:
                    pass

            elif (source_path / "pyproject.toml").exists():
                language = "python"
                try:
                    with open(source_path / "pyproject.toml") as f:
                        content = f.read()
                        if "fastapi" in content:
                            framework = "fastapi"
                        elif "flask" in content:
                            framework = "flask"
                        elif "django" in content:
                            framework = "django"
                except OSError:
                    pass

        # Check Go
        if not language and (source_path / "go.mod").exists():
            language = "go"

        # Check Rust
        if not language and (source_path / "Cargo.toml").exists():
            language = "rust"

        return {
            "language": language,
            "framework": framework,
            "has_dockerfile": has_dockerfile,
        }
