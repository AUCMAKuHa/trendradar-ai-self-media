"""Interests-file edits must send previously rejected titles back to classification."""

import unittest
from unittest.mock import patch

from trendradar.ai.filter import AIFilter
from trendradar.ai.filter_pipeline import AIFilterPipeline


class _MemoryStorage:
    def __init__(self):
        self.analyzed = {
            ("hotlist", "ai_interests.txt", 10): 0,
            ("hotlist", "ai_interests.txt", 11): 1,
        }
        self.news = [
            {"id": 10, "title": "用豆包做海报突然很多人在问", "source_name": "微博"},
            {"id": 11, "title": "DeepSeek 新模型上线", "source_name": "知乎"},
        ]
        self.tags = [
            {"id": 1, "tag": "AI大众应用", "description": "只列了 ChatGPT", "priority": 1}
        ]

    def begin_batch(self):
        return None

    def end_batch(self):
        return None

    def get_latest_prompt_hash(self, interests_file="ai_interests.txt"):
        return "ai_interests.txt:old"

    def get_latest_ai_filter_tag_version(self):
        return 1

    def get_active_ai_filter_tags(self, interests_file="ai_interests.txt"):
        return list(self.tags)

    def update_ai_filter_tag_descriptions(self, tag_updates, interests_file="ai_interests.txt"):
        return len(tag_updates)

    def update_ai_filter_tag_priorities(self, tag_priorities, interests_file="ai_interests.txt"):
        return len(tag_priorities)

    def update_ai_filter_tags_hash(self, interests_file, new_hash):
        return 1

    def clear_unmatched_analyzed_news(self, interests_file="ai_interests.txt"):
        stale = [
            key
            for key, matched in self.analyzed.items()
            if key[1] == interests_file and matched == 0
        ]
        for key in stale:
            del self.analyzed[key]
        return len(stale)

    def clear_analyzed_news(self, interests_file="ai_interests.txt"):
        raise AssertionError("a small interests edit must not wipe matched titles")

    def deprecate_all_ai_filter_tags(self, interests_file="ai_interests.txt"):
        raise AssertionError("a small interests edit must not deprecate every tag")

    def get_all_news_ids(self):
        return list(self.news)

    def get_analyzed_news_ids(self, source_type="hotlist", interests_file="ai_interests.txt"):
        return {
            key[2]
            for key, _matched in self.analyzed.items()
            if key[0] == source_type and key[1] == interests_file
        }

    def save_ai_filter_results(self, results):
        return len(results)

    def save_analyzed_news(self, news_ids, source_type, interests_file, prompt_hash, matched_ids):
        return len(news_ids)

    def get_active_ai_filter_results(self, interests_file="ai_interests.txt"):
        return []


class InterestsChangeReopensRejectionsTests(unittest.TestCase):
    def test_interest_hash_ignores_comments_and_tracks_the_body(self):
        interests = AIFilter(
            {},
            {
                "PROMPT_FILE": "prompt.txt",
                "EXTRACT_PROMPT_FILE": "extract_prompt.txt",
                "UPDATE_TAGS_PROMPT_FILE": "update_tags_prompt.txt",
            },
            lambda: None,
        )
        body = "1. 热门 AI\n"
        commented = "# Version: 9.9.9\n" + body
        loosened = "1. 热门 AI，拿不准也留下\n"

        self.assertEqual(
            interests.compute_interests_hash(body),
            interests.compute_interests_hash(commented),
        )
        self.assertNotEqual(
            interests.compute_interests_hash(body),
            interests.compute_interests_hash(loosened),
        )

    def test_small_interests_edit_reclassifies_rejections_only(self):
        storage = _MemoryStorage()
        pipeline = AIFilterPipeline(
            {
                "AI": {},
                "AI_FILTER": {
                    "RECLASSIFY_THRESHOLD": 0.6,
                    "BATCH_SIZE": 200,
                    "BATCH_INTERVAL": 0,
                    "PROMPT_FILE": "prompt.txt",
                    "EXTRACT_PROMPT_FILE": "extract_prompt.txt",
                    "UPDATE_TAGS_PROMPT_FILE": "update_tags_prompt.txt",
                },
                "RSS": {"ENABLED": False, "FEEDS": []},
                "FILTER": {},
            },
            storage,
            lambda: None,
        )
        seen = {}

        def update_tags(self, old_tags, interests_content):
            return {
                "keep": [{"tag": "AI大众应用", "description": "普通人在讨论的 AI 用法，产品名只是例子"}],
                "add": [],
                "remove": [],
                "change_ratio": 0.2,
            }

        def extract_tags(self, interests_content):
            raise AssertionError("a small interests edit must not re-extract every tag")

        def classify_batch(self, titles, tags, interests_content=""):
            seen["ids"] = [item["id"] for item in titles]
            seen["interests"] = interests_content
            return []

        new_interests = "拿不准但标题在谈 AI 并且正在被讨论，就留下\n"
        with (
            patch.object(AIFilter, "load_interests_content", return_value=new_interests),
            patch.object(AIFilter, "update_tags", update_tags),
            patch.object(AIFilter, "extract_tags", extract_tags),
            patch.object(AIFilter, "classify_batch", classify_batch),
        ):
            result = pipeline.run()

        self.assertTrue(result.success)
        self.assertEqual(seen["ids"], [10])
        self.assertIn("拿不准", seen["interests"])
        self.assertEqual(storage.get_analyzed_news_ids(), {11})


if __name__ == "__main__":
    unittest.main()
