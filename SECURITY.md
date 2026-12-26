# Security policy

## Reporting a vulnerability

Please report it privately through [GitHub security advisories](https://github.com/imrrohitt/ChaukasAI/security/advisories/new). Do not open a public issue.

Include what is affected, the steps to reproduce and the impact you expect.

## Supported versions

Only the latest code on `main` receives fixes.

## Automated checks

| Check | What it covers | When |
| --- | --- | --- |
| CodeQL | Python, TypeScript and workflow code | Pushes, pull requests, weekly |
| pip-audit, npm audit | Known vulnerabilities in dependencies | Pushes, pull requests, daily |
| Bandit | Unsafe Python patterns | Pushes, pull requests, daily |
| Gitleaks | Secrets in the git history | Pushes, pull requests, daily |
| Dependency review | Vulnerable packages added by a pull request | Pull requests |
| OpenSSF Scorecard | Repository supply-chain practices | Pushes, weekly |
| Dependabot | Dependency and action updates | Weekly |

## Accepted advisories

Two advisories have no fixed release and are ignored by `pip-audit` until one ships:

- `PYSEC-2026-1325` in `ecdsa`, installed by `python-jose`. Chaukas AI signs tokens with HS256 and does not use ECDSA.
- `PYSEC-2026-4298` in `python-jose`.
