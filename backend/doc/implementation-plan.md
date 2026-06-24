# CredHunter Implementation Plan

## Goal

CredHunter will detect hardcoded secrets in Python repositories and pull requests by combining GitLeaks candidate detection with a staged LLM review pipeline. GitLeaks will provide fast pattern-based findings, while the LLM stages will use source-code context to decide whether each finding is a real secret, rank its risk, explain the danger, recommend remediation, and produce a CI decision.

Target flow:

```text
GitHub Repository / PR
          |
          v
GitLeaks Detection
          |
          v
LLM Classifier
          |
          v
LLM Ranker
          |
          v
LLM Explainer
          |
          v
LLM Remediation
          |
          v
Decision
(Block / Warn / Pass)
```

## Planned Output Schema

Each final finding should be emitted as JSON with the following shape:

```json
{
  "file": "config.py",
  "line": 12,
  "secret_type": "OpenAI API Key",
  "is_secret": true,
  "confidence": 0.97,
  "severity": "Critical",
  "explanation": "A real OpenAI API key appears to be hardcoded in source code.",
  "remediation": "Move the key to environment variables and rotate the exposed credential.",
  "decision": "BLOCK"
}
```

Supported decisions:

- `BLOCK`: high-confidence real secret, usually `Critical` or `High`.
- `WARN`: possible secret, low-confidence real secret, or lower-severity exposure.
- `PASS`: placeholder, fake value, test fixture, documentation example, or benign value.

## GitHub Workflow Requirement

CredHunter must support GitHub-based workflows as a first-class product requirement. The tool should work for:

- Full repository scans on GitHub-hosted repositories.
- Pull request scans that focus on changed files or changed lines.
- GitHub Actions execution with a clear pass/fail exit code.
- GitHub PR feedback through report artifacts, optional PR comments, and optional workflow annotations.
- Local reproduction of a GitHub scan so developers can fix findings before pushing.

GitHub workflow modes:

```text
Repository mode:
  Scan the checked-out repository and produce a complete report.

Pull request mode:
  Detect the base and head refs from the GitHub Actions event, scan changed files,
  and prioritize findings introduced or touched by the PR.

Diff mode:
  Accept explicit base and head refs for local or CI use:
  credhunter scan --repo . --base-ref origin/main --head-ref HEAD
```

The GitHub integration should not require repository write access for core scanning. Posting PR comments or creating check-run annotations may require `GITHUB_TOKEN` permissions and should be optional.

After the implementation is complete and stable, CredHunter should be published as an installable package. This allows consumer repositories to add a small `.github/workflows/credhunter.yml` file that installs CredHunter directly instead of copying CredHunter source code into every repository.

Distribution target:

- Publish the Python CLI package to PyPI for `pip install credhunter`.
- Optionally publish a Docker/OCI image to GitHub Container Registry (`ghcr.io`) so CredHunter appears in the GitHub repository or organization Packages area.
- Use direct GitHub installation only for early testing before a package release.

Note: GitHub Packages supports registries such as Container registry, npm, RubyGems, Maven, Gradle, and NuGet. It does not provide a PyPI-compatible Python package registry, so Python package distribution should use PyPI while GitHub Packages should be used for the optional container image.

## Phase 1: Project Foundation

Objectives:

- Define the backend package layout.
- Add a CLI entry point for local repository scans.
- Structure CredHunter as an installable Python package from the beginning.
- Add configuration loading from environment variables and optional config files.
- Keep secrets out of logs, reports, and committed files.

Proposed backend layout:

```text
backend/
  pyproject.toml
  README.md
  credhunter/
    __init__.py
    cli.py
    config.py
    gitleaks_runner.py
    context.py
    llm_client.py
    pipeline.py
    decision.py
    github.py
    report.py
    schemas.py
  doc/
    implementation-plan.md
  requirements-dev.txt
  tests/
```

Package entry point:

```toml
[project.scripts]
credhunter = "credhunter.cli:main"
```

Configuration:

