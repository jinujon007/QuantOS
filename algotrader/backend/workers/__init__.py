"""Worker entry points polling the Postgres job queue (ADR-046).

The real job loop lands in AT-003 (backtest jobs) and AT-006 (paper
cycle fan-out). `python -m algotrader.backend.workers` currently idles
so the compose service is truthful about its wiring without pretending
to process jobs.
"""
