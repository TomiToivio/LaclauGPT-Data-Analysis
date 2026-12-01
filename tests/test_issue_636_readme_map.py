"""The README's step map must match the code, and its links must resolve (#636).

A map that is written once and never checked is worse than no map: a researcher follows it, lands in a renamed
module, and concludes the documentation is decorative. These tests make the map a build artefact and make every
link in it a fact the test suite can verify.
"""

from __future__ import annotations

import importlib.util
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
    def test_every_step_names_a_file_that_exists(self):
        for row in steps_map.build_rows():
            assert (REPO / row["module"]).is_file(), row["module"]

    def test_every_step_names_a_public_function_that_exists(self):
        for row in steps_map.build_rows():
            path = REPO / row["module"]
            names = steps_map._functions(path)
            assert row["entry"].rstrip("()") in names, f"{row['module']} has no {row['entry']}"

    def test_the_map_matches_the_repository(self):
        assert steps_map.check(README) == []

    def test_the_steps_are_listed_in_pipeline_order(self):
        """The runner's own docstring is the authority on order; the map must agree with it."""
        runner = (REPO / "src/laclaugpt_data_analysis/stages/runner.py").read_text(encoding="utf-8")
        # The runner describes the last stage as "discourse graph"; the module is `graph`.
        labels = {"graph": "discourse graph"}
        documented = [name for _, name, _ in steps_map.STEP_ORDER]
        positions = [runner.find(f"-> {labels.get(name, name)}") for name in documented]

        assert all(position > 0 for position in positions), positions
        assert positions == sorted(positions)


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
        for _, name, _ in steps_map.STEP_ORDER:
            assert f"stages/{name}.py" in text