```text
OPENAI_API_KEY=<your OpenAI API key>
CREDHUNTER_OPENAI_MODEL=o4-mini
CREDHUNTER_CONTEXT_LINES=8
CREDHUNTER_OUTPUT=credhunter-report.json
CREDHUNTER_FAIL_ON=BLOCK
CREDHUNTER_GITHUB_MODE=auto
GITHUB_TOKEN=<provided by GitHub Actions when PR comments or annotations are enabled>
```

Important security rule: never commit real API keys or generated reports that contain raw secrets. The OpenAI API key should be stored in local environment variables, CI secrets, or a `.env` file excluded by `.gitignore`.

Deliverables:

- Python backend scaffold.
- `pyproject.toml` with package metadata, runtime dependencies, and CLI entry point.
- Development dependency file for tests and formatting.
- `.env.example` with placeholders only.
- Basic CLI command such as `credhunter scan --repo .`.
- GitHub-aware CLI options for `--github-mode`, `--base-ref`, `--head-ref`, `--pr-number`, and `--repo-slug`.

## Phase 2: GitLeaks Candidate Detection

Objectives:

- Use GitLeaks as the first-pass candidate generator.
- Run scans against a local repository path.
- Support PR-focused scans by checking only changed files or changed lines where possible.
- Parse GitLeaks JSON output into internal finding objects.

Implementation notes:

- Use the GitLeaks CLI through a controlled subprocess call.
- Prefer JSON output from GitLeaks.
- Redact raw secret values before logging or storing internal debug output.
- Preserve required metadata: file path, line number, rule id, description, entropy, start line, end line, and matched secret type.

Deliverables:

- `gitleaks_runner.py` for invoking GitLeaks.
- Parser that converts GitLeaks findings into `CandidateFinding` schema objects.
- Unit tests using fixture GitLeaks JSON.

## Phase 3: Source Context Extraction

Objectives:

- Extract surrounding code context for each GitLeaks finding.
- Provide enough context for the LLM to distinguish real credentials from placeholders, examples, and tests.
- Avoid sending unnecessary repository content to the LLM.

Context strategy:

- Include a fixed number of lines before and after the finding.
- Include variable name, assignment pattern, comments, imports, and nearby function or class name when available.
- Include file path and whether the file appears to be a test, fixture, documentation file, config file, or production source file.
- Mask the middle of candidate secret values unless full value is strictly needed for classification.

Deliverables:

- `context.py` for loading source snippets.
- Redaction utility for candidate values.
- Tests for context windows at start, middle, and end of file.

## Phase 4: LLM Client and Prompt Contracts

Objectives:

- Add an OpenAI LLM client using the configured model.
- Enforce structured JSON responses.
- Create separate prompt contracts for classifier, ranker, explainer, and remediation stages.

LLM model:

```text
CREDHUNTER_OPENAI_MODEL=o4-mini
```

Prompting principles:

- Ask the model to reason from code context, file path, variable name, and candidate type.
- Require strict JSON output for every stage.
- Forbid returning raw secret values in explanations.
- Prefer conservative CI outcomes when confidence is high.
- Treat placeholders such as `example`, `test`, `dummy`, `changeme`, `your-api-key`, and obvious fake values as likely non-secrets unless surrounding context suggests otherwise.

Deliverables:

- `llm_client.py` with timeout, retry, and JSON validation.
- Prompt templates for all LLM stages.
- Tests that mock the LLM client and validate schema handling.

## Phase 5: LLM Classifier

Objectives:

- Decide whether each candidate is a real secret.
- Produce a calibrated confidence score.
- Identify the best secret type label.

Classifier output:

```json
{
  "is_secret": true,
  "confidence": 0.97,
  "secret_type": "OpenAI API Key",
  "reason_code": "provider_api_key_in_runtime_config"
}
```

Classification signals:

- Real provider-specific key format.
- Production config path or runtime code path.
- Variable names like `api_key`, `token`, `secret`, `password`, `client_secret`.
- Absence of placeholder language.
- Surrounding code that uses the value to authenticate.

Deliverables:

