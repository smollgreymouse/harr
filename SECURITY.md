# Security Policy

## Supported versions

Security fixes are applied to the latest published Harr release.

## Reporting a vulnerability

Please do **not** open a public issue for security problems. Report them
privately through GitHub's private vulnerability reporting:

https://github.com/smollgreymouse/harr/security/advisories/new

Include:

- affected Harr version (`harr --version`) and platform,
- a description of the vulnerability and its impact,
- steps to reproduce or a proof of concept,
- any suggested mitigation.

You will get an acknowledgement, and we will coordinate disclosure with you.
Please avoid including real credentials, tokens, or personal data in reports.

## Scope notes

- Harr stores user secrets outside the repository (under the user's Harr
  config directory). Leaks in memory, logs or generated files are in scope.
- Harr invokes external tools (Git, kubectl, MCP servers, agent CLIs). Report
  issues caused by Harr's invocation, environment or policy handling; report
  vulnerabilities in those upstream tools to their own maintainers.
- Denial-of-service via intentionally malicious local configuration is out of
  scope unless it crosses a trust boundary or affects other users.
