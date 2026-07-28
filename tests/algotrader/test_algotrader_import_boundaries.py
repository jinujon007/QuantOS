"""AlgoTrader import-boundary gate (ADR-046).

Two rules, both directions:
1. Outbound: algotrader/ may import quantos_core, itself, stdlib, and
   third-party — never api/tools/services/dashboard/experiments/research/
   tests or the six frozen root scripts.
2. Inbound: NOTHING outside algotrader/ — any tree in the repo — may
   import algotrader (repo-wide ban; quantos_core's own gate also lists
   it in FORBIDDEN_TOP_LEVEL as defense in depth).

Filename is prefixed (not test_import_boundaries.py) because the test
tree has no packages and pytest requires unique module basenames.
"""

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ALGOTRADER = REPO / "algotrader"

FORBIDDEN_FOR_ALGOTRADER = frozenset(
    {
        "api",
        "tools",
        "services",
        "dashboard",
        "experiments",
        "research",
        "tests",
        # the six frozen root scripts (ADR-003)
        "momentum_backtest",
        "paper_trader",
        "transaction_costs",
        "fetch_universe",
        "download_data",
        "factor_attribution",
    }
)

# Trees scanned for the inbound ban. algotrader/web (Node) and venv are
# not Python source trees; node_modules is excluded defensively.
OUTSIDE_TREES = (
    "quantos_core",
    "api",
    "tools",
    "services",
    "dashboard",
    "experiments",
    "research",
    "tests",
)

FROZEN_ROOT_SCRIPTS = (
    "momentum_backtest.py",
    "paper_trader.py",
    "transaction_costs.py",
    "fetch_universe.py",
    "download_data.py",
    "factor_attribution.py",
)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
    return names


def _py_files(root: Path):
    for path in sorted(root.rglob("*.py")):
        if "node_modules" in path.parts or "web" in path.parts:
            continue
        yield path


def test_algotrader_outbound_boundary() -> None:
    violations = [
        f"{path.relative_to(REPO)}: imports {name!r}"
        for path in _py_files(ALGOTRADER)
        for name in _imports(path)
        if name.split(".")[0] in FORBIDDEN_FOR_ALGOTRADER
    ]
    assert violations == [], "\n".join(violations)


def test_inbound_ban_repo_wide() -> None:
    violations: list[str] = []
    own_tests = REPO / "tests" / "algotrader"
    for tree in OUTSIDE_TREES:
        root = REPO / tree
        if not root.exists():
            continue
        for path in _py_files(root):
            if own_tests in path.parents:
                continue  # the product's own test suite is the one exemption
            if any(name.split(".")[0] == "algotrader" for name in _imports(path)):
                violations.append(f"{path.relative_to(REPO)}: imports algotrader")
    for script in FROZEN_ROOT_SCRIPTS:
        path = REPO / script
        if path.exists() and any(name.split(".")[0] == "algotrader" for name in _imports(path)):
            violations.append(f"{script}: imports algotrader")
    assert violations == [], "\n".join(violations)


def test_gate_catches_synthetic_violation(tmp_path: Path) -> None:
    # Self-test (ADR-018 mutation spirit): the scanner must bite in both
    # directions on a synthetic offender.
    bad = tmp_path / "bad.py"
    bad.write_text("import algotrader\nfrom tools import x\n", encoding="utf-8")
    names = _imports(bad)
    assert any(name.split(".")[0] == "algotrader" for name in names)
    assert any(name.split(".")[0] in FORBIDDEN_FOR_ALGOTRADER for name in names)