- Classifier stage in `pipeline.py`.
- Schema validation for classifier responses.
- Tests for real, placeholder, and ambiguous candidates.

## Phase 6: LLM Ranker

Objectives:

- Assign severity based on exploitability and business impact.
- Convert classifier result plus context into `Critical`, `High`, `Medium`, `Low`, or `Info`.

Severity guidelines:

- `Critical`: real cloud/provider token, payment key, production database password, private key, or credential that can directly grant access.
- `High`: real token with likely scoped access or production service credential.
- `Medium`: credential-like value with uncertain scope, lower-confidence real secret, or internal-only exposure.
- `Low`: weak signal, likely harmless but worth cleanup.
- `Info`: non-secret or educational placeholder.

Deliverables:

- Ranker stage.
- Severity mapping and validation.
- Tests for decision boundary cases.

## Phase 7: LLM Explainer

Objectives:

- Generate a plain-English explanation of why the finding matters.
- Avoid exposing or repeating raw secrets.
- Make the explanation useful to a developer reviewing a pull request.

Explanation style:

- One or two sentences.
- Clear risk statement.
- Mention affected provider or credential type when known.
- No raw secret values.

Deliverables:

- Explainer stage.
- Output length guardrails.
- Tests that ensure raw candidate values are not included.

## Phase 8: LLM Remediation

Objectives:

- Suggest a concrete remediation action.
- Tailor remediation to the secret type and severity.
- Include rotation guidance for exposed real secrets.

Remediation examples:

- Move the value to an environment variable.
- Store the value in a secrets manager.
- Remove test credentials from committed files.
- Rotate or revoke the exposed credential.
- Add the generated report to `.gitignore` if it may contain sensitive metadata.

Deliverables:

- Remediation stage.
- Secret-type-specific remediation templates.
- Tests for common providers and generic secrets.

## Phase 9: Decision Engine

Objectives:

- Convert LLM outputs into a final CI decision.
- Support configurable thresholds.
- Produce deterministic behavior even when the LLM response is incomplete.

Default decision rules:

```text
BLOCK when is_secret=true and confidence >= 0.85 and severity is Critical or High
WARN  when is_secret=true and confidence >= 0.60
WARN  when is_secret=false but confidence < 0.70
PASS  when is_secret=false and confidence >= 0.70
```

Failure handling:

- If GitLeaks fails, return a scan error and fail closed in CI unless configured otherwise.
- If the LLM call fails, emit a `WARN` or configurable fallback decision.
- If JSON validation fails, retry once, then use fallback decision.

Deliverables:

- `decision.py`.
- Configurable thresholds.
- Tests for `BLOCK`, `WARN`, and `PASS`.

## Phase 10: Report Generation

Objectives:

- Generate machine-readable JSON reports.
- Optionally generate human-readable Markdown reports for PR comments.
- Provide clear summary counts.

JSON report shape:

```json
{
  "summary": {
    "scanned_repository": ".",
    "candidate_count": 3,
    "block_count": 1,
    "warn_count": 1,
    "pass_count": 1
  },
  "findings": [
    {
      "file": "config.py",
      "line": 12,
      "secret_type": "OpenAI API Key",
      "is_secret": true,
      "confidence": 0.97,
      "severity": "Critical",
      "explanation": "A real OpenAI API key appears to be hardcoded in source code.",
      "remediation": "Move the key to environment variables and rotate the exposed credential.",
      "decision": "BLOCK"
    }
  ]
}
```

Deliverables:

- `report.py`.
- JSON report writer.
- Optional Markdown report writer.
- Tests for report schema.

## Phase 11: GitHub PR and CI Integration

Objectives:

- Make CredHunter easy to run in GitHub Actions.
- Support GitHub repository scans, pull request scans, and explicit base/head diff scans.
- Detect GitHub Actions metadata from environment variables and event payloads.
- Limit PR findings to changed files or changed lines when requested.
- Produce GitHub-friendly feedback through artifacts, annotations, and optional PR comments.
- Return non-zero exit code when the configured decision threshold is reached.

GitHub detection inputs:

