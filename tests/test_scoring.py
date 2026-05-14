"""
Tests for scoring_helper_enhanced.py

Covers:
- calculate_weighted_score: per-type weight logic, default fallback
- calculate_averages: selection assignment, overall_average
- rank_scenes: ordering by weighted_score
- identify_best_shots: threshold filtering
- validate_scenes: incomplete detection
- get_score_interpretation / get_dimension_rating helpers
- Edge cases: empty input, missing keys, zero scores
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCORING_PATH = ROOT / "scripts" / "scoring_helper_enhanced.py"


def load_scoring_module():
    spec = importlib.util.spec_from_file_location("scoring_helper_enhanced", SCORING_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_scene(type_class, aes=5, cred=5, imp=5, mem=5, fun=5):
    """Helper to build a scene dict."""
    return {
        "scene_number": 1,
        "type_classification": type_class,
        "scores": {
            "aesthetic_beauty": aes,
            "credibility": cred,
            "impact": imp,
            "memorability": mem,
            "fun_interest": fun,
        },
    }


class TestCalculateWeightedScore(unittest.TestCase):
    """Tests for calculate_weighted_score()."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    # -- TYPE-A: imp*0.4 + mem*0.3 + fun*0.2 + aes*0.1 --
    def test_type_a_hook(self):
        scene = _make_scene("TYPE-A Hook", aes=6, cred=4, imp=10, mem=8, fun=7)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(10 * 0.4 + 8 * 0.3 + 7 * 0.2 + 6 * 0.1, 2)
        self.assertAlmostEqual(result, expected)

    def test_type_a_kinetic_keyword(self):
        scene = _make_scene("Kinetic scene", imp=9, mem=7, fun=5, aes=3)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(9 * 0.4 + 7 * 0.3 + 5 * 0.2 + 3 * 0.1, 2)
        self.assertAlmostEqual(result, expected)

    # -- TYPE-B: cred*0.4 + mem*0.3 + aes*0.2 + imp*0.1 --
    def test_type_b_narrative(self):
        scene = _make_scene("TYPE-B Narrative", cred=9, mem=8, aes=7, imp=6)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(9 * 0.4 + 8 * 0.3 + 7 * 0.2 + 6 * 0.1, 2)
        self.assertAlmostEqual(result, expected)

    def test_type_b_emotion_keyword(self):
        scene = _make_scene("Emotion", cred=8, mem=6, aes=5, imp=4)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(8 * 0.4 + 6 * 0.3 + 5 * 0.2 + 4 * 0.1, 2)
        self.assertAlmostEqual(result, expected)

    # -- TYPE-C: aes*0.5 + fun*0.3 + imp*0.2 --
    def test_type_c_aesthetic(self):
        scene = _make_scene("TYPE-C Aesthetic", aes=10, fun=8, imp=6)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(10 * 0.5 + 8 * 0.3 + 6 * 0.2, 2)
        self.assertAlmostEqual(result, expected)

    def test_type_c_vibe_keyword(self):
        scene = _make_scene("Vibe", aes=7, fun=5, imp=3)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(7 * 0.5 + 5 * 0.3 + 3 * 0.2, 2)
        self.assertAlmostEqual(result, expected)

    # -- TYPE-D: cred*0.4 + mem*0.4 + aes*0.2 --
    def test_type_d_commercial(self):
        scene = _make_scene("TYPE-D Commercial", cred=9, mem=8, aes=7)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(9 * 0.4 + 8 * 0.4 + 7 * 0.2, 2)
        self.assertAlmostEqual(result, expected)

    def test_type_d_info_keyword(self):
        scene = _make_scene("Info", cred=6, mem=5, aes=4)
        result = self.mod.calculate_weighted_score(scene)
        expected = round(6 * 0.4 + 5 * 0.4 + 4 * 0.2, 2)
        self.assertAlmostEqual(result, expected)

    # -- Default (unknown type): simple average --
    def test_default_unknown_type(self):
        scene = _make_scene("UNKNOWN", aes=2, cred=4, imp=6, mem=8, fun=10)
        result = self.mod.calculate_weighted_score(scene)
        expected = round((2 + 4 + 6 + 8 + 10) / 5, 2)
        self.assertAlmostEqual(result, expected)

    # -- Edge: all zeros --
    def test_all_zero_scores(self):
        scene = _make_scene("TYPE-A Hook", aes=0, cred=0, imp=0, mem=0, fun=0)
        result = self.mod.calculate_weighted_score(scene)
        self.assertEqual(result, 0.0)

    # -- Edge: missing scores key --
    def test_missing_scores_key(self):
        scene = {"type_classification": "TYPE-A Hook"}
        result = self.mod.calculate_weighted_score(scene)
        self.assertEqual(result, 0.0)


