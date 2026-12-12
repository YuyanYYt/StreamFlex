"""Exercise local cover selection without starting the model or writing a media file."""
from io import BytesIO
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import av
from fastapi.testclient import TestClient
import numpy as np
from PIL import Image

from app import main, poster
from app.story_media import AgentInputError


def clip(*, rotate=False, black=False, count=8, rate=25, two_scenes=False):
    data = BytesIO()
    with av.open(data, "w", format="mp4") as output:
        stream = output.add_stream("libx264", rate=rate)
        stream.width, stream.height, stream.pix_fmt = 160, 96, "yuv420p"
        stream.options = {"g": "250", "keyint_min": "250", "sc_threshold": "0"}
        if rotate:
            stream.set_display_rotation(90)
        for n in range(count):
            pixels = np.zeros((96, 160, 3), dtype=np.uint8)
            if two_scenes and n < count // 2:
                pixels[8:-8, :80] = [25, 90, 150]
                pixels[8:-8, 80:] = [230, 165, 100]
            elif not black and count // 2 <= n:
                pixels[8:-8, :80] = [230, 165, 100]
                pixels[8:-8, 80:] = [25, 90, 150]
            for packet in stream.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
    return data.getvalue()


class VideoPosterTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, AGENT_INTERNAL_TOKEN="internal"))
        self.client = TestClient(main.app, headers={"X-Agent-Token": "internal"})
        self.addCleanup(self.client.close)

    def from_memory(self, data):
        self.enterContext(patch.object(poster, "story_source", return_value="fixture.mp4"))
        self.enterContext(patch.object(poster, "open_media", side_effect=lambda _: av.open(BytesIO(data))))

    def test_short_clip_skips_black_intro_trims_bars_and_serves_jpeg_bytes(self):
        self.from_memory(clip())
        result = self.client.post("/video/poster", json={"local_path": "fixture.mp4", "video_url": ""})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["content-type"], "image/jpeg")
        self.assertLessEqual(len(result.content), 2 * 1024 * 1024)
        with Image.open(BytesIO(result.content)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (160, 80))
            self.assertGreater(image.getpixel((20, 20))[0], 200)

    @unittest.skipUnless(hasattr(av.video.stream.VideoStream, "set_display_rotation"), "requires a rotation encoder")
    def test_single_rotated_frame_preserves_orientation(self):
        self.from_memory(clip(rotate=True, count=1))
        data = poster.generate_poster("fixture.mp4", highlights=[
            dict(startSeconds=0, endSeconds=0.04, title="竖屏特写"),
        ])
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.size, (80, 160))
            self.assertGreater(image.getpixel((20, 130))[0], 200)

    def test_long_gop_advances_past_black_keyframe(self):
        self.from_memory(clip(count=120, rate=10))
        with Image.open(BytesIO(poster.generate_poster("fixture.mp4"))) as image:
            self.assertEqual(image.size, (160, 80))

    def test_same_video_different_story_subjects_select_different_scenes(self):
        self.from_memory(clip(count=120, rate=10, two_scenes=True))
        highlights = [
            {"startSeconds": 2, "endSeconds": 5, "title": "深海潜航", "reason": "潜水员在海底寻找宝藏"},
            {"startSeconds": 7, "endSeconds": 10, "title": "沙漠追逐", "reason": "车队在沙丘中追逐"},
        ]
        for subject, expected_red in [("深海潜航 潜水员寻找宝藏", False), ("沙漠追逐 沙丘车队", True)]:
            with self.subTest(subject=subject):
                response = self.client.post("/video/poster", json={
                    "localPath": "fixture.mp4", "summary": subject, "highlights": highlights,
                })
                self.assertEqual(response.status_code, 200)
                with Image.open(BytesIO(response.content)) as image:
                    self.assertEqual(image.getpixel((20, 20))[0] > 200, expected_red)

    def test_ai_nomination_breaks_tie_and_unusable_scene_falls_back_to_the_video(self):
        highlights = [
            dict(startSeconds=3, endSeconds=5, title="雪山"),
            dict(startSeconds=7, endSeconds=9, title="雪山", posterCandidate=True),
        ]
        self.assertEqual(poster._ranked_windows(12, "雪山", highlights, [])[0], (7, 9))
        self.from_memory(clip(count=120, rate=10))
        data = poster.generate_poster("fixture.mp4", highlights=highlights[:1])
        self.assertTrue(data.startswith(bytes.fromhex("ffd8ff")))

    def test_chapter_only_outline_avoids_spoilers_and_credits(self):
        chapters = [
            dict(startSeconds=0, endSeconds=2, title="片头字幕", summary="深海潜航 海底宝藏"),
            dict(startSeconds=3, endSeconds=5, title="潜水员出发", summary="船员启航"),
            dict(startSeconds=5, endSeconds=8, title="深海潜航", summary="发现海底宝藏"),
            dict(startSeconds=8, endSeconds=12, title="海底宝藏结局", summary="深海潜航真相大白"),
        ]
        self.assertEqual(poster._ranked_windows(12, "深海潜航 海底宝藏", [], chapters)[0], (5, 8))

    def test_story_sampling_stays_inside_window_even_with_distant_keyframe(self):
        data = clip(count=200, rate=10, two_scenes=True)
        with av.open(BytesIO(data)) as source:
            frames = list(poster._scene_frames(source, source.streams.video[0], 13.15, 15.85))
        self.assertEqual(len(frames), 3)
        self.assertTrue(all(13.15 <= frame.time < 15.85 for frame in frames))
        self.assertEqual(len({frame.pts for frame in frames}), 3)

    def test_black_highlight_tries_the_next_analyzed_scene(self):
        self.from_memory(clip(count=120, rate=10))
        with patch.object(poster, "_candidates", side_effect=AssertionError("ignored the AI outline")):
            result = poster.generate_poster("fixture.mp4", summary="深海潜航", highlights=[
                dict(start_seconds=1, end_seconds=5, title="深海潜航", reason=""),
            ], chapters=[dict(start_seconds=6, end_seconds=9, title="队员出发", summary="船员启航")])
        self.assertTrue(result.startswith(b"\xff\xd8\xff"))

    def test_out_of_range_analysis_falls_back_to_automatic_sampling(self):
        self.from_memory(clip())
        data = poster.generate_poster("fixture.mp4", highlights=[
            dict(startSeconds=200, endSeconds=202, title="另一版本的看点"),
        ])
        self.assertTrue(data.startswith(b"\xff\xd8\xff"))

    def test_defocus_penalty_prefers_a_clear_subject_at_equal_brightness(self):
        from PIL import ImageFilter
        y, x = np.indices((360, 640))
        sharp = Image.fromarray(np.where((x // 12 + y // 12) % 2, 200, 50).astype(np.uint8)).convert("RGB")
        blurred = sharp.filter(ImageFilter.GaussianBlur(2.5))
        self.assertGreater(poster._score(av.VideoFrame.from_image(sharp)),
                           poster._score(av.VideoFrame.from_image(blurred)) + 0.5)

    def test_all_black_yields_a_manual_fallback(self):
        self.from_memory(clip(black=True))
        response = self.client.post("/video/poster", json={"localPath": "fixture.mp4"})
        self.assertEqual(response.status_code, 422)
        self.assertIn("封面", response.json()["detail"])

    def test_auth_source_validation_and_path_restrictions(self):
        payload = {"localPath": str(Path(__file__).resolve())}
        denied = self.client.post("/video/poster", json=payload, headers={"X-Agent-Token": "wrong"})
        self.assertEqual(denied.status_code, 401)
        for data in ({}, payload, {**payload, "videoUrl": "https://example.test/sample.mp4"}):
            with self.subTest(data=data):
                self.assertEqual(self.client.post("/video/poster", json=data).status_code, 422)

    def test_missing_remote_version_does_not_trigger_a_download(self):
        with patch("app.story_media._remote_source") as download, self.assertRaises(AgentInputError):
            poster.generate_poster(video_url="https://example.test/video.mp4", source_sha256="f" * 64)
        download.assert_not_called()