- `GITHUB_ACTIONS`
- `GITHUB_EVENT_NAME`
- `GITHUB_EVENT_PATH`
- `GITHUB_REPOSITORY`
- `GITHUB_SHA`
- `GITHUB_BASE_REF`
- `GITHUB_HEAD_REF`
- `GITHUB_TOKEN`

CLI options:

```bash
credhunter scan --repo . --github-mode auto
credhunter scan --repo . --github-mode repository
credhunter scan --repo . --github-mode pull-request
credhunter scan --repo . --base-ref origin/main --head-ref HEAD
```

CI behavior:

- Exit `0` when all findings are `PASS` or below fail threshold.
- Exit `1` when at least one finding reaches `CREDHUNTER_FAIL_ON`.
- Upload JSON report as an artifact.
- Emit GitHub workflow annotations for `BLOCK` and `WARN` findings when enabled.
- Optionally post or update a Markdown summary comment on the pull request.
- Include a summary in the GitHub Actions step output when possible.

PR scan behavior:

- Fetch enough Git history to compare base and head commits.
- Identify changed files with `git diff --name-only <base>...<head>`.
- Prefer findings on changed lines when line-level diff information is available.
- Mark findings outside the PR diff as existing repository risk instead of newly introduced PR risk.
- Avoid posting raw secret values in PR comments, workflow annotations, or artifacts.

GitHub permissions:

```yaml
permissions:
  contents: read
  pull-requests: write
  checks: write
```

`contents: read` is enough for scanning. `pull-requests: write` is only needed for PR comments. `checks: write` is only needed for check-run annotations or richer GitHub Checks output.

Deliverables:

- Example GitHub Actions workflow.
- CLI flags for output path and fail threshold.
- `github.py` for reading GitHub Actions event metadata and resolving PR base/head refs.
- Git diff helper for changed-file and changed-line detection.
- Optional PR comment renderer.
- Optional GitHub annotation output.
- Documentation for GitHub repository and PR setup.

## Phase 12: Package Publishing and Distribution

Objectives:

- Publish CredHunter as an installable Python package after the implementation is complete.
- Allow consumer repositories to install CredHunter in `.github/workflows/credhunter.yml`.
- Support public Python package installation, optional GitHub Container Registry image installation, and direct GitHub installation during early testing.
- Keep package publishing separate from the first implementation milestone until the CLI, tests, and report schema are stable.

Recommended publishing options:

- PyPI package for easiest Python CLI installation with `pip install credhunter`.
- GitHub Container Registry package for a containerized CredHunter runner under the GitHub Packages area.
- Direct GitHub install for early testing before an official package release.

Package readiness checklist:

- `pyproject.toml` defines package metadata, dependencies, and the `credhunter` CLI entry point.
- The CLI works after `pip install .`.
- Unit tests and a sample scan pass in CI.
- Versioning is defined, starting at `0.1.0`.
- Release notes explain supported GitHub workflow modes.
- No secrets, local reports, or test credentials are included in the package.
- If publishing to the GitHub Packages area through GitHub Container Registry, a `Dockerfile` builds a container image that includes Python, CredHunter, Git, and GitLeaks.

Consumer workflow after package release:

```yaml
- name: Install CredHunter
  run: |
    python -m pip install --upgrade pip
    pip install credhunter
```

Consumer workflow before package release:

```yaml
- name: Install CredHunter from GitHub
  run: |
    python -m pip install --upgrade pip
    pip install git+https://github.com/<owner>/<repo>.git
```

Consumer workflow with GitHub Container Registry:

```yaml
- name: Run CredHunter container
  uses: docker://ghcr.io/<owner>/credhunter:0.1.0
  env:
    OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
    CREDHUNTER_OPENAI_MODEL: o4-mini
    CREDHUNTER_GITHUB_MODE: auto
    GITHUB_TOKEN: ${{ github.token }}
  with:
    args: scan --repo /github/workspace --github-mode auto --output credhunter-report.json --fail-on BLOCK
```

Deliverables:

