import logging
import re
import urllib.parse

from plugins.feedretriever.feedpoller import FeedPoller
from plugins.feedretriever.pollerfactory import PollerFactory

from utils import auto_requests, str_utils

DAGENS_ORD_URL = "https://svenska.se/api/dagensord"
DAGENS_ORD_LINK_BASE = "https://svenska.se/?q="
DAGENS_ORD_DEFAULT_TITLE = "Dagens ord"


def _clean_html(raw_html):
    text = re.sub(r"<[^>]+>", "", raw_html)
    return str_utils.sanitize_string(str_utils.unescape_entities(text))


def _extract_definitions(results, dict_name, preferred_id=None):
    hits = results.get(dict_name, {}).get("hits", {}).get("hits", [])
    if not hits:
        return []

    ordered_hits = list(hits)
    if preferred_id is not None:
        preferred_id = str(preferred_id)
        ordered_hits.sort(
            key=lambda h: str(h.get("_source", {}).get("l_nr") or h.get("_id") or "")
            != preferred_id
        )

    for hit in ordered_hits:
        source = hit.get("_source", {})
        meanings = source.get("huvudbetydelser") or []
        definitions = []
        for meaning in meanings:
            raw_def = meaning.get("definition_full")
            if raw_def:
                cleaned = _clean_html(raw_def)
                if cleaned:
                    definitions.append(cleaned)
        if definitions:
            return definitions

    return []


class DagensOrdEntry:
    def __init__(self, link, title, published_parsed=None):
        self.link = link
        self.title = title
        self.published_parsed = published_parsed

    def __contains__(self, param):
        return param == "published_parsed" and self.published_parsed is not None


class DagensOrdFeedMeta:
    def __init__(self):
        # FeedPoller only uses this title if no custom title is set when the feed is created
        self.title = DAGENS_ORD_DEFAULT_TITLE


class DagensOrdFeed:
    def __init__(self, entries):
        self.entries = entries
        self.bozo = 1 if not entries else 0
        self.feed = DagensOrdFeedMeta()


@PollerFactory.register(DAGENS_ORD_URL)
class DagensOrdPoller(FeedPoller):
    def read(self, url, modified=None, etag=None):
        logging.info("DagensOrdPoller.read")
        response = auto_requests.get(url)
        if not response or response.status_code != 200:
            logging.error("DagensOrdPoller.read failed request: %r", response)
            return DagensOrdFeed([])

        try:
            data = response.json()
        except Exception as e:
            logging.error("DagensOrdPoller.read JSON error: %r", e)
            return DagensOrdFeed([])

        entry_data = data.get("entry") or {}
        word = entry_data.get("ortografi")
        if not word:
            logging.error("DagensOrdPoller.read missing word in response")
            return DagensOrdFeed([])

        word = str_utils.sanitize_string(word)
        entry_id = entry_data.get("id")
        results = data.get("results") or {}

        definitions = _extract_definitions(results, "so", preferred_id=entry_id)
        if not definitions:
            definitions = _extract_definitions(results, "saol")

        if not definitions:
            logging.error("DagensOrdPoller.read missing definitions for word: %s", word)
            return DagensOrdFeed([])

        title = f"{word} - {'; '.join(definitions)}"
        link = f"{DAGENS_ORD_LINK_BASE}{urllib.parse.quote(word)}"

        publication_year = data.get("publication_year")
        day_of_year = data.get("day_of_year")
        published_parsed = None
        if isinstance(publication_year, int) and isinstance(day_of_year, int):
            published_parsed = (publication_year, day_of_year)

        return DagensOrdFeed([DagensOrdEntry(link, title, published_parsed)])

    def reset_latest(self):
        self.last_entry = None
