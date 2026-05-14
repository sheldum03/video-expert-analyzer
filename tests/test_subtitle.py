"""
Tests for extract_subtitle_funasr.py and fetch_bilibili_subtitle.py

Covers:
- SRT timestamp formatting
- BV ID extraction from URLs and filenames
- Subtitle text splitting by punctuation with timestamps
- smart_subtitle_extraction fallback ordering
- check_embedded_subtitle mocked behavior
- _format_time_hms helper
- Bilibili subtitle fetch script: _format_srt_timestamp, extract_bvid
"""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SUBTITLE_PATH = ROOT / "scripts" / "extract_subtitle_funasr.py"
BILIBILI_PATH = ROOT / "scripts" / "fetch_bilibili_subtitle.py"


def load_subtitle_module():
    spec = importlib.util.spec_from_file_location("extract_subtitle_funasr", SUBTITLE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_bilibili_module():
    spec = importlib.util.spec_from_file_location("fetch_bilibili_subtitle", BILIBILI_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestFormatTimestamp(unittest.TestCase):
    """Tests for format_timestamp() in extract_subtitle_funasr."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_subtitle_module()

    def test_zero(self):
        self.assertEqual(self.mod.format_timestamp(0), "00:00:00,000")

    def test_integer_seconds(self):
        self.assertEqual(self.mod.format_timestamp(5), "00:00:05,000")

    def test_fractional(self):
        self.assertEqual(self.mod.format_timestamp(1.5), "00:00:01,500")

    def test_minutes(self):
        self.assertEqual(self.mod.format_timestamp(65.25), "00:01:05,250")

    def test_hours(self):
        self.assertEqual(self.mod.format_timestamp(3723.5), "01:02:03,500")

    def test_large_value(self):
        result = self.mod.format_timestamp(7200)
        self.assertEqual(result, "02:00:00,000")


class TestFormatTimeHms(unittest.TestCase):
    """Tests for _format_time_hms()."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_subtitle_module()

    def test_zero(self):
        self.assertEqual(self.mod._format_time_hms(0), "00:00:00")

    def test_seconds(self):
        self.assertEqual(self.mod._format_time_hms(45), "00:00:45")

    def test_minutes(self):
        self.assertEqual(self.mod._format_time_hms(125), "00:02:05")

    def test_hours(self):
        self.assertEqual(self.mod._format_time_hms(3661), "01:01:01")


class TestExtractBvid(unittest.TestCase):
    """Tests for extract_bvid() in extract_subtitle_funasr."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_subtitle_module()

    def test_from_url(self):
        self.assertEqual(
            self.mod.extract_bvid("https://www.bilibili.com/video/BV1vdZ6BJEcQ/"),
            "BV1vdZ6BJEcQ",
        )

    def test_from_url_with_params(self):
        self.assertEqual(
            self.mod.extract_bvid("https://www.bilibili.com/video/BV1vdZ6BJEcQ?spm=123"),
            "BV1vdZ6BJEcQ",
        )

    def test_from_filename(self):
        self.assertEqual(
            self.mod.extract_bvid("BV1vdZ6BJEcQ.mp4"),
            "BV1vdZ6BJEcQ",
        )

    def test_no_bvid(self):
        self.assertEqual(self.mod.extract_bvid("https://youtube.com/watch?v=abc"), "")

    def test_empty_string(self):
        self.assertEqual(self.mod.extract_bvid(""), "")

    def test_bvid_in_path(self):
        self.assertEqual(
            self.mod.extract_bvid("/some/path/BV1ab4y1Z7eC_video.mp4"),
            "BV1ab4y1Z7eC",
        )


class TestSplitTextByPunctuation(unittest.TestCase):
    """Tests for _split_text_by_punctuation()."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_subtitle_module()

    def test_single_sentence(self):
        text = "Hello world"
        timestamps = [[0, 500], [500, 1000]]
        result = self.mod._split_text_by_punctuation(text, timestamps)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["text"], "Hello world")

    def test_split_on_period(self):
        text = "First sentence。Second sentence"
        # Create timestamps for each character
        ts = [[i * 100, (i + 1) * 100] for i in range(len(text))]
        result = self.mod._split_text_by_punctuation(text, ts)
        self.assertEqual(len(result), 2)

    def test_split_on_question_mark(self):
        text = "What is this？This is that"
        ts = [[i * 100, (i + 1) * 100] for i in range(len(text))]
        result = self.mod._split_text_by_punctuation(text, ts)
        self.assertEqual(len(result), 2)

    def test_split_on_exclamation(self):
        text = "Amazing！Wonderful"
        ts = [[i * 100, (i + 1) * 100] for i in range(len(text))]
        result = self.mod._split_text_by_punctuation(text, ts)
        self.assertEqual(len(result), 2)

    def test_comma_does_not_split_short(self):
        """Commas only split when text > 25 chars."""
        text = "Short，text"
        ts = [[i * 100, (i + 1) * 100] for i in range(len(text))]
        result = self.mod._split_text_by_punctuation(text, ts)
        # Short text should NOT be split by comma
        self.assertEqual(len(result), 1)

    def test_comma_splits_long_text(self):
        """Commas split when accumulated chars > 25."""
        text = "A" * 26 + "，" + "B" * 10
        ts = [[i * 100, (i + 1) * 100] for i in range(len(text))]
        result = self.mod._split_text_by_punctuation(text, ts)
        self.assertEqual(len(result), 2)

    def test_empty_text(self):
        result = self.mod._split_text_by_punctuation("", [])
        self.assertEqual(result, [])

    def test_timestamps_mapped_correctly(self):
        text = "AB。CD"
        ts = [[0, 1000], [1000, 2000], [2000, 3000], [3000, 4000], [4000, 5000]]
        result = self.mod._split_text_by_punctuation(text, ts)
        self.assertEqual(len(result), 2)
        # First sentence starts at 0
        self.assertEqual(result[0]["start_ms"], 0)
        # Second sentence should have later timestamps
        self.assertGreater(result[1]["start_ms"], 0)


class TestCheckEmbeddedSubtitle(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mod = load_subtitle_module()

    def test_subtitle_found(self):
        """Mock ffprobe to return a subtitle stream."""
        ffprobe_output = json.dumps({
            "streams": [
                {"codec_type": "video"},
                {"codec_type": "audio"},
                {"codec_type": "subtitle", "codec_name": "subrip"},
            ]
        })

        with mock.patch("subprocess.run") as mock_run:
            # ffprobe call
            mock_ffprobe = mock.MagicMock()
            mock_ffprobe.stdout = ffprobe_output

            # ffmpeg call
            mock_ffmpeg = mock.MagicMock()

            mock_run.side_effect = [mock_ffprobe, mock_ffmpeg]

            has_sub, result = self.mod.check_embedded_subtitle("/fake/video.mp4")
            self.assertTrue(has_sub)
            self.assertIn("_embedded.srt", result)

    def test_no_subtitle_stream(self):
        ffprobe_output = json.dumps({
            "streams": [
                {"codec_type": "video"},
                {"codec_type": "audio"},
            ]
        })

        with mock.patch("subprocess.run") as mock_run:
            mock_result = mock.MagicMock()
            mock_result.stdout = ffprobe_output
            mock_run.return_value = mock_result

            has_sub, result = self.mod.check_embedded_subtitle("/fake/video.mp4")
            self.assertFalse(has_sub)


class TestSmartSubtitleExtraction(unittest.TestCase):
    """Test the fallback ordering in smart_subtitle_extraction."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_subtitle_module()

    def test_bilibili_api_first(self):
        """When BV ID is found and bilibili API succeeds, mode should be 'bilibili_api'."""
        with mock.patch.object(self.mod, "extract_bvid", return_value="BV1234567890"), \
             mock.patch.object(self.mod, "get_bilibili_subtitle", return_value=True):
            success, mode = self.mod.smart_subtitle_extraction(
                "/fake/video.mp4", "/fake/output.srt", "https://bilibili.com/video/BV1234567890"
            )
            self.assertTrue(success)
            self.assertEqual(mode, "bilibili_api")

    def test_embedded_subtitle_second(self):
        """When BV ID fails but embedded subtitle exists."""
        with mock.patch.object(self.mod, "extract_bvid", return_value=""), \
             mock.patch.object(self.mod, "check_embedded_subtitle",
                               return_value=(True, "/fake/embedded.srt")), \
             mock.patch("shutil.copy"):
            success, mode = self.mod.smart_subtitle_extraction(
                "/fake/video.mp4", "/fake/output.srt"
            )
            self.assertTrue(success)
            self.assertEqual(mode, "embedded")

    def test_all_fail(self):
        """When all methods fail, returns (False, 'failed')."""
        with mock.patch.object(self.mod, "extract_bvid", return_value=""), \
             mock.patch.object(self.mod, "check_embedded_subtitle",
                               return_value=(False, "no subtitle")), \
             mock.patch.object(self.mod, "capture_frame", return_value=""), \
             mock.patch.object(self.mod, "extract_with_funasr", return_value=False):
            success, mode = self.mod.smart_subtitle_extraction(
                "/fake/video.mp4", "/fake/output.srt"
            )
            self.assertFalse(success)
            self.assertEqual(mode, "failed")

    def test_funasr_fallback(self):
        """When embedded and OCR fail, FunASR should be tried."""
        with mock.patch.object(self.mod, "extract_bvid", return_value=""), \
             mock.patch.object(self.mod, "check_embedded_subtitle",
                               return_value=(False, "no sub")), \
             mock.patch.object(self.mod, "capture_frame", return_value=""), \
             mock.patch.object(self.mod, "extract_with_funasr", return_value=True):
            success, mode = self.mod.smart_subtitle_extraction(
                "/fake/video.mp4", "/fake/output.srt"
            )
            self.assertTrue(success)
            self.assertEqual(mode, "funasr")

    def test_ocr_path(self):
        """When OCR detects burned subtitle and extraction succeeds."""
        with mock.patch.object(self.mod, "extract_bvid", return_value=""), \
             mock.patch.object(self.mod, "check_embedded_subtitle",
                               return_value=(False, "no sub")), \
             mock.patch.object(self.mod, "capture_frame", return_value="/tmp/frame.jpg"), \
             mock.patch.object(self.mod, "check_burned_subtitle", return_value=True), \
             mock.patch.object(self.mod, "extract_burned_subtitle_ocr", return_value=True), \
             mock.patch("os.unlink"):
            success, mode = self.mod.smart_subtitle_extraction(
                "/fake/video.mp4", "/fake/output.srt"
            )
            self.assertTrue(success)
            self.assertEqual(mode, "ocr")


class TestBilibiliModule(unittest.TestCase):
    """Tests for fetch_bilibili_subtitle.py standalone functions."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_bilibili_module()

    def test_extract_bvid_from_url(self):
        self.assertEqual(
            self.mod.extract_bvid("https://www.bilibili.com/video/BV1vdZ6BJEcQ/"),
            "BV1vdZ6BJEcQ",
        )

    def test_extract_bvid_direct(self):
        self.assertEqual(self.mod.extract_bvid("BV1vdZ6BJEcQ"), "BV1vdZ6BJEcQ")

    def test_extract_bvid_no_match(self):
        self.assertEqual(self.mod.extract_bvid("not a bvid"), "")

    def test_format_srt_timestamp(self):
        self.assertEqual(self.mod._format_srt_timestamp(0), "00:00:00,000")
        self.assertEqual(self.mod._format_srt_timestamp(65.5), "00:01:05,500")
        self.assertEqual(self.mod._format_srt_timestamp(3723.5), "01:02:03,500")

    def test_parse_netscape_cookies(self):
        """Test Netscape cookie file parsing."""
        cookie_content = (
            "# Netscape HTTP Cookie File\n"
            ".bilibili.com\tTRUE\t/\tFALSE\t0\tSESSDATA\ttest_session_value\n"
            ".bilibili.com\tTRUE\t/\tFALSE\t0\tbili_jct\ttest_jct_value\n"
            ".example.com\tTRUE\t/\tFALSE\t0\tother\tvalue\n"
        )
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(cookie_content)
            path = f.name

        try:
            cookies = self.mod._parse_netscape_cookies(path, ".bilibili.com")
            self.assertEqual(cookies["SESSDATA"], "test_session_value")
            self.assertEqual(cookies["bili_jct"], "test_jct_value")
            # .example.com cookie should be excluded
            self.assertNotIn("other", cookies)
        finally:
            os.unlink(path)

    def test_parse_netscape_cookies_no_filter(self):
        cookie_content = ".example.com\tTRUE\t/\tFALSE\t0\tkey\tval\n"
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(cookie_content)
            path = f.name

        try:
            cookies = self.mod._parse_netscape_cookies(path)
            self.assertEqual(cookies["key"], "val")
        finally:
            os.unlink(path)


class TestSRTParsing(unittest.TestCase):
    """Test reading and parsing SRT content (simulating pipeline transcription step)."""

    def test_parse_srt_lines(self):
        """Simulate the SRT parsing logic used in pipeline's _step_transcription."""
        srt_content = (
            "1\n"
            "00:00:01,000 --> 00:00:03,000\n"
            "Hello world\n"
            "\n"
            "2\n"
            "00:00:04,000 --> 00:00:06,000\n"
            "Second line\n"
            "\n"
        )
        lines = srt_content.split("\n")
        texts = []
        for line in lines:
            line = line.strip()
            if line and not line.isdigit() and "-->" not in line:
                texts.append(line)

        self.assertEqual(texts, ["Hello world", "Second line"])
        full_text = " ".join(texts)
        self.assertEqual(full_text, "Hello world Second line")

    def test_parse_empty_srt(self):
        lines = "".split("\n")
        texts = []
        for line in lines:
            line = line.strip()
            if line and not line.isdigit() and "-->" not in line:
                texts.append(line)
        self.assertEqual(texts, [])

    def test_dedup_adjacent_identical(self):
        """Simulating subtitle merge/dedup for OCR-extracted subtitles
        where consecutive frames may produce identical text."""
        subtitles = [
            {"text": "Hello", "start": "00:00:00,000", "end": "00:00:02,000"},
            {"text": "Hello", "start": "00:00:02,000", "end": "00:00:04,000"},
            {"text": "World", "start": "00:00:04,000", "end": "00:00:06,000"},
            {"text": "World", "start": "00:00:06,000", "end": "00:00:08,000"},
            {"text": "!", "start": "00:00:08,000", "end": "00:00:10,000"},
        ]

        # Simple dedup: merge consecutive identical texts
        deduped = []
        for sub in subtitles:
            if deduped and deduped[-1]["text"] == sub["text"]:
                deduped[-1]["end"] = sub["end"]
            else:
                deduped.append(dict(sub))

        self.assertEqual(len(deduped), 3)
        self.assertEqual(deduped[0]["text"], "Hello")
        self.assertEqual(deduped[0]["end"], "00:00:04,000")
        self.assertEqual(deduped[1]["text"], "World")
        self.assertEqual(deduped[2]["text"], "!")


if __name__ == "__main__":
    unittest.main()
