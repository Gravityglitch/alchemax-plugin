"""Docker image builder and registry push."""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class DockerAuthError(Exception):
    """Raised when Docker registry authentication fails."""

    pass


class DockerBuildError(Exception):
    """Raised when Docker build fails."""

    pass


@dataclass
class AnalysisResult:
    """Result of source code analysis."""

    has_dockerfile: bool
    language: Optional[str]
    framework: Optional[str]
    suggested_dockerfile: Optional[str]


class DockerBuilder:
    """Builds and pushes Docker images."""

    def __init__(self, docker_hub_username: Optional[str] = None):
        self.docker_hub_username = docker_hub_username or os.getenv("DOCKER_HUB_USERNAME")

    def build(self, source_path: str, image_tag: str) -> str:
        """Build Docker image with buildx. Hard-coded --platform linux/amd64."""
        source_path = Path(source_path).resolve()
        if not source_path.exists():
            raise DockerBuildError(f"Source path does not exist: {source_path}")

        cmd = [
            "docker",
            "buildx",
            "build",
            "--platform",
            "linux/amd64",
            "-t",
            image_tag,
            str(source_path),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            raise DockerBuildError(f"Build failed: {e.stderr}")

        return image_tag

    def push(self, image_tag: str) -> None:
        """Push image to registry. Lazy auth check: only error on push failure."""
        cmd = ["docker", "push", image_tag]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            if "unauthorized" in e.stderr.lower():
                raise DockerAuthError(
                    f"Docker registry authentication failed. Run `docker login` then retry."
                )
            raise DockerBuildError(f"Push failed: {e.stderr}")

    def analyze(self, source_path: str) -> AnalysisResult:
        """Analyze source code for language/framework and Dockerfile presence."""
        source_path = Path(source_path)
        if not source_path.exists():
            return AnalysisResult(
                has_dockerfile=False,
                language=None,
                framework=None,
                suggested_dockerfile=None,
            )

        has_dockerfile = (source_path / "Dockerfile").exists()
        if has_dockerfile:
            return AnalysisResult(
                has_dockerfile=True,
                language=None,
                framework=None,
                suggested_dockerfile=None,
            )

        language = None
        framework = None
        suggested_dockerfile = None

        # Check package.json (Node.js)
        package_json = source_path / "package.json"
        if package_json.exists():
            try:
                with open(package_json) as f:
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
        if not language and (source_path / "requirements.txt").exists():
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

        if not language and (source_path / "pyproject.toml").exists():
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

        # Generate suggested Dockerfile if language detected but no Dockerfile
        if language and not has_dockerfile:
            suggested_dockerfile = self._scaffold_dockerfile(language, framework)

        return AnalysisResult(
            has_dockerfile=has_dockerfile,
            language=language,
            framework=framework,
            suggested_dockerfile=suggested_dockerfile,
        )

    @staticmethod
    def _scaffold_dockerfile(language: str, framework: Optional[str]) -> str:
        """Generate basic Dockerfile scaffold."""
        if language == "node":
            return """FROM node:24-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev
COPY . .
EXPOSE 8000
CMD ["npm", "start"]
"""
        elif language == "python":
            return """FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["python", "main.py"]
"""
        elif language == "go":
            return """FROM golang:1.23-alpine AS builder
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN go build -o app

FROM alpine:latest
WORKDIR /app
COPY --from=builder /app/app .
EXPOSE 8000
CMD ["./app"]
"""
        elif language == "rust":
            return """FROM rust:latest AS builder
WORKDIR /app
COPY . .
RUN cargo build --release

FROM debian:bookworm-slim
WORKDIR /app
COPY --from=builder /app/target/release/app .
EXPOSE 8000
CMD ["./app"]
"""
        return ""