- Package build configuration.
- Package release workflow.
- Optional Dockerfile for publishing a GitHub Container Registry package.
- Installation examples for PyPI, GitHub Container Registry, and direct GitHub installs.
- Documentation update showing `.github/workflows/credhunter.yml` using the published package or container image.

## Phase 13: CredData Benchmark Evaluation

Objectives:

- Use CredData as the benchmark dataset for dissertation evaluation.
- Measure whether CredHunter improves detection quality compared with the GitLeaks-only baseline.
- Compare GitLeaks baseline predictions and CredHunter predictions against CredData ground-truth labels.
- Export evaluation results in formats suitable for dissertation reporting.

Strict boundary:

- CredData must not be part of the runtime secret detection pipeline.
- CredData must not be used as a detection rule source, prompt lookup table, or production classifier input.
- CredData is only for benchmarking, validation, regression testing, and dissertation metrics.
- Runtime scans of GitHub repositories and pull requests must work without CredData.

Dataset location:

```text
backend/dataset/
```

Proposed evaluation layout:

```text
backend/
  credhunter/
    evaluation/
      __init__.py
      creddata_loader.py
      baseline.py
      metrics.py
      reports.py
      runner.py
  dataset/
    creddata/
  evaluation_reports/
```

Evaluation module responsibilities:

1. Load CredData samples and ground-truth labels.
2. Normalize samples into temporary scan targets without changing labels.
3. Run GitLeaks as the baseline detector.
4. Run the full CredHunter pipeline.
5. Compare GitLeaks and CredHunter predictions with CredData ground truth.
6. Calculate benchmark metrics.
7. Generate comparison reports and confusion matrices.

Metrics:

- GitLeaks candidate count.
- LLM confirmed secret count.
- False positive reduction.
- Precision.
- Recall.
- F1 Score.
- False Positive Rate.
- True positives, false positives, true negatives, and false negatives.
- Severity accuracy.
- GitLeaks-only baseline versus CredHunter comparison.

Evaluation CLI:

```bash
credhunter evaluate --dataset backend/dataset --output backend/evaluation_reports
```

Optional flags:

```bash
credhunter evaluate --dataset backend/dataset --output backend/evaluation_reports --sample-limit 100
credhunter evaluate --dataset backend/dataset --output backend/evaluation_reports --no-llm
credhunter evaluate --dataset backend/dataset --output backend/evaluation_reports --format csv --format markdown
```

Report outputs:

```text
backend/evaluation_reports/
  creddata-summary.csv
  creddata-findings.csv
  creddata-confusion-matrix.csv
  creddata-summary.md
  creddata-comparison.md
  creddata-confusion-matrix.md
```

CSV report contents:

- Sample id.
- File path or sample path.
- Ground-truth label.
- GitLeaks prediction.
- CredHunter prediction.
- CredHunter confidence.
- CredHunter severity.
- Final decision.
- True positive, false positive, true negative, or false negative category.

Markdown report contents:

- Dataset summary.
- Metric table for GitLeaks baseline.
- Metric table for CredHunter pipeline.
- Comparison table showing improvement or regression.
- Confusion matrix.
- Notes for dissertation interpretation.

Deliverables:

- CredData loader.
- GitLeaks baseline evaluation runner.
- CredHunter evaluation runner.
- Metrics calculator for precision, recall, F1 Score, and false positive rate.
- Confusion matrix generator.
- CSV and Markdown report exporters.
- Tests using small labeled CredData-style fixtures.

## Consumer Usage Guide

### 1. Install Prerequisites

Install GitLeaks and make sure it is available on `PATH`:

```bash
gitleaks version
```

Install CredHunter locally from the backend source during development:

```bash
cd backend
pip install -e .
```

After CredHunter is released as a package, install it directly:

```bash
pip install credhunter
```

Before the package is released, install it from the repository source during development:

```bash
pip install git+https://github.com/<owner>/<repo>.git
```

### 2. Configure OpenAI and GitHub Secrets

For local development, set the OpenAI API key and model as environment variables:

