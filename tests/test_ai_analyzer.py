"""
Tests for ai_analyzer.py

Covers:
- compute_weighted_score: per-type weighting & selection assignment
- JSON extraction from API responses (regex parsing)
- Prompt construction
- Score normalization defaults
- Edge cases: missing fields, malformed JSON
- Mocked API calls via call_vision_api
"""

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ANALYZER_PATH = ROOT / "scripts" / "ai_analyzer.py"


def load_analyzer_module():
    spec = importlib.util.spec_from_file_location("ai_analyzer", ANALYZER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestComputeWeightedScore(unittest.TestCase):
    """Tests for compute_weighted_score()."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_analyzer_module()

    def _analysis(self, type_class, aes=5, cred=5, imp=5, mem=5, fun=5):
        return {
            "type_classification": type_class,
            "scores": {
                "aesthetic_beauty": aes,
                "credibility": cred,
                "impact": imp,
                "memorability": mem,
                "fun_interest": fun,
            },
        }

    # TYPE-A: impact*0.4 + memorability*0.3 + aesthetic*0.2 + fun*0.1
    def test_type_a(self):
        a = self._analysis("TYPE-A Hook", imp=10, mem=8, aes=6, fun=4)
        result = self.mod.compute_weighted_score(a)
        expected = round(10 * 0.4 + 8 * 0.3 + 6 * 0.2 + 4 * 0.1, 2)
        self.assertAlmostEqual(result["weighted_score"], expected)

    # TYPE-B: credibility*0.4 + memorability*0.3 + aesthetic*0.2 + fun*0.1
    def test_type_b(self):
        a = self._analysis("TYPE-B Narrative", cred=9, mem=7, aes=5, fun=3)
        result = self.mod.compute_weighted_score(a)
        expected = round(9 * 0.4 + 7 * 0.3 + 5 * 0.2 + 3 * 0.1, 2)
        self.assertAlmostEqual(result["weighted_score"], expected)

    # TYPE-C: aesthetic*0.5 + impact*0.2 + memorability*0.2 + credibility*0.1
    def test_type_c(self):
        a = self._analysis("TYPE-C Aesthetic", aes=10, imp=6, mem=4, cred=2)
        result = self.mod.compute_weighted_score(a)
        expected = round(10 * 0.5 + 6 * 0.2 + 4 * 0.2 + 2 * 0.1, 2)
        self.assertAlmostEqual(result["weighted_score"], expected)

    # TYPE-D (default else): credibility*0.4 + memorability*0.4 + aesthetic*0.2
    def test_type_d(self):
        a = self._analysis("TYPE-D Commercial", cred=8, mem=7, aes=6)
        result = self.mod.compute_weighted_score(a)
        expected = round(8 * 0.4 + 7 * 0.4 + 6 * 0.2, 2)
        self.assertAlmostEqual(result["weighted_score"], expected)

    # Unknown type falls to TYPE-D branch (else)
    def test_unknown_type_falls_to_else(self):
        a = self._analysis("UNKNOWN", cred=5, mem=5, aes=5)
        result = self.mod.compute_weighted_score(a)
        expected = round(5 * 0.4 + 5 * 0.4 + 5 * 0.2, 2)
        self.assertAlmostEqual(result["weighted_score"], expected)

    # Selection rules
    def test_must_keep_high_weighted(self):
        a = self._analysis("TYPE-A Hook", imp=10, mem=9, aes=8, fun=7)
        result = self.mod.compute_weighted_score(a)
        self.assertEqual(result["selection"], "[MUST KEEP]")

    def test_must_keep_single_10(self):
        a = self._analysis("TYPE-D Commercial", cred=10, mem=1, aes=1)
        result = self.mod.compute_weighted_score(a)
        self.assertEqual(result["selection"], "[MUST KEEP]")

    def test_usable_selection(self):
        # TYPE-D: cred*0.4+mem*0.4+aes*0.2 = 7*0.4+8*0.4+6*0.2 = 2.8+3.2+1.2 = 7.2
        a = self._analysis("TYPE-D Commercial", cred=7, mem=8, aes=6, imp=3, fun=3)
        result = self.mod.compute_weighted_score(a)
        self.assertEqual(result["selection"], "[USABLE]")

    def test_discard_selection(self):
        a = self._analysis("TYPE-A Hook", imp=3, mem=2, aes=1, fun=1)
        result = self.mod.compute_weighted_score(a)
        self.assertEqual(result["selection"], "[DISCARD]")

    def test_default_score_when_missing(self):
        """Missing score keys should default to 5."""
        a = {"type_classification": "TYPE-A Hook", "scores": {}}
        result = self.mod.compute_weighted_score(a)
        expected = round(5 * 0.4 + 5 * 0.3 + 5 * 0.2 + 5 * 0.1, 2)
        self.assertAlmostEqual(result["weighted_score"], expected)


class TestJsonExtraction(unittest.TestCase):
    """Test the regex JSON extraction used in call_vision_api."""

    def test_extract_json_from_markdown_block(self):
        content = """Here is the analysis:
```json
{
  "type_classification": "TYPE-A Hook",
  "description": "test",
  "scores": {"aesthetic_beauty": 8, "credibility": 7, "impact": 9, "memorability": 8, "fun_interest": 7}
}
```
"""
        json_match = re.search(r"\{[\s\S]*\}", content)
        self.assertIsNotNone(json_match)
        parsed = json.loads(json_match.group())
        self.assertEqual(parsed["type_classification"], "TYPE-A Hook")
        self.assertEqual(parsed["scores"]["impact"], 9)

    def test_extract_plain_json(self):
        content = '{"type_classification": "TYPE-B Narrative", "scores": {"aesthetic_beauty": 5}}'
        json_match = re.search(r"\{[\s\S]*\}", content)
        self.assertIsNotNone(json_match)
        parsed = json.loads(json_match.group())
        self.assertEqual(parsed["type_classification"], "TYPE-B Narrative")

    def test_no_json_found(self):
        content = "This response has no JSON at all."
        json_match = re.search(r"\{[\s\S]*\}", content)
        self.assertIsNone(json_match)

    def test_malformed_json(self):
        content = '{"type_classification": "TYPE-A", "scores": {broken}'
        json_match = re.search(r"\{[\s\S]*\}", content)
        self.assertIsNotNone(json_match)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(json_match.group())


class TestPromptConstruction(unittest.TestCase):
    """Test that the user prompt template formats correctly."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_analyzer_module()

    def test_prompt_template_formatting(self):
        prompt = self.mod.SCORING_USER_PROMPT_TEMPLATE.format(
            scene_num=3,
            video_title="Test Video",
            total_scenes=10,
            transcript_info="Some transcript text here",
        )
        self.assertIn("3", prompt)
        self.assertIn("Test Video", prompt)
        self.assertIn("10", prompt)
        self.assertIn("Some transcript text here", prompt)

    def test_prompt_template_empty_transcript(self):
        prompt = self.mod.SCORING_USER_PROMPT_TEMPLATE.format(
            scene_num=1,
            video_title="",
            total_scenes=0,
            transcript_info="",
        )
        # Should not crash with empty values
        self.assertIn("1", prompt)

    def test_system_prompt_contains_scoring_criteria(self):
        sp = self.mod.SCORING_SYSTEM_PROMPT
        self.assertIn("aesthetic_beauty", sp)
        self.assertIn("credibility", sp)
        self.assertIn("impact", sp)
        self.assertIn("memorability", sp)
        self.assertIn("fun_interest", sp)
        self.assertIn("TYPE-A", sp)
        self.assertIn("TYPE-B", sp)
        self.assertIn("TYPE-C", sp)
        self.assertIn("TYPE-D", sp)


class TestCallVisionApiMocked(unittest.TestCase):
    """Test call_vision_api with mocked OpenAI client."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_analyzer_module()

    def test_returns_none_without_api_key(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"\xff\xd8\xff\xe0")  # minimal JPEG header
            frame_path = Path(f.name)
        try:
            result = self.mod.call_vision_api(
                frame_path=frame_path,
                scene_num=1,
                api_key="",
            )
            self.assertIsNone(result)
        finally:
            frame_path.unlink()

    def test_successful_api_call(self):
        """Mock the OpenAI client to return a valid JSON response."""
        response_json = {
            "type_classification": "TYPE-C Aesthetic",
            "description": "Beautiful sunset",
            "visual_summary": "Warm tones",
            "scores": {
                "aesthetic_beauty": 9,
                "credibility": 8,
                "impact": 7,
                "memorability": 6,
                "fun_interest": 5,
            },
            "selection_reasoning": "Great composition",
            "edit_suggestion": "Use as transition",
        }

        mock_message = mock.MagicMock()
        mock_message.content = json.dumps(response_json)
        mock_choice = mock.MagicMock()
        mock_choice.message = mock_message
        mock_response = mock.MagicMock()
        mock_response.choices = [mock_choice]

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
            frame_path = Path(f.name)

        try:
            with mock.patch.dict("sys.modules", {"openai": mock.MagicMock()}):
                # Re-import to get the mocked openai
                mock_openai = mock.MagicMock()
                mock_client = mock.MagicMock()
                mock_client.chat.completions.create.return_value = mock_response
                mock_openai.OpenAI.return_value = mock_client

                with mock.patch.dict("sys.modules", {"openai": mock_openai}):
                    mod = load_analyzer_module()
                    result = mod.call_vision_api(
                        frame_path=frame_path,
                        scene_num=1,
                        api_key="test-key",
                        base_url="https://example.com",
                        model="test-model",
                    )

            self.assertIsNotNone(result)
            self.assertEqual(result["type_classification"], "TYPE-C Aesthetic")
            self.assertEqual(result["scores"]["aesthetic_beauty"], 9)
        finally:
            frame_path.unlink()


class TestTerminology(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_analyzer_module()

    def test_known_terms(self):
        self.assertIn("Hook", self.mod.get_term_chinese("TYPE-A Hook"))
        self.assertIn("Narrative", self.mod.get_term_chinese("TYPE-B Narrative"))

    def test_unknown_term_returns_itself(self):
        self.assertEqual(self.mod.get_term_chinese("something"), "something")


class TestGenerateCompleteReport(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_analyzer_module()

    def test_report_generation(self):
        data = {
            "video_id": "test_vid",
            "url": "https://example.com/video",
            "scenes": [
                {
                    "scene_number": 1,
                    "type_classification": "TYPE-A Hook",
                    "description": "Opening shot",
                    "scores": {
                        "aesthetic_beauty": 8,
                        "credibility": 7,
                        "impact": 9,
                        "memorability": 8,
                        "fun_interest": 7,
                    },
                    "weighted_score": 8.3,
                    "selection": "[MUST KEEP]",
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            scores_path = Path(tmpdir) / "scene_scores.json"
            scores_path.write_text(json.dumps(data), encoding="utf-8")

            report_path = self.mod.generate_complete_report(scores_path)
            self.assertTrue(report_path.exists())
            content = report_path.read_text(encoding="utf-8")
            self.assertIn("test_vid", content)
            self.assertIn("MUST KEEP", content)

    def test_report_empty_scenes(self):
        data = {"video_id": "empty", "url": "", "scenes": []}
        with tempfile.TemporaryDirectory() as tmpdir:
            scores_path = Path(tmpdir) / "scene_scores.json"
            scores_path.write_text(json.dumps(data), encoding="utf-8")
            result = self.mod.generate_complete_report(scores_path)
            # Returns scores_path when no scenes
            self.assertEqual(result, scores_path)

    def test_report_no_scored_scenes(self):
        data = {
            "video_id": "unscored",
            "url": "",
            "scenes": [
                {"scene_number": 1, "type_classification": "TYPE-A"}
                # No weighted_score key
            ],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            scores_path = Path(tmpdir) / "scene_scores.json"
            scores_path.write_text(json.dumps(data), encoding="utf-8")
            result = self.mod.generate_complete_report(scores_path)
            self.assertEqual(result, scores_path)


if __name__ == "__main__":
    unittest.main()