class TestCalculateAverages(unittest.TestCase):
    """Tests for calculate_averages()."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_must_keep_high_weighted(self):
        """weighted > 8.5 should be MUST KEEP."""
        data = {"scenes": [_make_scene("TYPE-A Hook", imp=10, mem=9, fun=8, aes=8, cred=7)]}
        result = self.mod.calculate_averages(data)
        scene = result["scenes"][0]
        self.assertEqual(scene["selection"], "[MUST KEEP]")
        self.assertGreater(scene["weighted_score"], 8.5)

    def test_must_keep_single_10(self):
        """Any single score == 10 should be MUST KEEP regardless of weighted."""
        data = {"scenes": [_make_scene("UNKNOWN", aes=10, cred=1, imp=1, mem=1, fun=1)]}
        result = self.mod.calculate_averages(data)
        scene = result["scenes"][0]
        self.assertEqual(scene["selection"], "[MUST KEEP]")

    def test_usable_range(self):
        """7.0 <= weighted < 8.5, no score == 10 => USABLE."""
        # TYPE-D: cred*0.4 + mem*0.4 + aes*0.2 = 7*0.4+8*0.4+7*0.2 = 2.8+3.2+1.4 = 7.4
        data = {"scenes": [_make_scene("TYPE-D Commercial", cred=7, mem=8, aes=7, imp=3, fun=3)]}
        result = self.mod.calculate_averages(data)
        scene = result["scenes"][0]
        self.assertEqual(scene["selection"], "[USABLE]")

    def test_discard_low_score(self):
        """weighted < 7.0, no score == 10 => DISCARD."""
        data = {"scenes": [_make_scene("UNKNOWN", aes=3, cred=3, imp=3, mem=3, fun=3)]}
        result = self.mod.calculate_averages(data)
        scene = result["scenes"][0]
        self.assertEqual(scene["selection"], "[DISCARD]")

    def test_overall_average_computed(self):
        data = {"scenes": [_make_scene("UNKNOWN", aes=2, cred=4, imp=6, mem=8, fun=10)]}
        result = self.mod.calculate_averages(data)
        scene = result["scenes"][0]
        self.assertAlmostEqual(scene["overall_average"], (2 + 4 + 6 + 8 + 10) / 5)

    def test_empty_scenes(self):
        data = {"scenes": []}
        result = self.mod.calculate_averages(data)
        self.assertEqual(result["scenes"], [])


class TestRankScenes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_rank_order_descending(self):
        data = {
            "scenes": [
                {**_make_scene("UNKNOWN"), "weighted_score": 5.0, "scene_number": 1},
                {**_make_scene("UNKNOWN"), "weighted_score": 9.0, "scene_number": 2},
                {**_make_scene("UNKNOWN"), "weighted_score": 7.0, "scene_number": 3},
            ]
        }
        ranked = self.mod.rank_scenes(data)
        scores = [s["weighted_score"] for s in ranked]
        self.assertEqual(scores, [9.0, 7.0, 5.0])

    def test_rank_empty(self):
        self.assertEqual(self.mod.rank_scenes({"scenes": []}), [])


class TestIdentifyBestShots(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_default_threshold(self):
        data = {
            "scenes": [
                {**_make_scene("UNKNOWN"), "weighted_score": 8.0},
                {**_make_scene("UNKNOWN"), "weighted_score": 6.0},
                {**_make_scene("UNKNOWN"), "weighted_score": 7.5},
            ]
        }
        best = self.mod.identify_best_shots(data)  # default 7.5
        self.assertEqual(len(best), 2)

    def test_custom_threshold(self):
        data = {
            "scenes": [
                {**_make_scene("UNKNOWN"), "weighted_score": 9.0},
                {**_make_scene("UNKNOWN"), "weighted_score": 8.5},
                {**_make_scene("UNKNOWN"), "weighted_score": 7.0},
            ]
        }
        best = self.mod.identify_best_shots(data, threshold=8.5)
        self.assertEqual(len(best), 2)

    def test_none_above_threshold(self):
        data = {"scenes": [{**_make_scene("UNKNOWN"), "weighted_score": 3.0}]}
        self.assertEqual(self.mod.identify_best_shots(data, threshold=5.0), [])


class TestValidateScenes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_all_valid(self):
        data = {"scenes": [_make_scene("UNKNOWN", aes=5, cred=5, imp=5, mem=5, fun=5)]}
        self.assertEqual(self.mod.validate_scenes(data), [])

    def test_incomplete_zero_score(self):
        scene = _make_scene("UNKNOWN", aes=0, cred=5, imp=5, mem=5, fun=5)
        scene["scene_number"] = 3
        data = {"scenes": [scene]}
        self.assertEqual(self.mod.validate_scenes(data), [3])

    def test_incomplete_non_numeric(self):
        scene = _make_scene("UNKNOWN")
        scene["scores"]["aesthetic_beauty"] = "TODO"
        scene["scene_number"] = 7
        data = {"scenes": [scene]}
        self.assertEqual(self.mod.validate_scenes(data), [7])


class TestHelperFunctions(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_get_score_interpretation(self):
        self.assertIn("极致", self.mod.get_score_interpretation(9))
        self.assertIn("极致", self.mod.get_score_interpretation(10))
        self.assertIn("优秀", self.mod.get_score_interpretation(7))
        self.assertIn("良好", self.mod.get_score_interpretation(5))
        self.assertIn("一般", self.mod.get_score_interpretation(3))
        self.assertIn("较差", self.mod.get_score_interpretation(1))

    def test_get_dimension_rating(self):
        self.assertIn("优秀", self.mod.get_dimension_rating(8.5))
        self.assertIn("良好", self.mod.get_dimension_rating(6.5))
        self.assertIn("一般", self.mod.get_dimension_rating(4.5))
        self.assertIn("较差", self.mod.get_dimension_rating(3.0))

    def test_get_emotion_assessment(self):
        self.assertIn("感染力", self.mod.get_emotion_assessment(9.0, 8.0))
        self.assertIn("共情", self.mod.get_emotion_assessment(7.0, 6.0))
        self.assertIn("缺乏", self.mod.get_emotion_assessment(5.0, 4.0))
        self.assertIn("较弱", self.mod.get_emotion_assessment(2.0, 3.0))

    def test_get_story_assessment(self):
        self.assertIn("吸引", self.mod.get_story_assessment(9.0, 8.0))
        self.assertIn("吸引力", self.mod.get_story_assessment(6.5, 6.5))
        self.assertIn("一般", self.mod.get_story_assessment(4.5, 4.5))
        self.assertIn("难以", self.mod.get_story_assessment(2.0, 2.0))


class TestLoadSaveScores(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_round_trip(self):
        data = {"scenes": [_make_scene("TYPE-A Hook")], "video_id": "test123"}
        with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as f:
            json.dump(data, f)
            path = f.name

        loaded = self.mod.load_scores(path)
        self.assertEqual(loaded["video_id"], "test123")

        loaded["video_id"] = "modified"
        self.mod.save_scores(loaded, path)

        reloaded = self.mod.load_scores(path)
        self.assertEqual(reloaded["video_id"], "modified")

        Path(path).unlink()


class TestGenerateDetailedSummary(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_scoring_module()

    def test_generates_file(self):
        data = {
            "scenes": [
                {
                    **_make_scene("TYPE-A Hook", aes=8, cred=7, imp=9, mem=8, fun=7),
                    "weighted_score": 8.2,
                    "selection": "[MUST KEEP]",
                },
                {
                    **_make_scene("UNKNOWN", aes=4, cred=3, imp=3, mem=3, fun=3),
                    "weighted_score": 3.2,
                    "selection": "[DISCARD]",
                },
            ]
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "summary.md"
            self.mod.generate_detailed_summary(data, out)
            self.assertTrue(out.exists())
            content = out.read_text(encoding="utf-8")
            self.assertIn("MUST KEEP", content)
            self.assertIn("DISCARD", content)

    def test_empty_scenes_no_crash(self):
        data = {"scenes": []}
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "summary.md"
            # Should return without writing
            self.mod.generate_detailed_summary(data, out)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
