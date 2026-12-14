"""Minimal Multimodality stage (#905): five steps, one keyframe, social semiotics only.

    from multimodality.minimal.run import main

    # or, per step:
    from multimodality.minimal import step_1_extract, providers

    material = ...  # multimodality.minimal.shared.Material
    config = providers.resolve("qwen_cloud")
    payload = step_1_extract.preprocess(material, out_dir, transcribe=...)

The steps are independent functions with injected model calls, so a test never needs a
network, a database or ffmpeg. The extended Stage 1 in ``multimodality/step_*.py`` is
unchanged; this package is the small path #905 asked for.

The ontology is ``ontology/minimal_social_semiotics_v1.yaml``, the record contract is
``record.py`` (its published schema is ``schema.json``), and the prompts are the
human-written Markdown files in ``prompts/``.
"""

from __future__ import annotations

__all__ = ["record", "providers", "shared"]
