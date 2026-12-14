"""Optional phase-3 methods (#675).

Each method reads what phases 1 and 2 already wrote and produces one derived artefact. None of them is
required for a phase-1 + phase-2 run, and each is switched on or off in `analysis/run.py`. A method
that is switched off is not imported at all, so it cannot fail a run it was not part of.

| Method | File | Answers |
|---|---|---|
| DNA | `dna/dna.py` | which signifiers are talked about together |
| SNA | `sna/sna.py` | which actors are mentioned together |
| Controversy | `controversy/controversy.py` | where two declared poles are set against each other |
| RDF | `rdf/rdf.py` | one graph linking the same entity across both analysis steps |
"""

from importlib import import_module

_MODULES = {
    "analyse_controversies": ".controversy.controversy",
    "build_discourse_network": ".dna.dna",
    "to_turtle": ".rdf.rdf",
    "build_social_network": ".sna.sna",
}


def __getattr__(name):
    if name not in _MODULES:
        raise AttributeError(name)
    return getattr(import_module(_MODULES[name], __name__), name)


__all__ = [
    "analyse_controversies",
    "build_discourse_network",
    "build_social_network",
    "to_turtle",
]
