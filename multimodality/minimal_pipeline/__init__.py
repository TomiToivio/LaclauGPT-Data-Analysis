"""Minimal Multimodality stage (#905): five steps, one keyframe, social semiotics only.

    from multimodality.minimal_pipeline.run import main

    # or, per step:
    from multimodality.minimal_pipeline import step_1_extract, providers

    material = ...  # multimodality.minimal_pipeline.shared.Material
    config = providers.resolve("qwen_cloud")
    payload = step_1_extract.preprocess(material, out_dir, transcribe=...)

The steps are independent functions with injected model calls, so a test never needs a
network, a database or ffmpeg. The extended Stage 1 in ``multimodality/step_*.py`` is
unchanged; this package is the small path #905 asked for, and it is deliberately separate from
the ``MSS_PROFILE`` wiring in ``multimodality/minimal.py`` (#915): the package name must not
shadow that module.

The ontology is ``ontology/minimal_social_semiotics_v1.yaml``, the record contract is
``record.py`` (its published schema is ``schema.json``), and the prompts are the
human-written Markdown files in ``prompts/``.
"""

from __future__ import annotations

__all__ = ["record", "providers", "shared"]
