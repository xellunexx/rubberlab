"""Offline scientific reference pack (PubChem + OpenAlex) and compatibility/safety guardrails."""

from rubberlab.science.compatibility import evaluate_compatibility
from rubberlab.science.seed_pack import (
    OPENALEX_CITATIONS,
    PUBCHEM_COMPOUNDS,
    TERMS_NOTICES,
    get_openalex_citations,
    get_pubchem_compounds,
)

__all__ = [
    "OPENALEX_CITATIONS",
    "PUBCHEM_COMPOUNDS",
    "TERMS_NOTICES",
    "evaluate_compatibility",
    "get_openalex_citations",
    "get_pubchem_compounds",
]
