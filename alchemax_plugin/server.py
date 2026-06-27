"""MCP server: alchemax-plugin tools."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

import boto3
import httpx
from mcp.server import Server
from mcp.types import Tool, ToolResultContent

from .workspace import Workspace
from .builder import DockerBuilder, DockerAuthError, DockerBuildError
from .runner import TerraformRunner, TerraformError
from .tfstate import write_tfvars, read_tfvars
from .analyzer import SourceAnalyzer
from .metadata import load_metadata, parse_metadata, ProjectMetadata

app = Server("alchemax-plugin")

# Registered tools
tools = {}


def register_tool(name: str, description: str, input_schema: dict) -> callable:
    """Decorator to register MCP tools."""
    def decorator(func: callable) -> callable:
        tools[name] = {
            "name": name,
            "description": description,
            "inputSchema": input_schema,
        }
        return func
    return decorator


@register_tool(
    "setup",
    "Initialize workspace. Creates ~/.alp/<workspace>/terraform/, runs terraform init.",
    {
        "type": "object",
        "properties": {
            "workspace": {
                "type": "string",
                "description": "Workspace name (e.g., 'prod', 'staging')",
            },
            "region": {
                "type": "string",
                "description": "AWS region (default: us-east-1)",
                "default": "us-east-1",
            },
        },
        "required": ["workspace"],
    },
)
def setup(workspace: str, region: str = "us-east-1") -> dict[str, Any]:
    """Initialize workspace."""
    try:
        ws = Workspace(workspace, region)
        ws.init()
        
        # Copy Terraform files from package to workspace
        import importlib.resources
        import shutil
        
        tf_src = Path(__file__).parent / "terraform"
        tf_dst = ws.terraform_dir
        
        # Copy .tf files and templates
        for pattern in ["*.tf", "*.tpl", "init.sh"]:
            for src_file in tf_src.glob(pattern):
                shutil.copy2(src_file, tf_dst / src_file.name)
        
        # Initialize Terraform
        runner = TerraformRunner(tf_dst)
        runner.init()
        
        return {
            "success": True,
            "workspace": workspace,
            "region": region,
            "terraform_dir": str(tf_dst),
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@register_tool(
    "list_workspaces",
    "List all alchemax-plugin workspaces with live AWS instance data.",
    {
        "type": "object",
        "properties": {},
        "required": [],
    },
)
def list_workspaces() -> dict[str, Any]:
    """List workspaces with live AWS EC2 data."""
    try:
        base_dir = Path.home() / ".alp"
        if not base_dir.exists():
            return {
                "success": True,
                "workspaces": [],
            }

        workspaces = []
        ws_by_region = {}  # group by region for batch queries

        # First pass: collect local workspace state
        for ws_dir in sorted(base_dir.iterdir()):
            if not ws_dir.is_dir():
                continue

            ws_name = ws_dir.name
            apps_file = ws_dir / "apps.json"
            if not apps_file.exists():
                continue

            try:
                ws = Workspace(ws_name)
                apps = ws.load_apps()
                tf_dir = ws_dir / "terraform"
                instance_id = None

                if tf_dir.exists():
                    try:
                        runner = TerraformRunner(tf_dir)
                        outputs = runner.output()
                        instance_id = outputs.get("ec2_instance_id")
                    except Exception:
                        pass

                # Group by region for batch EC2 queries
                if ws.region not in ws_by_region:
                    ws_by_region[ws.region] = []

                ws_by_region[ws.region].append({
                    "name": ws_name,
                    "region": ws.region,
                    "app_count": len(apps),
                    "apps": [app["name"] for app in apps],
                    "instance_id": instance_id,
                })
            except Exception as e:
                workspaces.append({
                    "name": ws_name,
                    "error": str(e),
                })

        # Second pass: batch query AWS EC2 for each region
        for region, ws_list in ws_by_region.items():
            try:
                ec2 = boto3.client("ec2", region_name=region)
                instance_ids = [ws["instance_id"] for ws in ws_list if ws["instance_id"]]

                if instance_ids:
                    response = ec2.describe_instances(InstanceIds=instance_ids)
                    instances_by_id = {}
                    for reservation in response["Reservations"]:
                        for instance in reservation["Instances"]:
                            instances_by_id[instance["InstanceId"]] = instance

                    for ws in ws_list:
                        instance = instances_by_id.get(ws["instance_id"])
                        if instance:
                            ws["state"] = instance["State"]["Name"]
                            ws["public_ip"] = instance.get("PublicIpAddress")
                            ws["launch_time"] = str(instance.get("LaunchTime", ""))
                        else:
                            ws["state"] = "not-found"
                            ws["public_ip"] = None
                else:
                    for ws in ws_list:
                        ws["state"] = "no-instance"
                        ws["public_ip"] = None

                workspaces.extend(ws_list)
            except Exception as e:
                for ws in ws_list:
                    ws["error"] = str(e)
                workspaces.extend(ws_list)

        return {
            "success": True,
            "workspaces": workspaces,
            "count": len(workspaces),
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@register_tool(
    "get_project_info",
    "Read project metadata from alchemax.json and return app config.",
    {
        "type": "object",
        "properties": {
            "project_path": {
                "type": "string",
                "description": "Path to project root",
            },
        },
        "required": ["project_path"],
    },
)
def get_project_info(project_path: str) -> dict[str, Any]:
    """Get project metadata."""
    try:
        metadata = load_metadata(Path(project_path))
        if not metadata:
            return {
                "success": False,
                "error": "No alchemax.json found",
                "path": project_path,
            }

        return {
            "success": True,
            "name": metadata.name,
            "workspace": {
                "region": metadata.workspace.region,
                "instance_type": metadata.workspace.instance_type,
                "ebs_volume_size": metadata.workspace.ebs_volume_size,
            },
            "apps": [
                {
                    "id": app.id,
                    "port": app.port,
                    "path": app.path,
                    "dockerfile": app.dockerfile,
                    "tag": app.tag,
                    "health_check": app.health_check,
                    "has_secrets": len(app.secrets) > 0,
                    "depends_on": app.depends_on,
                }
                for app in metadata.apps
            ],
            "deployment_order": metadata.deployment_order(),
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@register_tool(
    "deploy_all",
    "Deploy all apps from alchemax.json in dependency order.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "project_path": {"type": "string"},
            "docker_hub_user": {"type": "string", "description": "Docker Hub username (override env var)"},
        },
        "required": ["workspace", "project_path"],
    },
)
def deploy_all(
    workspace: str,
    project_path: str,
    docker_hub_user: Optional[str] = None,
) -> dict[str, Any]:
    """Deploy all apps in dependency order."""
    try:
        metadata = load_metadata(Path(project_path))
        if not metadata:
            return {
                "success": False,
                "error": "No alchemax.json found",
            }

        errors = metadata.validate()
        if errors:
            return {
                "success": False,
                "error": "Invalid metadata: " + "; ".join(errors),
            }

        ws = Workspace(workspace, metadata.workspace.region)
        ws.init()

        docker_hub_user = docker_hub_user or __import__("os").getenv("DOCKER_HUB_USERNAME")
        if not docker_hub_user:
            return {
                "success": False,
                "error": "Set DOCKER_HUB_USERNAME env var or pass docker_hub_user",
            }

        builder = DockerBuilder(docker_hub_user)
        deployment_order = metadata.deployment_order()
        results = []

        for app_id in deployment_order:
            app = next(a for a in metadata.apps if a.id == app_id)
            app_path = Path(project_path) / app.path
            image_tag = f"{docker_hub_user}/{app.id}:{app.tag}"

            try:
                # Build and push
                builder.build(str(app_path), image_tag)
                builder.push(image_tag)

                # Deploy
                ws.add_app(
                    name=app.id,
                    image=image_tag,
                    port=app.port,
                    env={**metadata.workspace.env, **app.env},
                )

                results.append({
                    "app_id": app.id,
                    "status": "deployed",
                    "image": image_tag,
                })
            except (DockerBuildError, DockerAuthError) as e:
                # Stop on first failure
                results.append({
                    "app_id": app.id,
                    "status": "failed",
                    "error": str(e),
                })
                return {
                    "success": False,
                    "deployments": results,
                    "error": f"Failed deploying {app.id}: {e}",
                }

        # Apply terraform with all apps
        write_tfvars(ws.terraform_dir, ws.load_apps(), ws.region)
        runner = TerraformRunner(ws.terraform_dir)
        outputs = runner.apply(auto_approve=True)

        return {
            "success": True,
            "workspace": workspace,
            "deployments": results,
            "instance_id": outputs.get("ec2_instance_id"),
            "public_ip": outputs.get("ec2_public_ip"),
            "app_urls": outputs.get("app_urls", {}),
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@register_tool(
    "deploy_app",
    "Deploy Docker image to workspace.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "name": {"type": "string", "description": "App name"},
            "image": {"type": "string", "description": "Docker image URI"},
            "port": {"type": "integer", "description": "Container port"},
            "env": {"type": "object", "description": "Environment variables"},
        },
        "required": ["workspace", "name", "image", "port"],
    },
)
def deploy_app(
    workspace: str,
    name: str,
    image: str,
    port: int,
    env: Optional[dict] = None,
) -> dict[str, Any]:
    """Deploy app."""
    try:
        ws = Workspace(workspace)
        ws.add_app(name, image, port, env or {})
        write_tfvars(ws.terraform_dir, ws.load_apps(), ws.region)
        
        runner = TerraformRunner(ws.terraform_dir)
        outputs = runner.apply(auto_approve=True)
        
        app_urls = outputs.get("app_urls", {})
        app_url = app_urls.get(name, f"http://{outputs.get('ec2_public_ip')}/{name}/")
        
        return {
            "success": True,
            "app": name,
            "url": app_url,
            "instance_id": outputs.get("ec2_instance_id"),
        }
    except TerraformError as e:
        return {"success": False, "error": f"Terraform failed: {e}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "deploy_from_source",
    "Build Docker image from source and deploy.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "name": {"type": "string"},
            "source_path": {"type": "string", "description": "Path to source code"},
            "port": {"type": "integer", "default": 8000},
            "env": {"type": "object"},
        },
        "required": ["workspace", "name", "source_path"],
    },
)
def deploy_from_source(
    workspace: str,
    name: str,
    source_path: str,
    port: int = 8000,
    env: Optional[dict] = None,
) -> dict[str, Any]:
    """Build and deploy from source."""
    try:
        source_path = Path(source_path).resolve()
        
        # Analyze source
        analysis = SourceAnalyzer.analyze(source_path)
        
        if not analysis["has_dockerfile"] and not analysis["language"]:
            return {
                "success": False,
                "error": "No Dockerfile found and unable to detect language. Provide a Dockerfile.",
            }
        
        # Build and push
        docker_hub_user = __import__("os").getenv("DOCKER_HUB_USERNAME")
        if not docker_hub_user:
            return {"success": False, "error": "Set DOCKER_HUB_USERNAME env var"}
        
        image_tag = f"{docker_hub_user}/{name}:latest"
        builder = DockerBuilder(docker_hub_user)
        
        try:
            builder.build(source_path, image_tag)
            builder.push(image_tag)
        except DockerAuthError as e:
            return {"success": False, "error": str(e)}
        except DockerBuildError as e:
            return {"success": False, "error": f"Build failed: {e}"}
        
        # Deploy
        return deploy_app(workspace, name, image_tag, port, env)
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "get_status",
    "Check workspace EC2 instance status.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
        },
        "required": ["workspace"],
    },
)
def get_status(workspace: str) -> dict[str, Any]:
    """Get workspace status."""
    try:
        ws = Workspace(workspace)
        runner = TerraformRunner(ws.terraform_dir)
        outputs = runner.output()
        
        instance_id = outputs.get("ec2_instance_id")
        if not instance_id:
            return {"success": False, "error": "Instance not found in Terraform outputs"}
        
        ec2 = boto3.client("ec2", region_name=ws.region)
        response = ec2.describe_instances(InstanceIds=[instance_id])
        instance = response["Reservations"][0]["Instances"][0]
        
        state = instance["State"]["Name"]
        public_ip = instance.get("PublicIpAddress")
        apps = ws.load_apps()
        
        return {
            "success": True,
            "instance_id": instance_id,
            "state": state,
            "public_ip": public_ip,
            "app_count": len(apps),
            "instance": instance,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "get_logs",
    "Fetch container logs via SSM.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "app_name": {"type": "string"},
            "lines": {"type": "integer", "default": 100},
        },
        "required": ["workspace", "app_name"],
    },
)
def get_logs(workspace: str, app_name: str, lines: int = 100) -> dict[str, Any]:
    """Get app logs."""
    try:
        ws = Workspace(workspace)
        runner = TerraformRunner(ws.terraform_dir)
        outputs = runner.output()
        
        instance_id = outputs.get("ec2_instance_id")
        if not instance_id:
            return {"success": False, "error": "Instance not found"}
        
        ssm = boto3.client("ssm", region_name=ws.region)
        command = f"docker logs --tail {lines} {app_name}"
        
        response = ssm.send_command(
            InstanceIds=[instance_id],
            DocumentName="AWS-RunShellScript",
            Parameters={"command": [command]},
        )
        
        command_id = response["Command"]["CommandId"]
        
        # Poll for output (simple polling)
        import time
        for _ in range(10):
            inv = ssm.get_command_invocation(CommandId=command_id, InstanceId=instance_id)
            if inv["Status"] in ["Success", "Failed"]:
                return {
                    "success": inv["Status"] == "Success",
                    "logs": inv.get("StandardOutputContent", ""),
                    "error": inv.get("StandardErrorContent", ""),
                }
            time.sleep(1)
        
        return {"success": False, "error": "Timeout waiting for logs"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "list_apps",
    "List deployed apps in workspace.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
        },
        "required": ["workspace"],
    },
)
def list_apps(workspace: str) -> dict[str, Any]:
    """List apps."""
    try:
        ws = Workspace(workspace)
        apps = ws.load_apps()
        outputs = TerraformRunner(ws.terraform_dir).output()
        
        return {
            "success": True,
            "apps": apps,
            "public_ip": outputs.get("ec2_public_ip"),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "remove_app",
    "Remove app from workspace.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "name": {"type": "string"},
        },
        "required": ["workspace", "name"],
    },
)
def remove_app(workspace: str, name: str) -> dict[str, Any]:
    """Remove app."""
    try:
        ws = Workspace(workspace)
        ws.remove_app(name)
        write_tfvars(ws.terraform_dir, ws.load_apps(), ws.region)
        
        runner = TerraformRunner(ws.terraform_dir)
        runner.apply(auto_approve=True)
        
        return {"success": True, "app": name}
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "destroy",
    "Destroy all workspace infrastructure. EBS volume has prevent_destroy.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
        },
        "required": ["workspace"],
    },
)
def destroy(workspace: str) -> dict[str, Any]:
    """Destroy workspace."""
    try:
        ws = Workspace(workspace)
        runner = TerraformRunner(ws.terraform_dir)
        runner.destroy(auto_approve=True)
        
        return {"success": True, "workspace": workspace}
    except TerraformError as e:
        if "prevent_destroy" in str(e):
            return {
                "success": False,
                "error": "EBS volume has prevent_destroy. To delete, run 'terraform state rm aws_ebs_volume.data' then retry.",
            }
        return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    "configure_domain",
    "Point custom domain at workspace EC2 instance.",
    {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "domain": {"type": "string"},
        },
        "required": ["workspace", "domain"],
    },
)
def configure_domain(workspace: str, domain: str) -> dict[str, Any]:
    """Configure domain (Route 53 + certbot)."""
    try:
        ws = Workspace(workspace)
        runner = TerraformRunner(ws.terraform_dir)
        outputs = runner.output()
        
        public_ip = outputs.get("ec2_public_ip")
        instance_id = outputs.get("ec2_instance_id")
        
        if not public_ip:
            return {"success": False, "error": "Instance public IP not found"}
        
        # Create Route 53 record
        route53 = boto3.client("route53", region_name=ws.region)
        
        # This is best-effort; actual implementation would require finding the hosted zone
        # For now, return instructions
        return {
            "success": True,
            "domain": domain,
            "public_ip": public_ip,
            "message": f"Manually create Route 53 A record: {domain} -> {public_ip}. Then SSH to instance and run: certbot certonly --standalone -d {domain}",
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.list_tools()
async def list_tools() -> list[Tool]:
    """List available tools."""
    return [
        Tool(
            name=tool["name"],
            description=tool["description"],
            inputSchema=tool["inputSchema"],
        )
        for tool in tools.values()
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[ToolResultContent]:
    """Call a tool."""
    if name not in tools:
        return [ToolResultContent(type="text", text=f"Tool {name} not found")]

    func = globals()[name]
    result = func(**arguments)

    return [ToolResultContent(type="text", text=json.dumps(result, indent=2))]


def main():
    """Run MCP server."""
    import anyio
    anyio.run(app.run, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
