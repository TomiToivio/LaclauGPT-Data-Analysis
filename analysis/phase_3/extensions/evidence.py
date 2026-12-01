"""Read completed core records, and validate model-extracted evidence."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Evidence(BaseModel):
    source_id: str
    step: str
    text: str


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    quote: str = Field(min_length=1)


def read_core(phase1_db, phase2_db, project):
    """Return textual evidence from completed core sources, keeping step identity."""

    def read(path):
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return {
                (source, step): json.loads(output)
                for source, step, output in db.execute(
                    "SELECT source_id, step, output FROM step_results "
                    "WHERE project_id=? AND status='done' ORDER BY source_id, step",
                    (project,),
                )
            }

    phase1, phase2 = read(phase1_db), read(phase2_db)
    evidence = []
    fields = {
        "preprocess": ("text", "transcript"),
        "multimodal_analysis": ("description",),
        "video_analysis": ("description",),
        "social_semiotics": ("analysis",),
        "discourse_analysis": ("analysis",),
    }
    for (source, step), output in sorted((phase1 | phase2).items()):
        if (source, "postprocess") not in phase1 or (source, "discourse_analysis") not in phase2:
            continue
        for field in fields.get(step, ()):
            value = output.get(field)
            if isinstance(value, str) and value.strip():
                evidence.append(Evidence(source_id=source, step=f"{step}.{field}", text=value))
    return evidence


def extract(evidence, analyze, prompt, schema):
    """Validate a JSON array and reject quotes absent from its cited input."""
    findings = json.loads(analyze(prompt, evidence.text))
    if not isinstance(findings, list):
        raise ValueError("Expected a JSON array")
    result = []
    for finding in findings:
        row = schema.model_validate(finding)
        if row.quote not in evidence.text:
            raise ValueError("Finding quote does not occur in the cited step")
        result.append(
            {
                **row.model_dump(),
                "source_id": evidence.source_id,
                "step": evidence.step,
                "provisional": True,
            }
        )
    return result
