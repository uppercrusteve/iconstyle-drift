#!/usr/bin/env python
"""iconstyle-drift 的自测。全部用 unittest.TestCase，跑 python -m unittest discover -s . -t ."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import iconstyle  # noqa: E402

CORPUS = os.path.join(HERE, "fixtures", "corpus")
DRIFT = os.path.join(HERE, "fixtures", "drift")
CLEAN = os.path.join(HERE, "fixtures", "new-clean.svg")


def run(*args):
    return subprocess.run(
        [sys.executable, os.path.join(HERE, "iconstyle.py"), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=HERE,
    )


class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = iconstyle.sample(CORPUS)

    def test_inherited_root_attrs_are_read(self):
        # stroke / cap / join 写在根节点上靠继承传下来，必须收到
        self.assertEqual(self.c["colors"], ["#111827"])
        self.assertEqual(self.c["caps"], ["round"])
        self.assertEqual(self.c["joins"], ["round"])
        self.assertEqual(self.c["strokeWidths"], [1.5])
        self.assertEqual(self.c["fills"], ["outline"])

    def test_viewbox_and_shapes_are_ranges(self):
        self.assertEqual(self.c["viewBox"], {"min": 24.0, "max": 24.0})
        self.assertEqual(self.c["shapes"], {"min": 1, "max": 3})

    def test_lists_are_sorted_and_unique(self):
        self.assertEqual(self.c["verbs"], ["C", "L", "M", "Z"])
        self.assertEqual(self.c["radii"], [2.0])

    def test_sample_is_deterministic(self):
        self.assertEqual(iconstyle.sample(CORPUS), self.c)

    def test_samples_carry_sha256(self):
        self.assertEqual(len(self.c["samples"]), 5)
        self.assertTrue(all(len(s["sha256"]) == 64 for s in self.c["samples"]))

    def test_transform_not_allowed_by_sample(self):
        self.assertFalse(self.c["transformAllowed"])

    def test_too_few_samples_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "only.svg"), "w", encoding="utf-8") as fh:
                fh.write(
                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"/>'
                )
            with self.assertRaises(iconstyle.Usage):
                iconstyle.sample(d)

    def test_sample_missing_viewbox_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(2):
                with open(os.path.join(d, f"x{i}.svg"), "w", encoding="utf-8") as fh:
                    fh.write(
                        '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1"/></svg>'
                    )
            with self.assertRaises(iconstyle.Usage):
                iconstyle.sample(d)


class DriftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = iconstyle.sample(CORPUS)

    def codes(self, name):
        findings, _ = iconstyle.check(self.c, os.path.join(DRIFT, name))
        return [f["code"] for f in findings]

    def test_clean_icon_has_no_finding(self):
        findings, penalty = iconstyle.check(self.c, CLEAN)
        self.assertEqual(findings, [])
        self.assertEqual(iconstyle.score_of(penalty), 100)

    def test_viewbox_drift(self):
        self.assertIn("S001", self.codes("viewbox32.svg"))

    def test_stroke_width_drift(self):
        self.assertIn("S002", self.codes("weight3.svg"))

    def test_palette_drift_names_the_color(self):
        findings, _ = iconstyle.check(self.c, os.path.join(DRIFT, "red.svg"))
        self.assertIn("S003", [f["code"] for f in findings])
        self.assertIn("#ef4444", " ".join(f["detail"] for f in findings))

    def test_fill_policy_drift(self):
        self.assertIn("S004", self.codes("solidfill.svg"))

    def test_cap_drift(self):
        self.assertIn("S005", self.codes("squarecap.svg"))

    def test_radius_drift(self):
        self.assertIn("S006", self.codes("radius6.svg"))

    def test_path_verb_drift(self):
        findings, _ = iconstyle.check(self.c, os.path.join(DRIFT, "arc.svg"))
        self.assertIn("S007", [f["code"] for f in findings])
        self.assertIn("A", " ".join(f["detail"] for f in findings))

    def test_precision_drift(self):
        self.assertIn("S008", self.codes("precise.svg"))

    def test_shape_count_drift(self):
        self.assertIn("S009", self.codes("busy.svg"))

    def test_transform_drift(self):
        self.assertIn("S010", self.codes("transformed.svg"))

    def test_missing_viewbox(self):
        self.assertIn("S011", self.codes("noviewbox.svg"))

    def test_unparsable_and_non_svg(self):
        self.assertEqual(
            [
                f["code"]
                for f in iconstyle.check(self.c, os.path.join(DRIFT, "broken.svg"))[0]
            ],
            ["S012"],
        )
        self.assertEqual(
            [
                f["code"]
                for f in iconstyle.check(self.c, os.path.join(DRIFT, "notsvg.svg"))[0]
            ],
            ["S012"],
        )

    def test_score_never_negative(self):
        findings, penalty = iconstyle.check({}, os.path.join(DRIFT, "broken.svg"))
        self.assertEqual(iconstyle.score_of(penalty), 60)
        self.assertEqual(iconstyle.score_of(9999), 0)

    def test_empty_contract_is_permissive(self):
        findings, _ = iconstyle.check({}, CLEAN)
        self.assertEqual(findings, [])


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.contract = os.path.join(cls.tmp.name, "style.json")
        r = run("sample", CORPUS, "-o", cls.contract)
        assert r.returncode == 0, r.stderr

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_clean_exits_zero(self):
        r = run("check", self.contract, CLEAN)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("score=100", r.stdout)

    def test_drift_exits_one(self):
        r = run("check", self.contract, os.path.join(DRIFT, "viewbox32.svg"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("drift", r.stdout)

    def test_threshold_decides_verdict(self):
        target = os.path.join(DRIFT, "weight3.svg")
        self.assertEqual(run("check", self.contract, target).returncode, 0)
        self.assertEqual(
            run("check", self.contract, target, "--threshold", "95").returncode, 1
        )

    def test_json_shape_is_stable(self):
        r = run("check", self.contract, CLEAN, "--json")
        data = json.loads(r.stdout)
        self.assertEqual(sorted(data), ["results", "threshold"])
        self.assertEqual(
            sorted(data["results"][0]), ["findings", "score", "target", "verdict"]
        )

    def test_verdict_by_worst_of_batch(self):
        r = run("check", self.contract, CLEAN, os.path.join(DRIFT, "viewbox32.svg"))
        self.assertEqual(r.returncode, 1)

    def test_missing_contract_exits_two(self):
        r = run("check", os.path.join(self.tmp.name, "nope.json"), CLEAN)
        self.assertEqual(r.returncode, 2)

    def test_bad_reference_dir_exits_two(self):
        r = run("sample", os.path.join(self.tmp.name, "nope"))
        self.assertEqual(r.returncode, 2)

    def test_sample_to_stdout(self):
        r = run("sample", CORPUS)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["version"], 1)

    def test_written_contract_matches_library(self):
        with open(self.contract, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), iconstyle.sample(CORPUS))

    def test_directory_target_expands(self):
        r = run("check", self.contract, CORPUS)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("score="), 5)

    def test_empty_directory_exits_two(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("check", self.contract, d)
        self.assertEqual(r.returncode, 2)

    def test_out_writes_utf8_json(self):
        out = os.path.join(self.tmp.name, "report.json")
        r = run(
            "check",
            self.contract,
            os.path.join(DRIFT, "red.svg"),
            "--threshold",
            "90",
            "-o",
            out,
        )
        self.assertEqual(r.returncode, 1)
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertIn("S003", [f["code"] for f in data["results"][0]["findings"]])
        self.assertIn("#ef4444", data["results"][0]["findings"][0]["detail"])


if __name__ == "__main__":
    unittest.main()
