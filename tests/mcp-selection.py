#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

_isolated_config = tempfile.TemporaryDirectory(prefix="harr-mcp-selection-config-")
os.environ["HARR_CONFIG_DIR"] = _isolated_config.name

ROOT = Path(__file__).resolve().parents[1]
SELECTOR = ROOT / "common" / "mcp" / "selector.py"
MANAGER = ROOT / "common" / "mcp" / "manager.py"
ASSETS = ROOT / "common" / "mcp" / "assets.py"
CATALOG = ROOT / "common" / "mcp" / "registry.json"
BASE = ROOT / "common" / "leanctx" / "config.base.toml"
POLICY = ROOT / "common" / "policy" / "tool-routing.template.md"
SKILL = ROOT / "common" / "skills" / "harr"


def output(*args: object) -> str:
    return subprocess.run(
        [sys.executable, *map(str, args)],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ).stdout


def run(*args: object) -> None:
    output(*args)


def names(path: Path) -> list[str]:
    return [item["name"] for item in json.loads(path.read_text(encoding="utf-8"))["servers"]]


def check(spec: str, expected: list[str]) -> None:
    with tempfile.TemporaryDirectory() as tmp_raw:
        tmp = Path(tmp_raw)
        selection = tmp / "selection.json"
        effective = tmp / "effective.json"
        run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--spec", spec)
        assert names(effective) == expected, (spec, names(effective))
        saved = json.loads(selection.read_text(encoding="utf-8"))
        assert saved == {"schema": 1, "enabled": expected}

        package = json.loads(output(MANAGER, "--registry", effective, "npm-package-json"))
        dependencies = package["dependencies"]
        assert ("@colbymchenry/codegraph" in dependencies) is True
        assert ("@zereight/mcp-gitlab" in dependencies) == ("gitlab" in expected)

        secret_rows = [json.loads(line) for line in output(MANAGER, "--registry", effective, "secrets").splitlines() if line]
        secret_names = [row["name"] for row in secret_rows]
        assert ("gitlab" in secret_names) == ("gitlab" in expected)
        assert ("grafana" in secret_names) == ("grafana" in expected)
        assert ("kibana" in secret_names) == ("kibana" in expected)
        assert ("jira" in secret_names) == ("jira" in expected)
        assert ("websearch" in secret_names) == ("websearch" in expected)
        assert ("webreader" in secret_names) == ("webreader" in expected)
        assert ("zread" in secret_names) == ("zread" in expected)

        config_dir = tmp / "mcp-config"
        run(MANAGER, "--registry", effective, "install-configs", "--config-dir", config_dir)
        assert (config_dir / "gitlab.env").exists() == ("gitlab" in expected)
        assert (config_dir / "grafana.env").exists() == ("grafana" in expected)
        assert (config_dir / "kibana.env").exists() == ("kibana" in expected)
        assert (config_dir / "jira.env").exists() == ("jira" in expected)

        for platform in ("linux", "windows", "macos"):
            lean = tmp / f"lean-{platform}.toml"
            allow_a = tmp / "codex-skills" / "ein"
            allow_b = tmp / "opencode-skills" / "ein"
            run(
                MANAGER, "--registry", effective, "render-leanctx",
                "--base", BASE, "--output", lean,
                "--platform", platform, "--runner-command", "harr-mcp-run",
                "--allow-path", allow_a, "--allow-path", allow_b,
            )
            parsed = tomllib.loads(lean.read_text(encoding="utf-8"))
            assert parsed["gateway"]["top_n"] == 3
            assert "harr" in parsed["shell_allowlist_extra"]
            assert "clang-format" in parsed["shell_allowlist_extra"]
            assert "codegraph" in parsed["shell_allowlist_extra"]
            assert parsed["allow_paths"] == [str(allow_a), str(allow_b)]
            assert [item["name"] for item in parsed["gateway"]["servers"]] == expected

        filtered_policy = tmp / "policy.md"
        run(ASSETS, "filter-text", "--catalog", CATALOG, "--registry", effective, "--host", "codex", "--input", POLICY, "--output", filtered_policy)
        policy = filtered_policy.read_text(encoding="utf-8")
        assert "codegraph::codegraph_explore" in policy
        assert "prefer `{{CTX_SEARCH}}`" in policy
        assert "prefer `{{CTX_GLOB}}`" in policy
        assert "Do not use shell tools merely to emulate search/read" in policy
        assert "Keep investigation output bounded" in policy
        assert "`{{CTX_SHELL}}` is for operations whose semantics are genuinely shell/CLI based" in policy
        assert "A LeanCTX `BLOCKED`/`segment ... blocked` message means the command was rejected before execution" in policy
        assert "Kubernetes cluster operations" in policy
        assert "harr kubectl ..." in policy
        assert "Do not use a Kubernetes MCP" in policy
        assert "generated/build/test artifacts inside that workspace are pre-approved" in policy
        assert "A Git commit or remote publish is pre-approved only" in policy
        assert "any Git command that can contact a remote" in policy
        assert "harr git -C /absolute/repository/path" in policy
        assert "never bare network `git`" in policy
        assert "do not choose an SSH key" in policy
        assert "host-git-service ready (ssh-agent: available)" in policy
        assert "If the host Git service is unavailable" in policy
        assert "harr gitlab publish" not in policy
        assert ("GitLab API operations" in policy) == ("gitlab" in expected)
        assert ("gitlab::create_merge_request" in policy) == ("gitlab" in expected)
        assert ("create_merge_request` -> `gitlab::create_merge_request" in policy) == ("gitlab" in expected)
        assert ("similar tool is neither a substitute" in policy) == ("gitlab" in expected)
        assert "create GitLab merge request" not in policy
        assert ("MR source branch is ALWAYS the current named local branch" in policy) == ("gitlab" in expected)
        assert ("HEAD:refs/heads/<current-local-branch>" in policy) == ("gitlab" in expected)
        assert ("stale upstream configuration" in policy) == ("gitlab" in expected)
        assert ("Responsibility boundary" in policy) == ("gitlab" in expected)
        assert ("Never use `create_branch`, `create_or_update_file`, `push_files`" in policy) == ("gitlab" in expected)
        assert ("gitlab::get_merge_request" in policy) == ("gitlab" in expected)
        assert ("source_branch=<current-local-branch>" in policy) == ("gitlab" in expected)
        assert ("MR author is the authenticated GitLab identity" in policy) == ("gitlab" in expected)
        assert ("Grafana dashboard work" in policy) == ("grafana" in expected)
        assert ("Grafana dashboard URL or `/goto/` short link" in policy) == ("grafana" in expected)
        assert ("Do not open the dashboard in a browser as the first action" in policy) == ("grafana" in expected)
        assert ("A browser is a Grafana fallback only" in policy) == ("grafana" in expected)
        assert ("Kibana/Elasticsearch log and document investigation" in policy) == ("kibana" in expected)
        assert ("This Harr route is intentionally read-only" in policy) == ("kibana" in expected)
        assert "$gigacode-executor" not in policy
        assert "gigacode::gigacode" not in policy
        assert "einherjar::worker" not in policy
        assert "<!-- harr-mcp:" not in policy

        filtered_skill = tmp / "harr-skill"
        run(ASSETS, "filter-skill", "--catalog", CATALOG, "--registry", effective, "--source", SKILL, "--output", filtered_skill)
        skill = (filtered_skill / "SKILL.md").read_text(encoding="utf-8")
        assert "references/kubernetes.md" in skill
        assert "references/git.md" in skill
        assert "harr kube configure" not in skill
        assert "## Host Git transport" not in skill
        assert "harr git -C /absolute/repository/path" not in skill
        git_ref = filtered_skill / "references" / "git.md"
        assert git_ref.exists()
        git_text = git_ref.read_text(encoding="utf-8")
        assert "No project-specific key policy is needed" in git_text
        assert "harr git clone" in git_text
        assert "Never report a remote operation as successful" in git_text
        kube_ref = filtered_skill / "references" / "kubernetes.md"
        assert kube_ref.exists()
        kube_text = kube_ref.read_text(encoding="utf-8")
        assert "Kubernetes is intentionally **not** a Harr MCP component" in kube_text
        assert "kubectl config view --raw --flatten -o json" in kube_text
        assert "user.exec" in kube_text
        assert "harr secret set gitlab" not in skill
        assert "harr secret set grafana" not in skill
        assert "harr secret set kibana" not in skill
        assert "harr secret set jira" not in skill
        gitlab_ref = filtered_skill / "references" / "gitlab.md"
        assert gitlab_ref.exists() == ("gitlab" in expected)
        if gitlab_ref.exists():
            gitlab_text = gitlab_ref.read_text(encoding="utf-8")
            assert "gitlab::create_merge_request" in gitlab_text
            assert "create_merge_request -> gitlab::create_merge_request" in gitlab_text
            assert "neither a substitute nor evidence" in gitlab_text
            assert "create GitLab merge request" not in gitlab_text
            assert "harr gitlab publish" not in gitlab_text
            assert "HEAD:refs/heads/<current-local-branch>" in gitlab_text
            assert "origin/master" in gitlab_text
            assert "They do not push the caller's local commit" in gitlab_text
            assert "gitlab::get_merge_request" in gitlab_text
            assert "PAT authenticates GitLab API calls only" in gitlab_text
            assert "GITLAB_PERMISSION_MODE=full" in gitlab_text
        assert (filtered_skill / "references" / "grafana.md").exists() == ("grafana" in expected)
        assert (filtered_skill / "references" / "jira.md").exists() == ("jira" in expected)
        kibana_ref = filtered_skill / "references" / "kibana.md"
        assert kibana_ref.exists() == ("kibana" in expected)
        if kibana_ref.exists():
            kibana_text = kibana_ref.read_text(encoding="utf-8")
            assert "smollgreymouse/kibana-agent" in kibana_text
            assert "6334b36184d2d598d52339f6322fa1742b279f2f" in kibana_text
            assert "KIBANA_API_KEY" in kibana_text
            assert "list_kibana_endpoints" in kibana_text
            assert "KIBANA_MCP_ALLOWED_URLS" not in kibana_text
            assert "kibana_url" in kibana_text
            assert "/api/console/proxy" in kibana_text
        gigacode_ref = filtered_skill / "references" / "gigacode.md"
        assert not gigacode_ref.exists()
        einherjar_ref = filtered_skill / "references" / "einherjar.md"
        assert not einherjar_ref.exists()
        assert "<!-- harr-mcp:" not in skill


catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
servers = {item["name"]: item for item in catalog["servers"]}
assert servers["codegraph"]["required"] is True
assert servers["gitlab"]["required"] is False
assert servers["grafana"]["required"] is False
assert servers["jira"]["required"] is False
assert servers["kibana"]["required"] is False
assert not {"gigacode", "einherjar"}.intersection(servers)

check("none", ["codegraph"])
check("gitlab", ["codegraph", "gitlab"])
for retired in ("gigacode", "einherjar"):
    failed = subprocess.run([sys.executable, str(SELECTOR), "--catalog", str(CATALOG), "--selection", "/tmp/no-selection.json", "--effective", "/tmp/no-effective.json", "--spec", retired], capture_output=True, text=True)
    assert failed.returncode != 0 and "standalone executor MCP choices are retired" in failed.stderr
check("kibana", ["codegraph", "kibana"])
check("all", ["codegraph", "gitlab", "grafana", "kibana", "jira", "websearch", "webreader", "zread", "redash"])

# Normal reinstall/update without an explicit selection must reuse the saved
# optional set instead of resetting to required-only or all.
with tempfile.TemporaryDirectory() as tmp_raw:
    tmp = Path(tmp_raw)
    selection = tmp / "selection.json"
    effective = tmp / "effective.json"
    selection.write_text(json.dumps({"schema": 1, "enabled": ["codegraph", "gigacode"]}))
    run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--default", "required")
    assert names(effective) == ["codegraph"]
    assert json.loads(selection.read_text(encoding="utf-8")) == {
        "schema": 1,
        "enabled": ["codegraph"],
    }

