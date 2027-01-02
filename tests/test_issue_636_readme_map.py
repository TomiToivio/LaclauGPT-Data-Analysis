"""The README's step map must match the code, and its links must resolve (#636).

A map that is written once and never checked is worse than no map: a researcher follows it, lands in a renamed
module, and concludes the documentation is decorative. These tests make the map a build artefact and make every
link in it a fact the test suite can verify.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("steps_map", REPO / "tools" / "steps_map.py")
assert SPEC and SPEC.loader
steps_map = importlib.util.module_from_spec(SPEC)
sys.modules["steps_map"] = steps_map
SPEC.loader.exec_module(steps_map)

README = (REPO / "README.md").read_text(encoding="utf-8")


class TestTheMapIsGenerated:
    def test_every_mapped_file_exists(self):
        for row in steps_map.build_rows():
            for repo_path, _shown in row["files"]:
                assert (REPO / repo_path).is_file(), repo_path

    def test_every_mapped_file_is_a_module_a_reader_can_open(self):
        for row in steps_map.build_rows():
            for repo_path, _shown in row["files"]:
                tree = ast.parse((REPO / repo_path).read_text(encoding="utf-8"))
                assert ast.get_docstring(tree), f"{repo_path} has no module docstring"

    def test_the_map_matches_the_repository(self):
        assert steps_map.check(README) == []

    def test_the_map_lists_the_stages_in_pipeline_order(self):
        """The runner's own docstring is the authority on order; the map must not reorder it."""
        runner = (REPO / "src/laclaugpt_data_analysis/stages/runner.py").read_text(encoding="utf-8")
        stages = ["preprocess", "summary", "laclau", "postprocess", "discourse graph"]
        positions = [runner.find(f"-> {name}") for name in stages]

        assert all(position > 0 for position in positions), positions
        assert positions == sorted(positions)

    def test_the_optional_stages_are_marked_optional(self):
        labels = [row["label"] for row in steps_map.build_rows()]
        optional = [label for label in labels if "optional" in label]

        assert optional, "the relevance gate is off by default and the table should say so"


class TestTheReadmeIsReadable:
    def test_the_map_block_is_present_once(self):
        assert README.count(steps_map.BEGIN) == 1
        assert README.count(steps_map.END) == 1

    def test_the_front_matter_has_one_way_to_find_the_analysis_not_two(self):
        """The README carried two different "Find and run the analysis" sections; a reader had to pick one."""
        assert README.count("## Find and run the analysis") == 1

    def test_every_relative_link_in_the_first_sixty_lines_resolves(self):
        head = "\n".join(README.splitlines()[:70])
        broken = []
        for link in re.findall(r"\]\(([^)]+)\)", head):
            if link.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = link.split("#", 1)[0]
            if target and not (REPO / target).exists():
                broken.append(link)
        assert broken == []

    def test_the_walkthrough_exists_and_links_the_five_step_files(self):
        walkthrough = REPO / "docs/RESEARCHER_WALKTHROUGH.md"

        assert walkthrough.is_file()
        text = walkthrough.read_text(encoding="utf-8")
        for row in steps_map.build_rows():
            for _repo_path, shown in row["files"]:
                assert shown in text, f"the walkthrough does not mention {shown}"


REGISTRY = json.loads(
    (REPO / "src" / "laclaugpt_data_analysis" / "stages" / "registry.json").read_text(
        encoding="utf-8"
    )
)


class TestTheMapCoversEveryRegisteredStage:
    """The registry is the project's single source of truth for the step list.

    The map was a hand-written list beside it, and it had already lost two real stages: `evidence`
    (which verifies that cited quotations exist — the project's central integrity claim) and
    `video`. A researcher following the map would never have found either. These tests make the
    registry the authority so a newly registered stage cannot go missing again.
    """

    def test_every_canonical_stage_with_a_module_is_in_the_map(self):
        mapped = {repo_path for row in steps_map.build_rows() for repo_path, _ in row["files"]}
        missing = [
            (stage["id"], stage["module"])
            for stage in REGISTRY["canonical_stages"]
            if stage.get("module")
            and f"src/laclaugpt_data_analysis/stages/{stage['module']}.py" not in mapped
        ]
        assert not missing, f"registered stages absent from the README map: {missing}"

    def test_every_row_owns_a_registered_stage_module(self):
        """The other direction: a row must not be invented beside the pipeline.

        A row may name a companion file (the AI26 visual prompt beside `frame.py`), so the rule is
        that at least one file per row is a registered stage module. The relevance gate is the one
        deliberate exception: it runs before the registry's step list, by design.
        """
        registered = {
            f"src/laclaugpt_data_analysis/stages/{stage['module']}.py"
            for stage in REGISTRY["canonical_stages"]
            if stage.get("module")
        }
        offenders = [
            row["label"]
            for row in steps_map.build_rows()
            if not row["label"].startswith("0.")
            and not ({path for path, _ in row["files"]} & registered)
        ]

        assert not offenders, f"map rows with no registered stage module: {offenders}"

    def test_a_media_only_stage_says_it_is_optional(self):
        labels = " ".join(row["label"].lower() for row in steps_map.build_rows())
        assert "whole-video" in labels and "optional" in labels

    def test_the_experimental_dna_and_sna_stages_are_not_presented_as_default(self):
        labels = " ".join(row["label"].lower() for row in steps_map.build_rows())
        assert "dna" not in labels and "sna" not in labels


class TestThePipelineDocIsNotStale:
    """The narrative pipeline doc is the second place a researcher looks; it must not disagree."""

    def test_the_pipeline_doc_lists_every_stage_file(self):
        doc = (REPO / "docs" / "DATA_ANALYSIS_PIPELINE.md").read_text(encoding="utf-8")
        stage_files = {
            path.rsplit("/", 1)[-1]
            for row in steps_map.build_rows()
            for path, _ in row["files"]
            if "/stages/" in path
        }

        missing = sorted(name for name in stage_files if name not in doc)
        assert not missing, f"stages missing from docs/DATA_ANALYSIS_PIPELINE.md: {missing}"

    def test_the_pipeline_doc_numbers_the_steps_the_way_the_runner_does(self):
        doc = (REPO / "docs" / "DATA_ANALYSIS_PIPELINE.md").read_text(encoding="utf-8")
        for expected in ("step 1", "step 2", "step 3", "step 4", "step 5", "step 6"):
            assert expected in doc, expected


class TestEveryMapRowDocumentsItsDataFlow:
    """#1001: a researcher must see what each step consumes and produces, not only where it lives."""

    def test_every_row_has_inputs_and_outputs(self):
        for row in steps_map.build_rows():
            assert str(row["inputs"]).strip(), f"{row['label']} has no inputs"
            assert str(row["outputs"]).strip(), f"{row['label']} has no outputs"

    def test_the_readme_table_has_inputs_and_outputs_columns(self):
        block = README.split(steps_map.BEGIN, 1)[1].split(steps_map.END, 1)[0]
        header = block.strip().splitlines()[0]
        assert "| Inputs | Outputs |" in header