```bash
export OPENAI_API_KEY="<your OpenAI API key>"
export CREDHUNTER_OPENAI_MODEL="o4-mini"
export CREDHUNTER_FAIL_ON="BLOCK"
```

On Windows PowerShell:

```powershell
$env:OPENAI_API_KEY="<your OpenAI API key>"
$env:CREDHUNTER_OPENAI_MODEL="o4-mini"
$env:CREDHUNTER_FAIL_ON="BLOCK"
```

For GitHub Actions, add the OpenAI key as a repository or organization secret:

```text
Repository Settings
  -> Secrets and variables
  -> Actions
  -> New repository secret
  -> OPENAI_API_KEY
```

CredHunter should use the built-in `GITHUB_TOKEN` for GitHub PR comments, annotations, or check outputs. Do not create a personal access token unless the repository security policy requires it.

Do not paste real API keys into committed files, documentation, issue comments, pull requests, or generated reports. If a real key has already been shared or committed, rotate it before using the tool.

### 3. Scan a Local Repository

From the repository to scan:

```bash
credhunter scan --repo . --github-mode repository --output credhunter-report.json
```

Expected behavior:

- GitLeaks finds candidate secrets.
- CredHunter extracts code context.
- The LLM classifier filters real secrets from placeholders.
- The LLM ranker assigns severity.
- The LLM explainer and remediation stages create developer guidance.
- The decision engine returns `BLOCK`, `WARN`, or `PASS`.

### 4. Scan a GitHub Pull Request Locally

Developers should be able to reproduce a GitHub PR scan before pushing fixes:

```bash
git fetch origin main
credhunter scan --repo . --base-ref origin/main --head-ref HEAD --output credhunter-report.json
```

Local PR mode should:

- Compare the current branch against the base branch.
- Prioritize findings in changed files or changed lines.
- Produce the same JSON report shape used in GitHub Actions.
- Return a non-zero exit code when the configured fail threshold is reached.

### 5. Add CredHunter to GitHub Actions

Create a workflow file such as `.github/workflows/credhunter.yml`:

```yaml
name: CredHunter

on:
  pull_request:
  push:
    branches: [main]

jobs:
  credhunter:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
      checks: write

    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Install GitLeaks
        run: |
          curl -sSfL https://raw.githubusercontent.com/gitleaks/gitleaks/master/install.sh | sh -s -- -b /usr/local/bin

      - name: Install CredHunter
        run: |
          python -m pip install --upgrade pip
          pip install credhunter

      - name: Run CredHunter
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          CREDHUNTER_OPENAI_MODEL: o4-mini
          CREDHUNTER_FAIL_ON: BLOCK
          CREDHUNTER_GITHUB_MODE: auto
          GITHUB_TOKEN: ${{ github.token }}
        run: |
          credhunter scan --repo . --github-mode auto --output credhunter-report.json --fail-on BLOCK

      - name: Upload report
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: credhunter-report
          path: credhunter-report.json
```

Before CredHunter is published as a package, the workflow can install it directly from GitHub:

```yaml
      - name: Install CredHunter from GitHub
        run: |
          python -m pip install --upgrade pip
          pip install git+https://github.com/<owner>/<repo>.git
```

If CredHunter is published as a GitHub Container Registry package, the workflow can run the packaged container image instead of installing the Python package:

```yaml
      - name: Run CredHunter container
        uses: docker://ghcr.io/<owner>/credhunter:0.1.0
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          CREDHUNTER_OPENAI_MODEL: o4-mini
          CREDHUNTER_FAIL_ON: BLOCK
          CREDHUNTER_GITHUB_MODE: auto
          GITHUB_TOKEN: ${{ github.token }}
        with:
          args: scan --repo /github/workspace --github-mode auto --output credhunter-report.json --fail-on BLOCK
```

For private container packages, the workflow may also need `packages: read` permission. Public container packages can be pulled without extra authentication.

GitHub Actions behavior:

