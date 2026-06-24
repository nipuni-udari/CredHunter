import sys

import click

from credhunter import config


@click.group()
def main():
    """CredHunter - LLM-assisted secret detection in Python repositories."""


@main.command()
@click.option("--repo", default=".", show_default=True, help="Path to the repository to scan.")
@click.option("--github-mode", default=None, help="GitHub scan mode: auto, repository, pull-request.")
@click.option("--base-ref", default=None, help="Base git ref for diff mode (e.g. origin/main).")
@click.option("--head-ref", default=None, help="Head git ref for diff mode (e.g. HEAD).")
@click.option("--pr-number", default=None, help="GitHub pull request number.")
@click.option("--repo-slug", default=None, help="GitHub repository slug (owner/repo).")
@click.option("--output", default=None, help="Output file path for the JSON report.")
@click.option("--fail-on", default=None, type=click.Choice(["BLOCK", "WARN"], case_sensitive=False), help="Exit with code 1 when this decision level is reached.")
def scan(repo, github_mode, base_ref, head_ref, pr_number, repo_slug, output, fail_on):
    """Scan a repository for hardcoded secrets."""
    effective_output = output or config.OUTPUT
    effective_fail_on = (fail_on or config.FAIL_ON).upper()
    effective_github_mode = github_mode or config.GITHUB_MODE

    click.echo(f"Scanning repository : {repo}")
    click.echo(f"GitHub mode         : {effective_github_mode}")
    click.echo(f"Output              : {effective_output}")
    click.echo(f"Fail on             : {effective_fail_on}")

    if not config.OPENAI_API_KEY:
        click.echo("Warning: OPENAI_API_KEY is not set. LLM stages will not work.", err=True)

    click.echo("Pipeline not yet implemented (Phase 1 scaffold only).")
    sys.exit(0)
