# AT-000 Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** File ADR-046..051, scaffold `algotrader/` as a boundary-enforced sibling consumer of quantos_core, extend CI, and stand up the dev environment (Postgres + API + worker compose).

**Architecture:** Per approved `docs/algotrader_venture/F-mvp-technical-design.md` §3.1–3.3. `algotrader/` is a leaf: imports quantos_core public surfaces + own code only; nothing outside it may import it (repo-wide inbound ban, AST-enforced). No new Python runtime deps at AT-000 (fastapi/uvicorn/pydantic already locked).

**Tech Stack:** Python 3.11, FastAPI, pytest/mypy-strict/ruff, Docker Compose (postgres:16), Next.js+TS+Tailwind+shadcn/ui (web scaffold), GitHub Actions.

## Global Constraints

- Never modify quantos_core behavior; frozen root scripts untouched.
- One repo, one Python lockfile (ADR-002); new deps only via ADR-051 when first used.
- One reviewable commit per completed work package (operator instruction) — design docs get their own docs commit first.
- CI must stay green: ruff, ruff format, mypy --strict (quantos_core AND algotrader), pytest offline suite, determinism check, INVENTORY.md diff.
- Modified `data/universe_pit.db` in worktree is PRE-EXISTING operator state — never stage it.
- DoD (F §4): boundary test red if any non-algotrader tree imports algotrader; CI green.

---

### Task 1: Branch + design-docs commit

**Files:** none created (git only)

- [ ] `git checkout -b feat/algotrader-demo-mvp` from current HEAD (docs/institutional-dd-2026-07-21)
- [ ] Stage ONLY: `docs/algotrader_venture/F-mvp-technical-design.md`, `docs/algotrader_venture/F-review-findings-2026-07-28.md`, `docs/superpowers/plans/2026-07-28-at-000-foundation.md`
- [ ] Commit: `docs: AlgoTrader MVP technical design (F, v2 post-review) + AT-000 plan`

### Task 2: ADR-046..051

**Files:** Create `docs/adr/ADR-046-algotrader-product-boundary.md`, `ADR-047-public-exposure-security-architecture.md`, `ADR-048-multitenant-state-and-execution.md`, `ADR-049-strategy-dsl-v1.md`, `ADR-050-broker-credential-custody.md`, `ADR-051-algotrader-dependency-adoption.md`

