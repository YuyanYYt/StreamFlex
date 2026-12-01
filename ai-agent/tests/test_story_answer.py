import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from app.causal.cloud import Reply
from app.causal.explore import investigate
from app.causal.presentation import viewer_result


def model_reply(text, clips):
    return Reply(json.dumps({'answer': text, 'clips': clips}), 'qwen4-max', 'request-1', {}, 'stop')


class StoryAnswerTests(unittest.TestCase):
    def test_silent_short_film_is_watched_and_answered_in_one_model_call(self):
        corpus = Mock()
        corpus.duration_ms.return_value = 15_000
        corpus.clip.return_value = SimpleNamespace(video='original.mp4', audio=None, start_ms=0, end_ms=15_000)
        corpus.range.return_value = []
        cloud = Mock(main_model='qwen4-max')
        cloud.chat.return_value = model_reply(
            '门是用[蓝钥匙](#clip-C1)打开的。',
            [{'id': 'C1', 'source': 'FULL', 'title': '用蓝钥匙开门', 'start_ms': 10_000, 'end_ms': 15_000}],
        )

        result = investigate(corpus, cloud, 'movie', '门是用什么钥匙打开的？')

        corpus.clip.assert_called_once_with('movie', 0, 15_000)
        corpus.search.assert_not_called()
        self.assertEqual(cloud.chat.call_count, 1)
        self.assertEqual(cloud.chat.call_args.kwargs['video'], ('original.mp4',))
        self.assertEqual(cloud.chat.call_args.kwargs['effort'], 'xhigh')
        self.assertEqual(result['citations'][0]['start_ms'], 10_000)
        self.assertEqual(result['trace'][0]['stage'], 'final_direct')

    def test_clips_are_limited_to_the_original_ranges_used_by_the_model(self):
        reply = model_reply('他们到了[门口](#clip-C2)。', [
            {'id': 'C1', 'source': 'UNKNOWN', 'title': '不存在', 'start_ms': 10_000, 'end_ms': 11_000},
            {'id': 'C2', 'source': 'P1', 'title': '来到门口', 'start_ms': 10_000, 'end_ms': 11_000},
            {'id': 'C3', 'source': 'P1', 'title': '超出核验窗口', 'start_ms': 11_000, 'end_ms': 13_000},
            {'id': 'C4', 'source': 'P1', 'title': '同一片段', 'start_ms': 10_000, 'end_ms': 11_000},
        ])
        result = viewer_result(reply, 'movie', {'P1': (9000, 12_000)}, [], 'final')
        self.assertEqual([(clip['id'], clip['title']) for clip in result['citations']], [('C2', '来到门口')])
