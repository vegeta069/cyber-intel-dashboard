#!/usr/bin/env python3
"""Local live-intelligence server for the Alita cyber/outage dashboard.

Standard-library only. It serves index.html and refreshes official/provider and
news RSS sources into /api/intel. The listener defaults to loopback for safety.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent
USER_AGENT = "Alita-Local-Cyber-Intel/1.0 (+local dashboard)"
OPENAI_INCIDENTS = "https://status.openai.com/api/v2/incidents.json"
BING_FEEDS = {
    "bing_outages": ("outage", "global service outage today"),
    "bing_pakistan": ("pakistan", "Pakistan internet service outage today"),
    "bing_cyber": ("cybersecurity", "cybersecurity breach attack today"),
}
REFRESH_SECONDS = 300


def fetch_url(url: str, timeout: int = 20) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, text/xml;q=0.9, */*;q=0.5"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(2_000_000)


def parse_bing_rss(raw: bytes, category: str) -> list[dict]:
    root = ET.fromstring(raw)
    results = []
    seen = set()
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "Untitled").strip()
        key = title.casefold()
        if key in seen:
            continue
        seen.add(key)
        link = (item.findtext("link") or "").strip()
        parsed = urllib.parse.urlparse(link)
        query = urllib.parse.parse_qs(parsed.query)
        if "url" in query:
            link = query["url"][0]
        link_parts = urllib.parse.urlparse(link)
        if link_parts.scheme not in {"http", "https"}:
            link = ""
        description = html.unescape(item.findtext("description") or "")
        description = re.sub(r"<[^>]+>", " ", description)
        description = re.sub(r"\s+", " ", description).strip()
        results.append(
            {
                "title": title,
                "url": link,
                "published": (item.findtext("pubDate") or "").strip(),
                "summary": description,
                "category": category,
            }
        )
    return results


def parse_openai_incidents(raw: bytes) -> list[dict]:
    payload = json.loads(raw.decode("utf-8"))
    cards = []
    for item in payload.get("incidents", []):
        if item.get("status") == "resolved":
            continue
        updates = item.get("incident_updates") or []
        detail = updates[0].get("body", "") if updates else ""
        status = str(item.get("status", "investigating")).replace("_", " ").title()
        cards.append(
            {
                "id": f"openai-{item.get('id', 'incident')}",
                "name": f"OpenAI · {item.get('name', 'Service incident')}",
                "scope": "global",
                "type": "service",
                "severity": "high" if item.get("impact") in {"major", "critical"} else "medium",
                "status": status,
                "confidence": 99,
                "official": True,
                "updated": item.get("updated_at", ""),
                "summary": detail or item.get("name", "OpenAI service incident"),
                "facts": [
                    ["Provider status", status],
                    ["Impact", str(item.get("impact", "unknown")).title()],
                    ["Updated", item.get("updated_at", "Unknown")],
                ],
                "analysis": "Official provider incident. Individual availability may vary by product, model and subscription tier.",
                "caveat": "An outage is not evidence of a cyberattack unless the provider or corroborated evidence establishes that cause.",
                "sources": [["OpenAI Status", "https://status.openai.com/"]],
            }
        )
    return cards


def _scope_for(text: str) -> str:
    lowered = text.casefold()
    if any(word in lowered for word in ("global", "worldwide", "across the world", "multiple countries", "international")):
        return "global"
    if "pakistan" in lowered:
        return "local"
    return "regional"


def _type_for(text: str) -> str:
    lowered = text.casefold()
    cyber_terms = ("cyberattack", "cyber attack", "breach", "ransomware", "hacked", "malware", "data leak")
    return "cyber" if any(term in lowered for term in cyber_terms) else "service"


def incident_cluster_key(item: dict) -> str:
    text = f"{item.get('title', '')} {item.get('summary', '')}".casefold()
    if "azure" in text or ("microsoft" in text and any(term in text for term in ("outage", " down", "service failure"))):
        return "microsoft-azure"
    if any(term in text for term in ("whatsapp", "instagram", "facebook")):
        return "meta"
    if any(term in text for term in ("openai", "chatgpt", "codex")):
        return "openai"
    words = re.findall(r"[a-z0-9]+", item.get("title", "").casefold())
    return "-".join(words[:7])


def news_to_incident(item: dict, index: int) -> dict | None:
    combined = f"{item.get('title', '')} {item.get('summary', '')}"
    lowered = combined.casefold()
    signal_terms = ("outage", " down", "disruption", "unavailable", "cyberattack", "cyber attack", "breach", "ransomware", "hacked")
    if not any(term in lowered for term in signal_terms):
        return None
    incident_type = _type_for(combined)
    scope = _scope_for(combined)
    return {
        "id": f"news-{index}-{abs(hash(item.get('title', ''))) % 10_000_000}",
        "name": item.get("title", "Reported incident"),
        "scope": scope,
        "type": incident_type,
        "severity": "high" if scope == "global" or incident_type == "cyber" else "medium",
        "status": "Reported",
        "confidence": 78 if scope == "global" else 70,
        "official": False,
        "updated": item.get("published", ""),
        "summary": item.get("summary") or "A current source reported this incident.",
        "facts": [
            ["Source class", "News / OSINT"],
            ["Geographic signal", scope.title()],
            ["Published", item.get("published") or "Unknown"],
        ],
        "analysis": "Current reporting indicates an operational or security event. Scope and root cause require confirmation from the affected provider.",
        "caveat": "Secondary reporting is a detection signal, not authoritative root-cause attribution.",
        "sources": [["Original report", item.get("url", "")]],
    }


def _iso_z(value: datetime) -> str:
    value = value.astimezone(timezone.utc).replace(microsecond=0)
    return value.isoformat().replace("+00:00", "Z")


def collect_snapshot(
    fetcher: Callable[[str], bytes] = fetch_url,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    source_health: dict[str, dict] = {}
    incidents: list[dict] = []
    news: list[dict] = []

    try:
        incidents.extend(parse_openai_incidents(fetcher(OPENAI_INCIDENTS)))
        source_health["openai"] = {"status": "ok", "label": "OpenAI official status"}
    except Exception as exc:  # preserve a partial snapshot when a source fails
        source_health["openai"] = {"status": "error", "label": "OpenAI official status", "error": str(exc)[:180]}

    for key, (category, query) in BING_FEEDS.items():
        url = "https://www.bing.com/news/search?q=" + urllib.parse.quote(query) + "&format=rss"
        try:
            items = parse_bing_rss(fetcher(url), category)
            news.extend(items[:8])
            source_health[key] = {"status": "ok", "label": f"Bing News · {category}", "items": len(items)}
        except Exception as exc:
            source_health[key] = {"status": "error", "label": f"Bing News · {category}", "error": str(exc)[:180]}

    deduped_news = []
    seen_titles = set()
    for item in sorted(news, key=lambda row: row.get("published", ""), reverse=True):
        key = item.get("title", "").casefold()
        if key and key not in seen_titles:
            seen_titles.add(key)
            deduped_news.append(item)

    seen_clusters = {"openai"} if any(row.get("official") and row.get("name", "").startswith("OpenAI") for row in incidents) else set()
    for index, item in enumerate(deduped_news):
        cluster = incident_cluster_key(item)
        if cluster in seen_clusters:
            continue
        card = news_to_incident(item, index)
        if card:
            incidents.append(card)
            seen_clusters.add(cluster)
        if len(incidents) >= 12:
            break

    errors = sum(1 for item in source_health.values() if item["status"] == "error")
    health = "ok" if errors == 0 else ("offline" if errors == len(source_health) else "degraded")
    return {
        "schema_version": 1,
        "generated_at": _iso_z(now),
        "refresh_seconds": REFRESH_SECONDS,
        "health": health,
        "source_health": source_health,
        "incidents": incidents,
        "news": deduped_news[:16],
        "assessment": {
            "global": sum(1 for row in incidents if row["scope"] == "global"),
            "regional": sum(1 for row in incidents if row["scope"] == "regional"),
            "local": sum(1 for row in incidents if row["scope"] == "local"),
            "cyber": sum(1 for row in incidents if row["type"] == "cyber"),
            "official": sum(1 for row in incidents if row.get("official")),
        },
    }


class IntelCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snapshot: dict = {
            "schema_version": 1,
            "generated_at": None,
            "health": "starting",
            "source_health": {},
            "incidents": [],
            "news": [],
            "assessment": {"global": 0, "regional": 0, "local": 0, "cyber": 0, "official": 0},
        }

    def get(self) -> dict:
        with self._lock:
            return json.loads(json.dumps(self._snapshot))

    def refresh(self) -> dict:
        snapshot = collect_snapshot()
        with self._lock:
            self._snapshot = snapshot
        return snapshot


CACHE = IntelCache()


class DashboardHandler(SimpleHTTPRequestHandler):
    server_version = "AlitaIntel/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self) -> None:
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/intel":
            self._send_json(CACHE.get())
            return
        if parsed.path == "/api/health":
            snapshot = CACHE.get()
            self._send_json({"status": snapshot.get("health"), "generated_at": snapshot.get("generated_at")})
            return
        super().do_GET()

    def do_POST(self) -> None:
        if urllib.parse.urlparse(self.path).path != "/api/refresh":
            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        try:
            self._send_json(CACHE.refresh())
        except Exception as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {self.address_string()} {fmt % args}")


def refresh_loop(stop: threading.Event, interval: int) -> None:
    while not stop.wait(interval):
        try:
            snapshot = CACHE.refresh()
            print(f"[collector] refreshed {snapshot['generated_at']} · {snapshot['health']} · {len(snapshot['incidents'])} incidents")
        except Exception as exc:
            print(f"[collector] refresh failed: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the live Alita cyber/outage dashboard")
    parser.add_argument("--host", default="127.0.0.1", help="listen address (default: loopback only)")
    parser.add_argument("--port", type=int, default=8765, help="listen port")
    parser.add_argument("--refresh", type=int, default=REFRESH_SECONDS, help="source refresh interval in seconds")
    args = parser.parse_args()

    print("[collector] initial refresh...")
    initial = CACHE.refresh()
    print(f"[collector] {initial['health']} · {len(initial['incidents'])} incidents · {len(initial['news'])} news items")

    stop = threading.Event()
    worker = threading.Thread(target=refresh_loop, args=(stop, max(60, args.refresh)), daemon=True)
    worker.start()
    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"[server] dashboard: http://{args.host}:{args.port}/")
    print(f"[server] live API:  http://{args.host}:{args.port}/api/intel")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        print("[server] stopped")


if __name__ == "__main__":
    main()
