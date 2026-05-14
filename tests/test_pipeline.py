"""
Tests for pipeline_enhanced.py

Covers:
- _extract_video_id: URL detection for Bilibili, YouTube, Douyin
- sanitize_filename: illegal chars, whitespace, length truncation
- generate_folder_name: author + title formatting, length limits
- load_config / save_config: round-trip persistence
- _format_timestamp: seconds to SRT format
- _funasr_to_segments: FunASR result conversion
- VideoAnalysisPipeline initialization
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_PATH = ROOT / "scripts" / "pipeline_enhanced.py"


def load_pipeline_module():
    spec = importlib.util.spec_from_file_location("pipeline_enhanced", PIPELINE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestExtractVideoId(unittest.TestCase):
    """Tests for VideoAnalysisPipeline._extract_video_id()."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def _extract(self, url):
        """Create a minimal pipeline to access _extract_video_id (it's a method)."""
        # _extract_video_id is an instance method but only uses self for nothing,
        # so we can call it on a mock or create a temporary pipeline.
        # Since the constructor does a lot, we call the static-like method directly.
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(self.mod, "get_video_info",
                                   return_value={"success": False, "title": "", "uploader": ""}):
                with mock.patch.object(self.mod.DouyinDownloader, "is_douyin_url", return_value=False):
                    pipeline = self.mod.VideoAnalysisPipeline(url, tmpdir)
                    return pipeline.video_id

    def test_bilibili_standard(self):
        vid = self._extract("https://www.bilibili.com/video/BV1ab4y1Z7eC/")
        self.assertEqual(vid, "BV1ab4y1Z7eC")

    def test_bilibili_with_params(self):
        vid = self._extract("https://www.bilibili.com/video/BV1ab4y1Z7eC?spm_id_from=333.337")
        self.assertEqual(vid, "BV1ab4y1Z7eC")

    def test_youtube_standard(self):
        vid = self._extract("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10")
        self.assertEqual(vid, "dQw4w9WgXcQ")

    def test_youtube_short(self):
        vid = self._extract("https://youtu.be/dQw4w9WgXcQ?si=abc")
        self.assertEqual(vid, "dQw4w9WgXcQ")

    def test_douyin_video_path(self):
        vid = self._extract("https://www.douyin.com/video/7123456789012345678")
        self.assertEqual(vid, "7123456789012345678")

    def test_douyin_modal_id(self):
        vid = self._extract("https://www.douyin.com/discover?modal_id=7123456789012345678")
        self.assertEqual(vid, "7123456789012345678")

    def test_douyin_short_link_hashed(self):
        vid = self._extract("https://v.douyin.com/iRsNxxx/")
        self.assertTrue(vid.startswith("douyin_"))
        self.assertEqual(len(vid), len("douyin_") + 12)

    def test_unknown_url_timestamp_fallback(self):
        vid = self._extract("https://example.com/some-video")
        self.assertTrue(vid.startswith("video_"))


