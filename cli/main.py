"""
Platform CLI — command-line interface for teams.

Usage:
    platform login --user john --team payments
    platform create cluster --team payments --env production --size medium --region us-east-1
    platform create database --team orders --env development --size small
    platform list --team payments
    platform get <resource-id>
    platform approve <resource-id>
    platform provision <resource-id>
    platform delete <resource-id>
    platform compliance <resource-id>
"""

from __future__ import annotations

import json
import sys

import click

from cli.client import PlatformClient

# Shared options
pass_client = click.make_pass_decorator(PlatformClient, ensure=True)


def _format_json(data: dict) -> str:
    """Pretty-print JSON output."""
    return json.dumps(data, indent=2, default=str)


def _print_resource_table(resources: list[dict]) -> None:
    """Print resources as a formatted table."""
    if not resources:
        click.echo("No resources found.")
        return

    # Header
    click.echo(f"{'ID':<20} {'Kind':<20} {'Team':<12} {'Env':<12} {'Status':<15} {'Region':<12}")
    click.echo("-" * 91)

    for r in resources:
        click.echo(
            f"{r['id']:<20} {r['kind']:<20} {r['team']:<12} {r['environment']:<12} {r['status']:<15} {r['region']:<12}"
        )


@click.group()
@click.option("--api-url", default="http://localhost:8000", envvar="PLATFORM_API_URL", help="Platform API URL")
@click.pass_context
def cli(ctx: click.Context, api_url: str) -> None:
    """Platform CLI — provision and manage Well-Architected infrastructure."""
    ctx.ensure_object(dict)
    ctx.obj = PlatformClient(base_url=api_url)


# --- Login ---


@cli.command()
@click.option("--user", "-u", required=True, help="Your username")
@click.option("--team", "-t", required=True, help="Your team name")
@click.option("--role", "-r", multiple=True, default=["user"], help="Roles (repeatable)")
@click.pass_obj
def login(client: PlatformClient, user: str, team: str, role: tuple[str, ...]) -> None:
    """Authenticate and store your access token."""
    try:
        client.login(user=user, team=team, roles=list(role))
        click.echo(f"✓ Logged in as {user} (team: {team}, roles: {list(role)})")
        click.echo("  Token stored at ~/.platform/token")
    except Exception as e:
        click.echo(f"✗ Login failed: {e}", err=True)
        sys.exit(1)


# --- Create ---


@cli.group()
def create() -> None:
    """Create a new resource."""


