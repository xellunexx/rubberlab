"""Isolated numerical physics and chemistry simulation engines for RUBBERLAB.

This package is the ONLY place where numpy/scipy numerical solvers live.
rubberlab/domain and rubberlab/store never import rubberlab/engines.
"""

from rubberlab.engines.base import (
    SCHEMA_VERSION,
    SimulationAdapter,
    build_result_envelope,
    canonical_snapshot_hash,
)

__all__ = [
    "SCHEMA_VERSION",
    "SimulationAdapter",
    "build_result_envelope",
    "canonical_snapshot_hash",
]
