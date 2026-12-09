"""Exercise real decoding across a long GOP, including a valid zero timestamp."""

import base64
import io
import unittest
import uuid
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from PIL import Image

from app.agent import VideoFrameTool
from app.story_media import AgentInputError
from app.models import VideoAnalysisRequest
from pydantic import ValidationError


class VideoDecodeSamplingTests(unittest.TestCase):
    def test_analysis_uses_exactly_one_source(self):
        values = {"title": "Fixture", "media_id": "fixture"}
        for sources in ({}, {"local_path": "source.mp4", "video_url": "https://example.com/source.mp4"}):
            with self.subTest(sources=sources), self.assertRaises(ValidationError):
                VideoAnalysisRequest(**values, **sources)
        remote = VideoAnalysisRequest(**values, local_path=" ", video_url="https://example.com/source.mp4")
        self.assertEqual(remote.local_path, "")

    def test_sampling_advances_past_zero_timestamp_keyframe(self):
        # Keep the generated clip for inspection; no automatic artifact cleanup.
        output = Path(__file__).resolve().parents[1] / "test-artifacts" / str(uuid.uuid4())
        output.mkdir(parents=True)
        clip = output / "long-gop.mp4"
        with av.open(str(clip), "w") as container:
            stream = container.add_stream("libx264", rate=10)
            stream.width, stream.height, stream.pix_fmt = 160, 96, "yuv420p"
            stream.options = {"g": "250", "keyint_min": "250", "sc_threshold": "0"}
            for index in range(100):
                pixels = np.full((96, 160, 3), index * 2, dtype=np.uint8)
                frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
                frame.pts = index
                frame.time_base = Fraction(1, 10)
                for packet in stream.encode(frame):
                    container.mux(packet)
            for packet in stream.encode():
                container.mux(packet)

        tool = VideoFrameTool([output], 8, 120, 15)
        self.assertEqual(tool.resolve_safe_path(str(clip)), clip.resolve())
        with self.assertRaises(AgentInputError):
            VideoFrameTool([], 8, 120, 15).resolve_safe_path(str(clip))
        sampled = tool.sample(clip)
        self.assertEqual(8, len(sampled))
        means = [
            float(np.asarray(Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[1])))).mean())
            for _, data in sampled
        ]
        self.assertTrue(all(a < b for a, b in zip(means, means[1:])), means)
        self.assertGreater(means[-1] - means[0], 180)


if __name__ == "__main__":
    unittest.main()
