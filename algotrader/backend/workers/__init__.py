"""Worker entry points polling the Postgres job queue (ADR-046).

`python -m algotrader.backend.workers` runs one loop: requeue backtests
orphaned by a dead worker, drain the backtest queue (bounded), then run
the EOD paper fan-out for every deployment due as of the newest session
in the bhavcopy archive.
"""
