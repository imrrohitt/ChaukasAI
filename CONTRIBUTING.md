# Contributing

Thanks for helping improve Chaukas AI. Set the project up with the [quick start](README.md#quick-start).

## Before opening a pull request

```bash
pip install -r requirements.txt -r requirements-dev.txt
ruff check .
pytest
cd web && npm ci && npm run build
```

- Keep each pull request to one change, and add a test for new behavior.
- Database changes need a migration that both upgrades and downgrades.
- Never run code or install packages from a repository being scanned.
- Never commit secrets. Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## Releases

Pushing a tag such as `v1.2.0` publishes a GitHub release with generated notes and the built web app.
