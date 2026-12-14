import json
import unittest
from datetime import datetime, timezone

import server


class LiveIntelTests(unittest.TestCase):
    def test_parse_openai_returns_only_active_incidents(self):
        payload = {
            "incidents": [
                {
                    "id": "active-1",
                    "name": "Elevated errors in ChatGPT",
                    "status": "monitoring",
                    "impact": "minor",
                    "created_at": "2026-12-14T01:00:00Z",
                    "updated_at": "2026-12-14T01:30:00Z",
                    "incident_updates": [
                        {"body": "Mitigation applied.", "status": "monitoring"}
                    ],
                },
                {
                    "id": "resolved-1",
                    "name": "Old incident",
                    "status": "resolved",
                    "impact": "minor",
                    "created_at": "2026-12-13T01:00:00Z",
                    "updated_at": "2026-12-13T02:00:00Z",
                    "incident_updates": [],
                },
            ]
        }

        incidents = server.parse_openai_incidents(json.dumps(payload).encode())

        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["id"], "openai-active-1")
        self.assertEqual(incidents[0]["status"], "Monitoring")
        self.assertTrue(incidents[0]["official"])
        self.assertIn("Mitigation applied", incidents[0]["summary"])

    def test_parse_bing_rss_deduplicates_and_unwraps_source_urls(self):
        xml = b'''<?xml version="1.0"?><rss><channel>
          <item><title>Major cloud outage reported</title><link>https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fexample.com%2Fstory&amp;c=1</link><pubDate>Mon, 14 Dec 2026 06:00:00 GMT</pubDate><description>Services are recovering.</description></item>
          <item><title>Major cloud outage reported</title><link>https://duplicate.example/story</link><pubDate>Mon, 14 Dec 2026 06:01:00 GMT</pubDate><description>Duplicate.</description></item>
        </channel></rss>'''

        items = server.parse_bing_rss(xml, category="outage")

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://example.com/story")
        self.assertEqual(items[0]["category"], "outage")
        self.assertEqual(items[0]["title"], "Major cloud outage reported")

    def test_parse_bing_rss_rejects_non_http_source_urls(self):
        xml = b'''<?xml version="1.0"?><rss><channel><item><title>Unsafe link</title><link>javascript:alert(1)</link><description>Reported outage.</description></item></channel></rss>'''

        items = server.parse_bing_rss(xml, category="outage")

        self.assertEqual(items[0]["url"], "")

    def test_collect_snapshot_survives_a_failed_source(self):
        openai = json.dumps({"incidents": []}).encode()
        rss = b'''<?xml version="1.0"?><rss><channel><item><title>Global service outage</title><link>https://example.com/outage</link><pubDate>Mon, 14 Dec 2026 06:00:00 GMT</pubDate><description>Multiple regions affected.</description></item></channel></rss>'''

        def fetcher(url):
            if "openai" in url:
                return openai
            if "cybersecurity" in url:
                raise OSError("feed unavailable")
            return rss

        snapshot = server.collect_snapshot(
            fetcher=fetcher,
            now=datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc),
        )

        self.assertEqual(snapshot["schema_version"], 1)
        self.assertEqual(snapshot["generated_at"], "2026-12-14T06:30:00Z")
        self.assertGreaterEqual(len(snapshot["news"]), 1)
        self.assertEqual(snapshot["source_health"]["bing_cyber"]["status"], "error")
        self.assertEqual(snapshot["health"], "degraded")

    def test_incident_cluster_key_groups_provider_outage_variants(self):
        first = {"title": "Microsoft Azure outage disrupts global cloud", "summary": ""}
        second = {"title": "Microsoft down again after Azure service failure", "summary": ""}
        meta = {"title": "WhatsApp and Instagram hit by global outage", "summary": "Facebook users also affected"}

        self.assertEqual(server.incident_cluster_key(first), "microsoft-azure")
        self.assertEqual(server.incident_cluster_key(second), "microsoft-azure")
        self.assertEqual(server.incident_cluster_key(meta), "meta")


if __name__ == "__main__":
    unittest.main()
