import unittest

from app.chunking import (
    CHUNK_CHAPTER,
    CHUNK_HIGHLIGHT,
    CHUNK_PLOT,
    CHUNK_SEGMENT,
    CHUNK_SUMMARY,
    assign_to_windows,
    build_chunks,
    format_timestamp,
    plan_windows,
    split_text,
)


class WindowPlanningTests(unittest.TestCase):

    def test_short_video_is_a_single_window(self) -> None:
        windows = plan_windows(42, target_seconds=60)
        self.assertEqual(1, len(windows))
        self.assertEqual(0.0, windows[0].start_seconds)
        self.assertEqual(42.0, windows[0].end_seconds)

    def test_windows_are_contiguous_and_cover_the_whole_video(self) -> None:
        windows = plan_windows(605, target_seconds=60)
        self.assertEqual(10, len(windows))
        self.assertEqual(0.0, windows[0].start_seconds)
        self.assertEqual(605.0, windows[-1].end_seconds)
        for current, following in zip(windows, windows[1:]):
            self.assertAlmostEqual(current.end_seconds, following.start_seconds, places=3)

    def test_long_video_grows_window_length_instead_of_call_count(self) -> None:
        windows = plan_windows(3 * 60 * 60, target_seconds=60, max_windows=48)
        self.assertEqual(48, len(windows))
        self.assertAlmostEqual(225.0, windows[0].duration, places=3)

    def test_every_frame_lands_in_exactly_one_window(self) -> None:
        windows = plan_windows(180, target_seconds=60)
        timestamps = [0.0, 15.0, 59.9, 60.0, 119.0, 120.0, 179.8, 180.0]
        buckets = assign_to_windows(windows, timestamps)
        self.assertEqual([[0, 1, 2], [3, 4], [5, 6, 7]], buckets)


class TextSplittingTests(unittest.TestCase):

    def test_short_text_is_not_split(self) -> None:
        self.assertEqual(["一句很短的话。"], split_text("一句很短的话。", max_chars=200))

    def test_chunks_respect_the_limit_and_overlap_on_sentence_boundaries(self) -> None:
        sentences = [f"这是第{index}句用于测试切块的内容，长度固定。" for index in range(40)]
        chunks = split_text("".join(sentences), max_chars=120, overlap=40)

        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(len(chunk) <= 120 for chunk in chunks))
        for current, following in zip(chunks, chunks[1:]):
            last_sentence = current.rstrip("。").split("。")[-1] + "。"
            self.assertIn(last_sentence, following)
            self.assertLess(following.index(last_sentence), 40)
        self.assertIn(sentences[0], chunks[0])
        self.assertIn(sentences[-1], chunks[-1])

    def test_run_on_sentence_is_hard_wrapped(self) -> None:
        chunks = split_text("字" * 1000, max_chars=200, overlap=30)
        self.assertTrue(all(len(chunk) <= 200 for chunk in chunks))
        self.assertGreaterEqual(sum(len(chunk) for chunk in chunks), 1000)


class ChunkBuildingTests(unittest.TestCase):

    def build(self):
        return build_chunks(
            video_title="极地信号",
            summary="科考队在极地发现异常信号并展开调查。",
            plot="科考队抵达极地站。" * 60,
            genres=["科幻", "悬疑"],
            tags=["极地", "信号"],
            characters=["队长", "工程师"],
            chapters=[
                {"start_seconds": 0, "end_seconds": 90, "title": "抵达", "summary": "队伍到达极地站并检查设备。"},
                {"start_seconds": 90, "end_seconds": 200, "title": "信号", "summary": "他们捕捉到重复的无线电信号。"},
            ],
            segments=[
                {
                    "index": 0,
                    "start_seconds": 0,
                    "end_seconds": 60,
                    "title": "雪地车队",
                    "description": "三辆雪地车穿过暴风雪驶向科考站。",
                    "on_screen_text": "第 1 天",
                    "speech": "队长提醒大家检查通讯。",
                    "keywords": ["雪地车", "暴风雪", "雪地车"],
                },
                {
                    "index": 1,
                    "start_seconds": 60,
                    "end_seconds": 120,
                    "title": "",
                    "description": "工程师在机房调试接收器。",
                    "keywords": [],
                },
            ],
            highlights=[
                {"start_seconds": 95, "end_seconds": 110, "title": "信号首次出现", "reason": "全片转折点"}
            ],
            duration_seconds=200,
            max_chars=200,
            overlap=40,
        )

    def test_hierarchy_levels_are_all_present(self) -> None:
        chunks = self.build()
        types = [chunk.chunk_type for chunk in chunks]
        self.assertEqual(CHUNK_SUMMARY, types[0])
        self.assertGreater(types.count(CHUNK_PLOT), 1)
        self.assertEqual(2, types.count(CHUNK_CHAPTER))
        self.assertEqual(2, types.count(CHUNK_SEGMENT))
        self.assertEqual(1, types.count(CHUNK_HIGHLIGHT))

    def test_segment_chunks_keep_time_range_keywords_and_modal_evidence(self) -> None:
        segment = next(chunk for chunk in self.build() if chunk.chunk_type == CHUNK_SEGMENT)
        self.assertEqual((0.0, 60.0), (segment.start_seconds, segment.end_seconds))
        self.assertEqual(["雪地车", "暴风雪"], segment.keywords)
        self.assertIn("画面文字：第 1 天", segment.content)
        self.assertIn("声音内容：队长提醒大家检查通讯。", segment.content)
        self.assertEqual(0, segment.window_index)

    def test_embedding_text_carries_contextual_header(self) -> None:
        chunks = self.build()
        segment = next(chunk for chunk in chunks if chunk.chunk_type == CHUNK_SEGMENT)
        self.assertTrue(segment.embedding_text.startswith("《极地信号》片段[00:00-01:00] 雪地车队"))
        self.assertIn("关键词：雪地车、暴风雪", segment.embedding_text)
        untitled = [chunk for chunk in chunks if chunk.chunk_type == CHUNK_SEGMENT][1]
        self.assertEqual("片段 01:00-02:00", untitled.title)

    def test_duplicate_content_is_indexed_once(self) -> None:
        chunks = build_chunks(
            video_title="重复",
            summary="同一句话。",
            plot="同一句话。",
            chapters=[],
            segments=[
                {"index": 0, "start_seconds": 0, "end_seconds": 10, "description": "画面一样。"},
                {"index": 1, "start_seconds": 10, "end_seconds": 20, "description": "画面一样。"},
            ],
        )
        self.assertEqual(2, len(chunks))

    def test_timestamp_formatting(self) -> None:
        self.assertEqual("00:05", format_timestamp(5))
        self.assertEqual("12:03", format_timestamp(723))
        self.assertEqual("1:00:01", format_timestamp(3601))


if __name__ == "__main__":
    unittest.main()