**Interfaces:** Produces the governance record every later WP cites. Content spec = F §3.2 table rows (verbatim scope), expanded in the house ADR format (Status/Context/Decision/Consequences — mirror ADR-045's structure). ADR-047/048/050 sections that only bind live trading are marked "Activates at AT-009/010" (demo scope excludes live).

- [ ] Draft all six (parallel agents, each briefed with its F §3.2 row + F §3.x sections + ADR-045 as format reference)
- [ ] Review each against F §3.2 line-by-line; fix drift inline
- [ ] Status lines: ADR-046/049 "Accepted" (bind immediately); 047/048 "Accepted (live-path provisions activate at AT-009/010)"; 050 "Proposed — activates at AT-009"; 051 "Accepted"

### Task 3: `algotrader/` Python skeleton + health endpoint

**Files:**
- Create: `algotrader/__init__.py`, `algotrader/backend/__init__.py`, `algotrader/backend/app/__init__.py`, `algotrader/backend/app/main.py`, `algotrader/backend/app/config.py`, `algotrader/backend/domain/__init__.py`, `algotrader/backend/adapters/__init__.py`, `algotrader/backend/workers/__init__.py`
- Test: `tests/algotrader/__init__.py`, `tests/algotrader/test_app.py`

**Interfaces:** Produces `create_app() -> FastAPI` (app factory, `algotrader.backend.app.main`), `AppSettings` pydantic settings (`algotrader.backend.app.config`, env-prefixed `ALGOTRADER_`, fail-closed on invalid). `GET /api/health` → `{"status": "ok", "env": "<env>"}`.

- [ ] Write failing test: `test_health_endpoint` (fastapi TestClient hits `/api/health`, asserts 200 + status ok); `test_config_rejects_unknown_env` (AppSettings with env="prod" raises)
- [ ] Run `pytest tests/algotrader/ -v` → FAIL (module not found)
- [ ] Implement config.py (pydantic BaseModel, `environment: Literal["dev","demo"]`, `frozen=True, extra="forbid"`, loader reads `ALGOTRADER_ENV` default "dev") and main.py (`create_app()`, health router; no DB yet)
- [ ] Run → PASS

### Task 4: Import-boundary gate extension (the DoD test)

**Files:**
- Modify: `tests/quantos_core/test_import_boundaries.py` (add `"algotrader"` to `FORBIDDEN_TOP_LEVEL`, citing ADR-046)
- Test: Create `tests/algotrader/test_import_boundaries.py`

**Interfaces:** Consumes the AST helpers pattern from the quantos_core gate (reimplemented locally — tests may not import tests). Produces the repo-wide gate later WPs run under.

- [ ] Write `tests/algotrader/test_import_boundaries.py` with three tests:

```python
"""AlgoTrader import-boundary gate (ADR-046).

Two rules, both directions:
1. Outbound: algotrader/ may import quantos_core, itself, stdlib, and
   third-party — never api/tools/services/dashboard/experiments/research/
   tests or the six frozen root scripts.
2. Inbound: NOTHING outside algotrader/ — any tree in the repo — may
   import algotrader (repo-wide ban; quantos_core's own gate also lists
   it in FORBIDDEN_TOP_LEVEL as defense in depth).
"""
import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ALGOTRADER = REPO / "algotrader"

FORBIDDEN_FOR_ALGOTRADER = frozenset({
    "api", "tools", "services", "dashboard", "experiments", "research",
    "tests", "momentum_backtest", "paper_trader", "transaction_costs",
    "fetch_universe", "download_data", "factor_attribution",
})
# Trees scanned for the inbound ban. venv/web/node_modules excluded.
OUTSIDE_TREES = ("quantos_core", "api", "tools", "services", "dashboard",
                 "experiments", "research", "tests")


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
    return names


def _py_files(root: Path):
    for p in sorted(root.rglob("*.py")):
        if "node_modules" in p.parts or "web" in p.parts:
            continue
        yield p


def test_algotrader_outbound_boundary() -> None:
    violations = [
        f"{p.relative_to(REPO)}: imports {name!r}"
        for p in _py_files(ALGOTRADER)
        for name in _imports(p)
        if name.split(".")[0] in FORBIDDEN_FOR_ALGOTRADER
    ]
    assert violations == [], "\n".join(violations)


def test_inbound_ban_repo_wide() -> None:
    violations = []
    for tree in OUTSIDE_TREES:
        root = REPO / tree
        if not root.exists():
            continue
        for p in _py_files(root):
            if any(n.split(".")[0] == "algotrader" for n in _imports(p)):
                violations.append(f"{p.relative_to(REPO)}: imports algotrader")
    for script in ("momentum_backtest.py", "paper_trader.py", "transaction_costs.py",
                   "fetch_universe.py", "download_data.py", "factor_attribution.py"):
        p = REPO / script
        if p.exists() and any(n.split(".")[0] == "algotrader" for n in _imports(p)):
            violations.append(f"{script}: imports algotrader")
    assert violations == [], "\n".join(violations)


def test_gate_catches_synthetic_violation(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("import algotrader\nfrom tools import x\n", encoding="utf-8")
    names = _imports(bad)
    assert any(n.split(".")[0] == "algotrader" for n in names)
    assert any(n.split(".")[0] in FORBIDDEN_FOR_ALGOTRADER for n in names)
```

- [ ] Run → the synthetic self-test proves the gate bites (DoD); real trees pass
- [ ] Add `"algotrader"` to `FORBIDDEN_TOP_LEVEL` in the quantos_core gate with comment `# ADR-046: the product may never be imported by the engine`
- [ ] Run full `pytest tests/quantos_core/test_import_boundaries.py tests/algotrader/ -v` → PASS

### Task 5: pyproject + tooling config

**Files:** Modify `pyproject.toml`

- [ ] `[tool.setuptools.packages.find] include = ["quantos_core*", "algotrader*"]`
- [ ] Add mypy override: `module = "algotrader.*"` / `strict = true`
- [ ] Ruff: `extend-exclude = ["algotrader/web"]`
- [ ] Coverage omit: add `algotrader/web/*`
- [ ] Run `pip install -e ".[dev]"` (re-registers packages) then `mypy --strict -p algotrader` → PASS, `ruff check algotrader` → PASS

### Task 6: Docker Compose + dev environment

**Files:** Create `algotrader/infra/docker-compose.yml`, `algotrader/infra/Dockerfile.backend`, `algotrader/infra/.env.example`, `algotrader/infra/README.md`

- [ ] Compose: `postgres:16` (healthcheck, volume, port 5432 local-only), `api` (build Dockerfile.backend, `uvicorn algotrader.backend.app.main:create_app --factory`, port 8000, depends_on postgres healthy), `worker` (same image, placeholder command `python -m algotrader.backend.workers` — a no-op loop module created here, honestly labelled "job worker lands in AT-003")
- [ ] Dockerfile: python:3.11-slim, copy pyproject+lockfile, `pip install -r requirements-lock.txt`, copy quantos_core+algotrader, non-root user
- [ ] README: run instructions (`docker compose up`), env table, "web dev server runs on host, not in compose"
- [ ] Verify compose config parses: `docker compose -f algotrader/infra/docker-compose.yml config -q` (full up requires Docker running — verify if available, else note)

### Task 7: Next.js web scaffold

**Files:** Create `algotrader/web/` via `create-next-app` (TS, Tailwind, App Router, ESLint), then add shadcn/ui init.

- [ ] Check `node --version` ≥ 18 and network; if unavailable → mark task BLOCKED in plan, proceed (AT-001 needs it, not AT-000's DoD)
- [ ] `npx create-next-app@latest algotrader/web --ts --tailwind --eslint --app --src-dir --no-import-alias --use-npm --yes`
- [ ] `npx shadcn@latest init` (defaults, neutral base)
- [ ] Replace boilerplate landing page with minimal "AlgoTrader" placeholder-free page (product name + one-line tagline + Sign in link stub target `/login` created in AT-001; the link renders but routes to a real page only in AT-001 — acceptable as navigation, not a fake button, per demo standard)
- [ ] `npm run build` → succeeds; ensure `algotrader/web/node_modules` + `.next` in `.gitignore`

### Task 8: CI extension

**Files:** Modify `.github/workflows/ci.yml`

- [ ] Add step after quantos_core mypy: `mypy --strict -p algotrader`
- [ ] pytest step already sweeps `tests/` — confirm `tests/algotrader` collected
- [ ] Add web job (separate, non-blocking initially is NOT allowed by DoD "CI green" — make it blocking): setup-node@v4, `npm ci` + `npm run build` + `npm run lint` in `algotrader/web`, conditioned on `hashFiles('algotrader/web/package.json') != ''`

### Task 9: INVENTORY + governance closeout

**Files:** Modify `INVENTORY.md` (regenerated), `STATUS.md`, possibly `tools/generate_inventory.py` classifier + `tests/test_inventory_classifier.py`

- [ ] Run `python tools/generate_inventory.py`; if new files land unclassified, extend the classifier with an `algotrader` category (product code) + matching test expectation (TD-012 discipline) — classifier edit is a tools/ change, allowed
- [ ] `git diff INVENTORY.md` reviewed; STATUS.md gets an AT-000 row (WP done, date, evidence pointer)
- [ ] Run FULL verification: `pytest -m "not network"`, `mypy --strict -p quantos_core`, `mypy --strict -p algotrader`, `ruff check .`, `ruff format --check .`, `python tools/verify_determinism.py 3` → all PASS

### Task 10: WP commit

- [ ] Stage everything AT-000 created/modified EXCEPT `data/universe_pit.db`
- [ ] Commit: `AT-000: algotrader foundation - ADR-046..051, boundary-gated skeleton, CI, compose (F design §3.1-3.3)`

## Self-review notes

- Spec coverage: F §4 AT-000 row fully covered (ADRs T2, skeleton T3, boundary gate T4+DoD, CI T8, compose T6). Web scaffold added per demo-prompt Sprint 1 "development environment" (AT-001 needs it).
- No placeholders: worker no-op module is honestly labelled and replaced in AT-003 (its existence makes compose truthful, not fake).
- Type consistency: `create_app`/`AppSettings` names used consistently in T3/T6/T8.
