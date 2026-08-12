import unittest

from app.media_sampling import frame_target_count, frame_targets


class VideoFrameSamplingTests(unittest.TestCase):

    def target_count(
        self,
        duration_seconds: float,
        *,
        min_frames: int = 8,
        max_frames: int = 120,
        sample_interval_seconds: float = 15,
    ) -> int:
        return frame_target_count(
            duration_seconds,
            min_frames=min_frames,
            max_frames=max_frames,
            sample_interval_seconds=sample_interval_seconds,
        )

    def test_frame_count_scales_with_video_duration(self) -> None:
        self.assertEqual(8, self.target_count(30))
        self.assertEqual(41, self.target_count(600))
        self.assertEqual(104, self.target_count(1541))
        self.assertEqual(120, self.target_count(3600))

    def test_targets_cover_the_whole_video_in_order(self) -> None:
        targets = frame_targets(
            1541,
            min_frames=8,
            max_frames=120,
            sample_interval_seconds=15,
        )

        self.assertEqual(104, len(targets))
        self.assertEqual(0.0, targets[0])
        self.assertAlmostEqual(1540.8, targets[-1], places=3)
        self.assertTrue(
            all(current < following for current, following in zip(targets, targets[1:]))
        )

    def test_configurable_safety_cap_prevents_unbounded_requests(self) -> None:
        def count(duration_seconds: float) -> int:
            return self.target_count(
                duration_seconds,
                min_frames=12,
                max_frames=180,
                sample_interval_seconds=10,
            )

        self.assertEqual(12, count(20))
        self.assertEqual(62, count(610))
        self.assertEqual(180, count(4 * 60 * 60))


if __name__ == "__main__":
    unittest.main()