@create.command("cluster")
@click.option("--team", "-t", required=True, help="Team name")
@click.option("--env", "-e", required=True, type=click.Choice(["production", "staging", "development"]))
@click.option("--size", "-s", default="medium", type=click.Choice(["small", "medium", "large", "xlarge"]))
@click.option("--region", "-r", default="us-east-1", help="AWS region")
@click.option("--k8s-version", default="1.29", help="Kubernetes version")
@click.option("--cost-center", help="Cost center (required for production)")
@click.pass_obj
def create_cluster(
    client: PlatformClient,
    team: str,
    env: str,
    size: str,
    region: str,
    k8s_version: str,
    cost_center: str | None,
) -> None:
    """Create a Kubernetes cluster."""
    payload = {
        "kind": "KubernetesCluster",
        "team": team,
        "environment": env,
        "region": region,
        "size": size,
        "spec": {"kubernetes_version": k8s_version},
        "metadata": {},
    }
    if cost_center:
        payload["metadata"]["cost_center"] = cost_center
    if env != "production":
        payload["metadata"]["ttl_hours"] = 72

    try:
        result = client.create_resource(payload)
        click.echo(f"✓ Cluster created: {result['id']}")
        click.echo(f"  Status: {result['status']}")
        click.echo(f"  Team: {result['team']} | Env: {result['environment']} | Region: {result['region']}")
        if result["status"] == "validated":
            click.echo(f"  ⚠ Requires manual approval. Run: platform approve {result['id']}")
        elif result["status"] == "approved":
            click.echo(f"  → Ready to provision. Run: platform provision {result['id']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


@create.command("database")
@click.option("--team", "-t", required=True, help="Team name")
@click.option("--env", "-e", required=True, type=click.Choice(["production", "staging", "development"]))
@click.option("--size", "-s", default="medium", type=click.Choice(["small", "medium", "large", "xlarge"]))
@click.option("--region", "-r", default="us-east-1", help="AWS region")
@click.option("--engine", default="postgresql", type=click.Choice(["postgresql", "mysql", "aurora-postgresql"]))
@click.option("--version", "engine_version", default="15", help="Engine version")
@click.option("--cost-center", help="Cost center (required for production)")
@click.pass_obj
def create_database(
    client: PlatformClient,
    team: str,
    env: str,
    size: str,
    region: str,
    engine: str,
    engine_version: str,
    cost_center: str | None,
) -> None:
    """Create a database (RDS/Aurora)."""
    payload = {
        "kind": "Database",
        "team": team,
        "environment": env,
        "region": region,
        "size": size,
        "spec": {"engine": engine, "version": engine_version},
        "metadata": {},
    }
    if cost_center:
        payload["metadata"]["cost_center"] = cost_center
    if env != "production":
        payload["metadata"]["ttl_hours"] = 72

    try:
        result = client.create_resource(payload)
        click.echo(f"✓ Database created: {result['id']}")
        click.echo(f"  Status: {result['status']}")
        click.echo(f"  Engine: {engine} {engine_version} | Size: {size}")
        if result["status"] == "approved":
            click.echo(f"  → Ready to provision. Run: platform provision {result['id']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


@create.command("network")
@click.option("--team", "-t", required=True, help="Team name")
@click.option("--env", "-e", required=True, type=click.Choice(["production", "staging", "development"]))
@click.option("--size", "-s", default="medium", type=click.Choice(["small", "medium", "large", "xlarge"]))
@click.option("--region", "-r", default="us-east-1", help="AWS region")
@click.option("--cidr", default="10.0.0.0/16", help="VPC CIDR block")
@click.option("--cost-center", help="Cost center (required for production)")
@click.pass_obj
def create_network(
    client: PlatformClient,
    team: str,
    env: str,
    size: str,
    region: str,
    cidr: str,
    cost_center: str | None,
) -> None:
    """Create a VPC network."""
    payload = {
        "kind": "Network",
        "team": team,
        "environment": env,
        "region": region,
        "size": size,
        "spec": {"cidr_block": cidr},
        "metadata": {},
    }
    if cost_center:
        payload["metadata"]["cost_center"] = cost_center
    if env != "production":
        payload["metadata"]["ttl_hours"] = 168  # 7 days for networks

    try:
        result = client.create_resource(payload)
        click.echo(f"✓ Network created: {result['id']}")
        click.echo(f"  Status: {result['status']}")
        click.echo(f"  CIDR: {cidr} | Region: {region}")
        if result["status"] == "approved":
            click.echo(f"  → Ready to provision. Run: platform provision {result['id']}")
        elif result["status"] == "validated":
            click.echo(f"  ⚠ Requires approval. Run: platform approve {result['id']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


@create.command("storage")
@click.option("--team", "-t", required=True, help="Team name")
@click.option("--env", "-e", required=True, type=click.Choice(["production", "staging", "development"]))
@click.option("--size", "-s", default="medium", type=click.Choice(["small", "medium", "large", "xlarge"]))
@click.option("--region", "-r", default="us-east-1", help="AWS region")
@click.option("--versioning/--no-versioning", default=True, help="Enable versioning")
@click.option("--cost-center", help="Cost center (required for production)")
@click.pass_obj
def create_storage(
    client: PlatformClient,
    team: str,
    env: str,
    size: str,
    region: str,
    versioning: bool,
    cost_center: str | None,
) -> None:
    """Create an S3 storage bucket."""
    payload = {
        "kind": "Storage",
        "team": team,
        "environment": env,
        "region": region,
        "size": size,
        "spec": {"versioning_enabled": versioning},
        "metadata": {},
    }
    if cost_center:
        payload["metadata"]["cost_center"] = cost_center
    if env != "production":
        payload["metadata"]["ttl_hours"] = 168

    try:
        result = client.create_resource(payload)
        click.echo(f"✓ Storage created: {result['id']}")
        click.echo(f"  Status: {result['status']}")
        click.echo(f"  Versioning: {'enabled' if versioning else 'disabled'}")
        if result["status"] == "approved":
            click.echo(f"  → Ready to provision. Run: platform provision {result['id']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- List ---


@cli.command("list")
@click.option("--team", "-t", help="Filter by team")
@click.option("--env", "-e", help="Filter by environment")
@click.option("--status", "-s", help="Filter by status")
@click.option("--kind", "-k", help="Filter by kind")
@click.option("--json-output", "-j", is_flag=True, help="Output as JSON")
@click.pass_obj
def list_resources(
    client: PlatformClient,
    team: str | None,
    env: str | None,
    status: str | None,
    kind: str | None,
    json_output: bool,
) -> None:
    """List resources."""
    try:
        result = client.list_resources(team=team, environment=env, status=status, kind=kind)
        if json_output:
            click.echo(_format_json(result))
        else:
            click.echo(f"Total: {result['total']} resources\n")
            _print_resource_table(result["items"])
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- Get ---


@cli.command("get")
@click.argument("resource_id")
@click.option("--json-output", "-j", is_flag=True, help="Output as JSON")
@click.pass_obj
def get_resource(client: PlatformClient, resource_id: str, json_output: bool) -> None:
    """Get details of a resource."""
    try:
        result = client.get_resource(resource_id)
        if json_output:
            click.echo(_format_json(result))
        else:
            click.echo(f"Resource: {result['id']}")
            click.echo(f"  Kind:        {result['kind']}")
            click.echo(f"  Team:        {result['team']}")
            click.echo(f"  Environment: {result['environment']}")
            click.echo(f"  Region:      {result['region']}")
            click.echo(f"  Size:        {result['size']}")
            click.echo(f"  Status:      {result['status']}")
            click.echo(f"  Created:     {result['created_at']}")
            if result.get("ready_at"):
                click.echo(f"  Ready:       {result['ready_at']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- Approve ---


@cli.command("approve")
@click.argument("resource_id")
@click.pass_obj
def approve(client: PlatformClient, resource_id: str) -> None:
    """Approve a resource that requires manual approval."""
    try:
        result = client.approve_resource(resource_id)
        click.echo(f"✓ Resource {resource_id} approved")
        click.echo(f"  Status: {result['status']}")
        click.echo(f"  → Run: platform provision {resource_id}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- Provision ---


@cli.command("provision")
@click.argument("resource_id")
@click.pass_obj
def provision(client: PlatformClient, resource_id: str) -> None:
    """Start provisioning an approved resource."""
    try:
        click.echo(f"Provisioning {resource_id}...")
        result = client.provision_resource(resource_id)
        click.echo(f"✓ Resource {resource_id} is now {result['status']}")
        click.echo(f"  {result.get('message', '')}")

        # Show bootstrap results
        bootstrap = result.get("bootstrap_results", [])
        if bootstrap:
            click.echo(f"\n  Bootstrap steps ({len(bootstrap)}):")
            for step in bootstrap:
                icon = "✓" if step.get("success") else "✗"
                click.echo(f"    {icon} {step.get('step', 'unknown')}: {step.get('message', '')}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- Delete ---


@cli.command("delete")
@click.argument("resource_id")
@click.confirmation_option(prompt="Are you sure you want to decommission this resource?")
@click.pass_obj
def delete(client: PlatformClient, resource_id: str) -> None:
    """Decommission a resource (requires confirmation)."""
    try:
        result = client.delete_resource(resource_id)
        click.echo(f"✓ Resource {resource_id} decommissioned")
        click.echo(f"  Status: {result['status']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- Compliance ---


@cli.command("compliance")
@click.argument("resource_id")
@click.option("--json-output", "-j", is_flag=True, help="Output as JSON")
@click.pass_obj
def compliance(client: PlatformClient, resource_id: str, json_output: bool) -> None:
    """Check Well-Architected compliance for a resource."""
    try:
        result = client.get_compliance(resource_id)
        if json_output:
            click.echo(_format_json(result))
        else:
            click.echo(f"Compliance: {result['resource_id']}")
            click.echo(f"  Overall: {result['overall_status']}")
            click.echo(f"  Scanned: {result['last_scanned_at']}\n")
            click.echo(f"  {'Pillar':<25} {'Status':<12} {'Passed':<10}")
            click.echo(f"  {'-' * 47}")
            for pillar, info in result["pillars"].items():
                status_icon = "✓" if info["status"] == "compliant" else "⚠"
                click.echo(
                    f"  {status_icon} {pillar:<23} {info['status']:<12} {info['checks_passed']}/{info['checks_total']}"
                )
                # Show findings if any
                for finding in info.get("findings", []):
                    click.echo(f"      └─ {finding['message']}")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


# --- Events ---


@cli.command("events")
@click.argument("resource_id")
@click.pass_obj
def events(client: PlatformClient, resource_id: str) -> None:
    """Show event history for a resource."""
    try:
        result = client.get_events(resource_id)
        click.echo(f"Events for {resource_id} ({result['total']} total):\n")
        for event in result["events"]:
            click.echo(f"  [{event['timestamp']}] {event['type']} (by {event['actor']})")
    except Exception as e:
        click.echo(f"✗ Failed: {e}", err=True)
        sys.exit(1)


def main() -> None:
    """Entry point for the CLI."""
    cli()


if __name__ == "__main__":
    main()