- On `pull_request`, CredHunter should detect the PR base and head refs from the GitHub event payload.
- On `push`, CredHunter should scan the checked-out repository.
- `fetch-depth: 0` is required so CredHunter can compare branches and commits reliably.
- `contents: read` is required for checkout and scanning.
- `pull-requests: write` is required only when PR comments are enabled.
- `checks: write` is required only when GitHub check annotations are enabled.
- The workflow should upload `credhunter-report.json` even when findings block the build.

### 6. Choose a GitHub Scan Mode

Use `auto` for most GitHub Actions workflows:

```bash
credhunter scan --repo . --github-mode auto --output credhunter-report.json
```

Use `pull-request` when the workflow should only evaluate PR changes:

```bash
credhunter scan --repo . --github-mode pull-request --output credhunter-report.json
```

Use explicit refs when running outside GitHub Actions or when reproducing a PR scan:

```bash
credhunter scan --repo . --base-ref origin/main --head-ref HEAD --output credhunter-report.json
```

Use `repository` when the team wants a complete baseline scan:

```bash
credhunter scan --repo . --github-mode repository --output credhunter-report.json
```

### 7. Interpret GitHub Results

Example final finding:

```json
{
  "file": "config.py",
  "line": 12,
  "secret_type": "OpenAI API Key",
  "is_secret": true,
  "confidence": 0.97,
  "severity": "Critical",
  "explanation": "A real OpenAI API key appears to be hardcoded in source code.",
  "remediation": "Move the key to environment variables and rotate the exposed credential.",
  "decision": "BLOCK"
}
```

Recommended action by decision:

- `BLOCK`: remove the credential, rotate or revoke it, and rerun CredHunter before merging.
- `WARN`: review the finding manually and clean it up if it is not intentional.
- `PASS`: no action required, but keep placeholders clearly fake.

In GitHub Actions:

- A `BLOCK` decision should fail the workflow when `--fail-on BLOCK` is configured.
- `WARN` findings should appear in the report and optional GitHub annotations without failing the workflow unless the team configures `--fail-on WARN`.
- `PASS` findings should remain in the machine-readable report for auditability but should not block the pull request.

### 8. GitHub PR Reviewer Experience

When PR comments or annotations are enabled, reviewers should see:

- The affected file and line.
- The detected secret type.
- The severity and confidence.
- A short explanation of the risk.
- A remediation step.
- The final decision: `BLOCK`, `WARN`, or `PASS`.

Reviewer-facing messages must never include the raw secret value. CredHunter should redact or omit sensitive values in comments, logs, annotations, and artifacts.

## Acceptance Criteria

- CredHunter can scan a local Python repository.
- GitLeaks findings are converted into internal candidate objects.
- Each candidate passes through classifier, ranker, explainer, remediation, and decision stages.
- Final JSON report matches the planned schema.
- The CLI is usable by a developer with minimal setup.
- CredHunter is structured as an installable Python package with a `credhunter` CLI entry point.
- A released package can be installed in GitHub Actions with `pip install credhunter`.
- Before release, CredHunter can be installed in GitHub Actions from the GitHub repository URL.
- Optional GitHub Container Registry packaging can expose CredHunter under the GitHub Packages area as `ghcr.io/<owner>/credhunter`.
- GitHub Actions can scan repositories and pull requests.
- GitHub Actions can fail pull requests on `BLOCK`.
- Pull request mode can focus on changed files or changed lines.
- CredData is used only for benchmarking and validation, never for runtime secret detection.
- The evaluation module can load CredData samples from `backend/dataset`.
- The evaluation module compares GitLeaks baseline results with CredHunter pipeline results.
- Evaluation reports include precision, recall, F1 Score, false positive rate, and confusion matrices.
- Evaluation results can be exported to CSV and Markdown for dissertation reporting.
- GitHub reports, comments, and annotations never expose raw secret values.
- Raw secrets are not printed in logs or explanations.
- Tests cover parsing, context extraction, LLM response validation, decision rules, and report generation.

## Immediate Security Note

Any real API key shared in chat, committed to a repository, or copied into documentation should be considered exposed. Rotate or revoke that key before using CredHunter with production repositories.