class TestSanitizeFilename(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def test_removes_illegal_chars(self):
        result = self.mod.sanitize_filename('file*name?with:bad<chars>"here|now')
        self.assertNotIn("*", result)
        self.assertNotIn("?", result)
        self.assertNotIn(":", result)
        self.assertNotIn("<", result)
        self.assertNotIn(">", result)
        self.assertNotIn('"', result)
        self.assertNotIn("|", result)

    def test_collapses_whitespace(self):
        result = self.mod.sanitize_filename("hello    world   test")
        self.assertEqual(result, "hello world test")

    def test_truncates_at_max_length(self):
        long_name = "a" * 100
        result = self.mod.sanitize_filename(long_name, max_length=50)
        self.assertLessEqual(len(result), 50)

    def test_strips_whitespace(self):
        result = self.mod.sanitize_filename("  hello  ")
        self.assertEqual(result, "hello")

    def test_empty_string(self):
        result = self.mod.sanitize_filename("")
        self.assertEqual(result, "")

    def test_backslash_removal(self):
        result = self.mod.sanitize_filename("path\\to\\file")
        self.assertNotIn("\\", result)


class TestGenerateFolderName(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def test_with_author_and_title(self):
        info = {"title": "My Video", "uploader": "Author"}
        result = self.mod.generate_folder_name(info, "vid123")
        self.assertEqual(result, "[Author] My Video")

    def test_title_only(self):
        info = {"title": "My Video", "uploader": ""}
        result = self.mod.generate_folder_name(info, "vid123")
        self.assertEqual(result, "My Video")

    def test_no_title_uses_video_id(self):
        info = {"title": "", "uploader": "Author"}
        result = self.mod.generate_folder_name(info, "vid123")
        self.assertEqual(result, "vid123")

    def test_long_name_truncated(self):
        info = {"title": "A" * 100, "uploader": "Author"}
        result = self.mod.generate_folder_name(info, "vid123", max_length=60)
        self.assertLessEqual(len(result), 60)

    def test_channel_fallback(self):
        info = {"title": "Video", "uploader": "", "channel": "ChannelName"}
        result = self.mod.generate_folder_name(info, "vid123")
        self.assertEqual(result, "[ChannelName] Video")


class TestConfigLoadSave(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def test_save_and_load_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            config_file = config_dir / "config.json"

            # Temporarily patch the module-level constants
            with mock.patch.object(self.mod, "CONFIG_DIR", config_dir), \
                 mock.patch.object(self.mod, "CONFIG_FILE", config_file):
                config = {"output_base_dir": "/tmp/test", "first_run": False}
                self.mod.save_config(config)
                self.assertTrue(config_file.exists())

                loaded = self.mod.load_config()
                self.assertEqual(loaded["output_base_dir"], "/tmp/test")
                self.assertFalse(loaded["first_run"])

    def test_load_creates_default_on_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            config_file = config_dir / "config.json"

            with mock.patch.object(self.mod, "CONFIG_DIR", config_dir), \
                 mock.patch.object(self.mod, "CONFIG_FILE", config_file):
                config = self.mod.load_config()
                self.assertTrue(config["first_run"])
                self.assertIn("video-analysis", config["output_base_dir"])
                # Config file should now exist
                self.assertTrue(config_file.exists())


class TestFormatTimestamp(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def _format(self, seconds):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(self.mod, "get_video_info",
                                   return_value={"success": False, "title": "", "uploader": ""}):
                with mock.patch.object(self.mod.DouyinDownloader, "is_douyin_url", return_value=False):
                    pipeline = self.mod.VideoAnalysisPipeline("https://example.com/v", tmpdir)
                    return pipeline._format_timestamp(seconds)

    def test_zero(self):
        self.assertEqual(self._format(0), "00:00:00,000")

    def test_fractional_seconds(self):
        self.assertEqual(self._format(1.5), "00:00:01,500")

    def test_minutes(self):
        self.assertEqual(self._format(125.75), "00:02:05,750")

    def test_hours(self):
        self.assertEqual(self._format(3661.123), "01:01:01,123")


class TestFunasrToSegments(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def test_sentence_info_mode(self):
        funasr_result = [
            {
                "text": "Hello world",
                "sentence_info": [
                    {"text": "Hello", "start": 0, "end": 1000},
                    {"text": "world", "start": 1000, "end": 2000},
                ],
            }
        ]
        segments = self.mod.VideoAnalysisPipeline._funasr_to_segments(funasr_result)
        self.assertEqual(len(segments), 2)
        self.assertAlmostEqual(segments[0]["start"], 0.0)
        self.assertAlmostEqual(segments[0]["end"], 1.0)
        self.assertEqual(segments[0]["text"], "Hello")

    def test_text_only_mode(self):
        funasr_result = [{"text": "No timestamps available"}]
        segments = self.mod.VideoAnalysisPipeline._funasr_to_segments(funasr_result)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0]["text"], "No timestamps available")
        self.assertEqual(segments[0]["start"], 0.0)

    def test_empty_result(self):
        segments = self.mod.VideoAnalysisPipeline._funasr_to_segments([])
        self.assertEqual(segments, [])

    def test_empty_text_skipped(self):
        funasr_result = [{"text": ""}]
        segments = self.mod.VideoAnalysisPipeline._funasr_to_segments(funasr_result)
        self.assertEqual(segments, [])

    def test_timestamp_mode(self):
        funasr_result = [
            {
                "text": "Hello world!",
                "timestamp": [[0, 500], [500, 1000], [1000, 1500],
                              [1500, 2000], [2000, 2500], [2500, 3000],
                              [3000, 3500], [3500, 4000], [4000, 4500],
                              [4500, 5000], [5000, 5500], [5500, 6000]],
            }
        ]
        segments = self.mod.VideoAnalysisPipeline._funasr_to_segments(funasr_result)
        self.assertGreater(len(segments), 0)
        # All segments should have text
        for seg in segments:
            self.assertTrue(seg["text"].strip())


class TestPipelineInitialization(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def test_pipeline_creates_output_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "new_dir"
            with mock.patch.object(self.mod, "get_video_info",
                                   return_value={"success": True, "title": "Test", "uploader": "Author"}):
                with mock.patch.object(self.mod.DouyinDownloader, "is_douyin_url", return_value=False):
                    pipeline = self.mod.VideoAnalysisPipeline(
                        "https://www.bilibili.com/video/BV1test1234/", str(output)
                    )
                    self.assertTrue(pipeline.video_output_dir.exists())
                    self.assertEqual(pipeline.video_id, "BV1test1234")
                    self.assertIn("Author", pipeline.folder_name)

    def test_pipeline_results_initialized(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(self.mod, "get_video_info",
                                   return_value={"success": False, "title": "", "uploader": ""}):
                with mock.patch.object(self.mod.DouyinDownloader, "is_douyin_url", return_value=False):
                    pipeline = self.mod.VideoAnalysisPipeline("https://example.com/v", tmpdir)
                    self.assertEqual(pipeline.results["status"], "initialized")
                    self.assertEqual(pipeline.results["steps_completed"], [])


class TestURLDetection(unittest.TestCase):
    """Integration-level tests for URL type detection in _extract_video_id."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_pipeline_module()

    def _extract(self, url):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(self.mod, "get_video_info",
                                   return_value={"success": False, "title": "", "uploader": ""}):
                with mock.patch.object(self.mod.DouyinDownloader, "is_douyin_url", return_value=False):
                    pipeline = self.mod.VideoAnalysisPipeline(url, tmpdir)
                    return pipeline.video_id

    def test_bilibili_multiple_formats(self):
        urls = [
            "https://www.bilibili.com/video/BV1234567890/",
            "https://bilibili.com/video/BV1234567890?t=5",
            "https://m.bilibili.com/video/BV1234567890",
        ]
        for url in urls:
            vid = self._extract(url)
            self.assertEqual(vid, "BV1234567890", f"Failed for URL: {url}")

    def test_youtube_multiple_formats(self):
        urls_and_expected = [
            ("https://www.youtube.com/watch?v=abc123def45", "abc123def45"),
            ("https://youtu.be/abc123def45", "abc123def45"),
            ("https://youtube.com/watch?v=abc123def45&list=PL", "abc123def45"),
        ]
        for url, expected in urls_and_expected:
            vid = self._extract(url)
            self.assertEqual(vid, expected, f"Failed for URL: {url}")


if __name__ == "__main__":
    unittest.main()
