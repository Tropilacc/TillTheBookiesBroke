"""Verify the identity of an authorised rendered greyhound race-page capture."""

import re
from urllib.parse import urljoin, urlparse

from app.bookmakers.sportsbet_temp import SOURCE_CODE, event_id_from_url
from app.bookmakers.sportsbet_temp_rendered import (
    RenderedHTML, parse_rendered_rows, single_element,
)


RACE_PATH = re.compile(r"/greyhound-racing/[^/]+/[^/]+/race-(\d+)-\d+/?\Z")
RACE_TITLE = re.compile(r"(\d+)m\s+R(\d+)\s+(.+)\Z")


def required_text(parent, automation_id):
    node = single_element(parent, automation_id)
    if node is None or not node.content().strip():
        raise ValueError("Missing required race header")
    return " ".join(node.content().split())


def parse_capture(html, race_url):
    """Confirm the selected tab and title refer to the requested public race.

    Meeting IDs, absolute start times, field completeness and market status
    are deliberately not guessed from a page snapshot.
    """
    event_id = event_id_from_url(race_url)
    url = urlparse(race_url)
    match = RACE_PATH.fullmatch(url.path)
    if match is None or url.username or url.password or url.port:
        raise ValueError("Expected a public greyhound race URL")
    race_number = int(match.group(1))
    clean_url = f"https://www.sportsbet.com.au{url.path.rstrip('/')}"

    document = RenderedHTML()
    document.feed(html)
    document.close()
    root = document.root
    selector = single_element(root, "racecard-event-selector-container")
    body = single_element(root, "racecard-body")
    if selector is None or body is None:
        raise ValueError("Full rendered greyhound race card required")
    selected = [
        node for node in selector.descendants()
        if node.tag == "a" and node.attrs.get("aria-current") == "page"
    ]
    if len(selected) != 1:
        raise ValueError("Selected race tab is missing or ambiguous")
    href = selected[0].attrs.get("href")
    if not href:
        raise ValueError("Selected race tab has no link")
    selected_url = urlparse(urljoin(clean_url, href))
    if (selected_url.scheme != "https"
            or selected_url.netloc != "www.sportsbet.com.au"
            or selected_url.path.rstrip("/") != url.path.rstrip("/")):
        raise ValueError("Capture selected race does not match the supplied URL")

    title = required_text(root, "racecard-header-title")
    title_match = RACE_TITLE.fullmatch(title)
    if title_match is None or int(title_match.group(2)) != race_number:
        raise ValueError("Race title does not match the selected race number")
    venue = required_text(root, "contextual-nav-title-select-heading")
    conditions = single_element(root, "racecard-track-conditions-status")
    clock = single_element(root, "racecard-clock")
    rows = parse_rendered_rows(html)
    return {
        "source_code": SOURCE_CODE,
        "racing_code": "GREYHOUND",
        "source_race_key": event_id,
        "race_url": clean_url,
        "venue_name": venue,
        "race_number": race_number,
        "race_name": title_match.group(3),
        "distance_metres": int(title_match.group(1)),
        "track_condition": conditions.content().strip() if conditions else None,
        "displayed_clock": clock.content().strip() if clock else None,
        "rows": rows,
    }
