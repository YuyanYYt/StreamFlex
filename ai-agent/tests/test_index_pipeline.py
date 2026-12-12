"""End-to-end test of the ingestion pipeline against a synthetic video.

The Ark client is replaced by a fake, so the real decoding, window planning,
chunking and embedding code runs without any network access.
"""

import json
import os
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import av
import numpy as np

from app.agent import StreamFlexAgent
from app.chunking import CHUNK_CHAPTER, CHUNK_SEGMENT, CHUNK_SUMMARY, PIPELINE_VERSION
from app.models import IndexVideoRequest, VectorizeRequest

DURATION_SECONDS = 150
FPS = 4


def write_synthetic_video(path: Path, *, with_audio: bool) -> None:
    with av.open(str(path), "w") as container:
        video = container.add_stream("mpeg4", rate=FPS)
        video.width = 160
        video.height = 96
        video.pix_fmt = "yuv420p"
        audio = None
        if with_audio:
            audio = container.add_stream("aac", rate=16_000)
            audio.layout = "mono"

        for index in range(DURATION_SECONDS * FPS):
            image = np.full((96, 160, 3), (index * 3) % 255, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts = index
            frame.time_base = Fraction(1, FPS)
            for packet in video.encode(frame):
                container.mux(packet)
        for packet in video.encode():
            container.mux(packet)

        if audio is not None:
            samples_per_frame = 1024
            total = DURATION_SECONDS * 16_000
            for start in range(0, total, samples_per_frame):
                tone = (
                    np.sin(np.arange(start, start + samples_per_frame) * 0.05) * 8000
                ).astype(np.int16)
                frame = av.AudioFrame.from_ndarray(tone.reshape(1, -1), format="s16", layout="mono")
                frame.sample_rate = 16_000
                frame.pts = start
                frame.time_base = Fraction(1, 16_000)
                for packet in audio.encode(frame):
                    container.mux(packet)
            for packet in audio.encode():
                container.mux(packet)


class FakeArk:
    """Answers each pipeline prompt with a deterministic canned reply."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.embedding_inputs: list[list[dict]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._complete))
        self.multimodal_embeddings = SimpleNamespace(create=self._multimodal_embedding)

    def _complete(self, *, model, messages, temperature, reasoning_effort):
        system = messages[0]["content"]
        user = messages[1]["content"]
        if "音轨内容概括" in system:
            self.calls.append("audio")
            reply = "旁白介绍了极地科考站的日常工作。"
        elif "片段多模态理解" in system:
            self.calls.append("segment")
            prompt = next(part["text"] for part in user if part["type"] == "text" and "当前片段" in part["text"])
            window = prompt.split("当前片段：")[1].split("\n")[0]
            frames = sum(1 for part in user if part["type"] == "image_url")
            reply = json.dumps(
                {
                    "title": f"片段 {window}",
                    "description": f"时间 {window} 内共 {frames} 帧画面，灰度逐渐变化，镜头保持静止。",
                    "on_screen_text": "",
                    "speech": "旁白继续介绍科考站。",
                    "keywords": ["科考站", f"窗口{window}"],
                },
                ensure_ascii=False,
            )
        else:
            self.calls.append("fusion")
            self.fusion_parts = [part["type"] for part in user]
            self.fusion_prompt = user[-1]["text"]
            reply = "```json\n" + json.dumps(
                {
                    "suggested_title": "极地科考站的一天",
                    "summary": "一段记录极地科考站日常的短片。",
                    "plot": "影片按时间展示科考站从清晨到夜晚的工作。" * 12,
                    "genres": ["纪录片"],
                    "tags": ["极地", "科考"],
                    "characters": ["旁白"],
                    "safety_notes": [],
                    "chapters": [
                        {"start_seconds": 0, "end_seconds": 75, "title": "清晨", "summary": "科考站开始一天的工作。"},
                        {"start_seconds": 75, "end_seconds": 150, "title": "夜晚", "summary": "队员整理数据并休息。"},
                    ],
                    "highlights": [
                        {"start_seconds": 30, "end_seconds": 45, "title": "日出", "reason": "画面变化最明显", "poster_candidate": True},
                        {"start_seconds": 900, "end_seconds": 910, "title": "越界看点", "reason": "应被丢弃"},
                    ],
                    "suggested_questions": ["科考站在做什么？", "影片的时间线是怎样的？"],
                },
                ensure_ascii=False,
            ) + "\n```"
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    def _multimodal_embedding(self, *, model, input, encoding_format):
        self.embedding_inputs.append(input)
        seed = float(len(input[0]["text"]))
        return SimpleNamespace(data=SimpleNamespace(embedding=[seed, 1.0, 2.0, 3.0]))


class IndexPipelineTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory(prefix="streamflex-test-")
        root = Path(cls.temp_dir.name).resolve()
        cls.video_with_audio = root / "with-audio.mp4"
        cls.video_silent = root / "silent.mp4"
        write_synthetic_video(cls.video_with_audio, with_audio=True)
        write_synthetic_video(cls.video_silent, with_audio=False)
        cls.environment = {
            "ARK_API_KEY": "test-key",
            "STREAMFLEX_ALLOWED_MEDIA_ROOTS": str(root),
            "ARK_EMBEDDING_MODEL": "",
            "RAG_SEGMENT_SECONDS": "30",
            "VIDEO_SAMPLE_INTERVAL_SECONDS": "10",
            "AUDIO_CHUNK_SECONDS": "60",
            "RAG_CHUNK_MAX_CHARS": "200",
        }
        cls.previous = {key: os.environ.get(key) for key in cls.environment}
        os.environ.update(cls.environment)

    @classmethod
    def tearDownClass(cls) -> None:
        for key, value in cls.previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        cls.temp_dir.cleanup()

    def make_agent(self) -> tuple[StreamFlexAgent, FakeArk]:
        agent = StreamFlexAgent()
        fake = FakeArk()
        agent.client = fake
        return agent, fake

    def request(self, path: Path) -> IndexVideoRequest:
        return IndexVideoRequest(knowledge_id="kb-test", title=path.name, local_path=str(path))

    def test_video_is_segmented_chunked_and_vectorized(self) -> None:
        agent, fake = self.make_agent()
        events: list[tuple[str, int]] = []
        result = agent.index_video(
            self.request(self.video_with_audio),
            lambda stage, percent, message: events.append((stage, percent)),
        )

        self.assertEqual(PIPELINE_VERSION, result.pipeline_version)
        self.assertAlmostEqual(DURATION_SECONDS, result.duration_seconds, delta=2)
        self.assertEqual(5, result.segment_count)
        self.assertEqual(5, fake.calls.count("segment"))
        self.assertEqual(3, fake.calls.count("audio"))
        self.assertEqual(1, fake.calls.count("fusion"))
        self.assertTrue(result.audio_track_present)
        self.assertEqual(3, result.audio_summary_segment_count)
        self.assertEqual("segmented-frames+inline-video", result.sampling_mode)
        self.assertEqual(["video_url", "text"], fake.fusion_parts)
        self.assertIn("片段理解笔记", fake.fusion_prompt)
        self.assertEqual("极地科考站的一天", result.suggested_title)
        self.assertEqual(["日出"], [item.title for item in result.highlights])
        self.assertIn("poster_candidate", fake.fusion_prompt)
        self.assertTrue(result.highlights[0].poster_candidate)
        self.assertEqual(2, len(result.suggested_questions))

        types = [chunk.chunk_type for chunk in result.chunks]
        self.assertEqual(CHUNK_SUMMARY, types[0])
        self.assertEqual(2, types.count(CHUNK_CHAPTER))
        self.assertEqual(5, types.count(CHUNK_SEGMENT))
        segments = [chunk for chunk in result.chunks if chunk.chunk_type == CHUNK_SEGMENT]
        self.assertEqual(0.0, segments[0].start_seconds)
        self.assertAlmostEqual(result.duration_seconds, segments[-1].end_seconds, delta=0.01)
        self.assertIn("声音内容：旁白继续介绍科考站。", segments[0].content)

        self.assertEqual("local-char-ngram-512d-v1", result.embedding_model)
        self.assertEqual(512, result.embedding_dimensions)
        self.assertFalse(result.multimodal_embedding)
        self.assertTrue(all(len(chunk.vector) == 512 for chunk in result.chunks))

        stages = [stage for stage, _ in events]
        for stage in ("PROBE", "AUDIO", "VISUAL", "FUSION", "CHUNKING", "EMBEDDING"):
            self.assertIn(stage, stages)
        self.assertEqual("EMBEDDING", stages[-1])
        self.assertLessEqual(max(percent for _, percent in events), 99)

    def test_silent_video_skips_audio_and_still_indexes(self) -> None:
        agent, fake = self.make_agent()
        result = agent.index_video(self.request(self.video_silent))

        self.assertFalse(result.audio_track_present)
        self.assertEqual(0, result.audio_summary_segment_count)
        self.assertEqual("", result.audio_summary_model)
        self.assertNotIn("audio", fake.calls)
        self.assertEqual(5, result.segment_count)

    def test_vision_embedding_model_fuses_segment_text_with_a_key_frame(self) -> None:
        agent, fake = self.make_agent()
        agent.embedding_model = "doubao-embedding-vision-test"
        agent.embedding_multimodal = True
        agent.max_inline_bytes = 0
        result = agent.index_video(self.request(self.video_silent))

        self.assertEqual("segmented-frames", result.sampling_mode)
        self.assertEqual(["text"], fake.fusion_parts)
        self.assertEqual("doubao-embedding-vision-test", result.embedding_model)
        self.assertEqual(4, result.embedding_dimensions)
        self.assertTrue(result.multimodal_embedding)
        self.assertEqual(len(result.chunks), len(fake.embedding_inputs))
        with_image = [parts for parts in fake.embedding_inputs if len(parts) == 2]
        self.assertEqual(5, len(with_image))
        self.assertTrue(all(parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,") for parts in with_image))
        self.assertTrue(all("片段[" in parts[0]["text"] for parts in with_image))

    def test_embedding_failure_falls_back_to_one_consistent_local_model(self) -> None:
        agent, fake = self.make_agent()
        agent.embedding_model = "doubao-embedding-vision-test"
        agent.embedding_multimodal = True
        agent._with_retry = lambda operation, attempts=3: operation()

        def broken(**kwargs):
            raise RuntimeError("model not found")

        fake.multimodal_embeddings.create = broken
        fake.chat.completions.create = fake._complete
        result = agent.index_video(self.request(self.video_silent))
        self.assertEqual("local-char-ngram-512d-v1", result.embedding_model)
        self.assertTrue(all(len(chunk.vector) == 512 for chunk in result.chunks))

    def test_path_outside_allowed_roots_is_rejected(self) -> None:
        agent, _ = self.make_agent()
        with tempfile.NamedTemporaryFile(suffix=".mp4") as outside:
            with self.assertRaises(ValueError):
                agent.index_video(self.request(Path(outside.name)))

    def test_catalog_query_can_use_an_existing_local_index_dimension(self) -> None:
        agent, fake = self.make_agent()
        text = "考古队在风暴来临前寻找古城"
        expected = agent._local_vector(text)
        agent.embedding_dimensions = 2048
        result = agent.vectorize(VectorizeRequest(texts=[text], local_dimensions=512))
        self.assertEqual("local-char-ngram-512d-v1", result.model)
        self.assertEqual([expected], result.vectors)
        self.assertEqual([], fake.embedding_inputs)


if __name__ == "__main__":
    unittest.main()
