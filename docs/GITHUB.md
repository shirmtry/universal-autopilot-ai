# GitHub Publishing

Repository: `universal-autopilot-ai`
Owner / author: **HUYTKING**
Default branch: `main`
Visibility: **private** by default

## Authentication

The project never stores tokens and never asks for passwords in chat. Authenticate the GitHub
CLI locally:

```bash
gh auth status
gh auth login
```

Re-run `gh auth status` until it reports an authenticated account with repository scope.

## First publish (only when authenticated)

```bash
git init -b main
git add .
git commit -m "feat: initial simulation-first autonomous driving platform"

gh repo create universal-autopilot-ai --private --source=. --remote=origin
git push -u origin main
```

If the slug already exists, choose a unique name instead of overwriting anything:

```bash
gh repo create universal-autopilot-ai-huytking --private --source=. --remote=origin
git push -u origin main
```

Verify before claiming success:

```bash
git remote -v
git branch --show-current
git log --oneline -n 5
git rev-parse HEAD
gh repo view --json name,visibility,defaultBranchRef,url
```

## Rules

- Never force-push.
- Never overwrite unrelated repositories.
- Never commit `.env`, credentials, private keys, tokens or generated reports.
- Never commit CARLA/SUMO binaries or unlicensed datasets.
- Keep `reports/` generated evidence outside source control (it is git-ignored).
- Use conventional commit messages.
- If authentication is unavailable, finish all local commits and report the exact commands to
  retry after `gh auth login`.

## Recommended remote settings

- Private repository, `main` as default branch.
- Branch protection: require CI success before merge.
- Secret scanning and dependency alerts enabled.
- No automatic deployment workflow; CI only builds and tests.

## Commit map (initial history)

1. `chore: scaffold monorepo tooling and configuration`
2. `feat(simulator): deterministic local simulator, maps, profiles and scenarios`
3. `feat(api): FastAPI backend, SQLite storage and live sessions`
4. `feat(ai): perception, tracking, prediction, planning and control stack`
5. `feat(safety): independent safety monitor and evaluation evidence`
6. `feat(frontend): React dashboard for simulation, analytics and reports`
7. `test: backend test suite and validation harness`
8. `docs: architecture, API, safety and contribution guides`
9. `ci: backend, frontend and library validation workflows`

The actual history is authoritative; this list documents intent, not a contract.