# An upgrade must discard saved choices whose MCPs were removed from the
# catalog while preserving the remaining enabled components.
with tempfile.TemporaryDirectory() as tmp_raw:
    tmp = Path(tmp_raw)
    selection = tmp / "selection.json"
    effective = tmp / "effective.json"
    selection.write_text(json.dumps({"schema": 1, "enabled": ["codegraph", "kibana", "legacyjira", "gigacode", "einherjar"]}))
    upgraded = subprocess.run(
        [sys.executable, str(SELECTOR), "--catalog", str(CATALOG),
         "--selection", str(selection), "--effective", str(effective)],
        capture_output=True, text=True, check=True,
    )
    assert "retired Harr MCP choice(s)" in upgraded.stderr
    assert "legacyjira" in upgraded.stderr
    assert "gigacode" in upgraded.stderr and "einherjar" in upgraded.stderr
    assert names(effective) == ["codegraph", "kibana"]
    assert json.loads(selection.read_text()) == {"schema": 1, "enabled": ["codegraph", "kibana"]}

    invalid = subprocess.run(
        [sys.executable, str(SELECTOR), "--catalog", str(CATALOG),
         "--selection", str(selection), "--effective", str(effective), "--spec", "legacyjira"],
        capture_output=True, text=True, check=False,
    )
    assert invalid.returncode != 0
    assert "unknown Harr MCP choice(s): legacyjira" in invalid.stderr

# Incremental add/remove mutates only the requested optional MCPs.
with tempfile.TemporaryDirectory() as tmp_raw:
    tmp = Path(tmp_raw)
    selection = tmp / "selection.json"
    effective = tmp / "effective.json"

    run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--spec", "gitlab")
    assert names(effective) == ["codegraph", "gitlab"]

    failed = subprocess.run([sys.executable, str(SELECTOR), "--catalog", str(CATALOG), "--selection", str(selection), "--effective", str(effective), "--add", "gigacode"], capture_output=True, text=True)
    assert failed.returncode != 0 and "standalone executor MCP choices are retired" in failed.stderr

    run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--add", "grafana")
    assert names(effective) == ["codegraph", "gitlab", "grafana"]

    run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--remove", "gitlab")
    assert names(effective) == ["codegraph", "grafana"]

    run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--remove", "all")
    assert names(effective) == ["codegraph"]

    run(SELECTOR, "--catalog", CATALOG, "--selection", selection, "--effective", effective, "--add", "all")
    assert names(effective) == ["codegraph", "gitlab", "grafana", "kibana", "jira", "websearch", "webreader", "zread", "redash"]

    failed = subprocess.run(
        [
            sys.executable,
            str(SELECTOR),
            "--catalog",
            str(CATALOG),
            "--selection",
            str(selection),
            "--effective",
            str(effective),
            "--remove",
            "codegraph",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    assert failed.returncode != 0
    assert "cannot remove required Harr MCP(s): codegraph" in failed.stderr

print("cross-platform MCP selection: PASS")
