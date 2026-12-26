# Contributing to `design-os-3d-blender`

Thank you for contributing to **DESIGN:OS 3D Blender Agent** (`DESIGN:OS`).

## Verification Gate Before Submitting a PR

Every pull request must pass the local self-check and repository test suite before merge:

```bash
python3 scripts/self_check.py
uv run --group dev pytest -q
python3 scripts/blender-knowledge.py check
```

The test suite starts headless Blender 5.2. Set `BLENDER_BIN` if it is not in `/Applications`.

## Guidelines

1. **Zero Telemetry**: Never introduce external network calls, analytics, or unpinned runtime dependencies.
2. **Progressive Context Disclosure**: Keep `skills/design-os-3d-blender/SKILL.md` concise (~150 lines) and place detailed recipes in `docs/cookbook.md`.
3. **Conventional Commits**: Use `feat:`, `fix:`, `docs:`, or `chore:` commit prefixes.
