"""Market and reference data ingestion, normalisation, quality checks and freshness stamps.

Production plane. Every datum carries a source and an as-of timestamp so consumers can reject stale data.
"""
