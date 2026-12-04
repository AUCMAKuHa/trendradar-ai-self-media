"""HTML reports on the remote backend are uploaded as private objects."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from trendradar.crawler.search.query_parser import parse_search_queries_content
from trendradar.storage.remote import RemoteStorageBackend, html_remote_targets


class HtmlRemoteTargetTests(unittest.TestCase):
    def test_keys_follow_local_html_layout(self):
        targets = html_remote_targets(
            "output/html/2026-12-04/21-00.html",
            "current",
        )
        self.assertEqual(
            targets,
            [
                (
                    "output/html/2026-12-04/21-00.html",
                    "html/2026-12-04/21-00.html",
                ),
                (
                    "output/html/latest/current.html",
                    "html/latest/current.html",
                ),
            ],
        )


class RemoteHtmlUploadTests(unittest.TestCase):
    def test_put_object_is_private_and_uses_content_length(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = root / "html" / "2026-12-04" / "21-00.html"
            latest = root / "html" / "latest" / "current.html"
            snapshot.parent.mkdir(parents=True)
            latest.parent.mkdir(parents=True)
            body = "<html><body>报告</body></html>".encode("utf-8")
            snapshot.write_bytes(body)
            latest.write_bytes(body)

            fake_s3 = MagicMock()
            fake_s3.head_object.return_value = {}
            with patch("trendradar.storage.remote.boto3.client", return_value=fake_s3):
                backend = RemoteStorageBackend(
                    bucket_name="news-bucket",
                    access_key_id="test-key",
                    secret_access_key="test-secret",
                    endpoint_url="https://cos.ap-guangzhou.myqcloud.com",
                    region="ap-guangzhou",
                )
            try:
                ok = backend.upload_html_report_files(
                    html_remote_targets(str(snapshot), "current")
                )
            finally:
                backend.cleanup()

            self.assertTrue(ok)
            self.assertEqual(fake_s3.put_object.call_count, 2)
            keys = []
            for call in fake_s3.put_object.call_args_list:
                kwargs = call.kwargs
                self.assertNotIn("ACL", kwargs)
                self.assertFalse(any(name.startswith("Grant") for name in kwargs))
                self.assertEqual(kwargs["Bucket"], "news-bucket")
                self.assertEqual(kwargs["Body"], body)
                self.assertEqual(kwargs["ContentLength"], len(body))
                self.assertEqual(kwargs["ContentType"], "text/html; charset=utf-8")
                keys.append(kwargs["Key"])
            self.assertEqual(
                keys,
                [
                    "html/2026-12-04/21-00.html",
                    "html/latest/current.html",
                ],
            )


class ApprovedSearchQueryTests(unittest.TestCase):
    def test_only_the_approved_topic_is_configured(self):
        content = Path("config/search_queries.txt").read_text(encoding="utf-8")
        topics, exclude_words, exclude_sites = parse_search_queries_content(content)
        self.assertEqual(exclude_words, ["震惊"])
        self.assertEqual(exclude_sites, ["baijiahao.baidu.com"])
        self.assertEqual(len(topics), 1)
        topic = topics[0]
        self.assertEqual(topic.name, "用 AI 赚钱")
        self.assertEqual(
            topic.queries,
            [
                "用 AI 赚钱 副业 实操",
                "AI side hustle making money",
                "how creators make money with AI",
            ],
        )
        self.assertEqual(topic.max_items, 8)
        self.assertEqual(topic.freshness_days, 7)
