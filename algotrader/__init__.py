"""AlgoTrader — customer-facing product built ON quantos_core (ADR-046).

Consumer-only: this tree imports quantos_core public surfaces; nothing
outside this tree may import it (repo-wide inbound ban, enforced by
tests/algotrader/test_import_boundaries.py and the quantos_core gate).
"""
