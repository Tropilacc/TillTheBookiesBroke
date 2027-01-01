"""Discover race references from a saved rendered Sportsbet schedule.

Offline diagnostics only: a discovered race is not an authorised live feed,
a verified meeting identity, a confirmed start time, or a usable market.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
from urllib.parse import urlsplit

from app.bookmakers.sportsbet_temp import SOURCE_NAME
from app.bookmakers.sportsbet_temp_rendered import RenderedHTML, single_element


HOST = "www.sportsbet.com.au"
RACING_CODES = {
    "horse": "THOROUGHBRED",
    "greyhound": "GREYHOUND",
    "harness": "HARNESS",
}
MEETING_PATH = re.compile(r"/(horse|greyhound|harness)-racing/[a-z0-9-]+/[a-z0-9-]+")
RACE_SUFFIX = re.compile(r"/race-([1-9]\d*)-([1-9]\d*)")


@dataclass(frozen=True)
class RaceReference:
    racing_code: str
    meeting_name: str
    region: str
    meeting_path: str
    schedule_row: str  # Capture-local grouping only, not a source meeting ID.
    race_number: int
    source_race_key: str
    race_url: str
    title: str
    displayed_text: str
    status_hint: str
    fixed_odds_indicator: bool


def text_of(element):
    return " ".join(element.content().split()) if element is not None else ""


def require_one_link(cell):
    links = [node for node in cell.descendants() if node.tag == "a"]
    if len(links) != 1:
        raise ValueError("Schedule cell must contain exactly one link")
    return links[0]


def local_path(link):
    """Accept only exact Sportsbet public paths; never follow the links."""
    href = link.attrs.get("href", "")
    parts = urlsplit(href)
    if (parts.scheme, parts.netloc) not in (("", ""), ("https", HOST)):
        raise ValueError("Unexpected link host or scheme")
    if parts.query or parts.fragment:
        raise ValueError("Unexpected query or fragment in schedule link")
    return parts.path


def status_hint(label, displayed_text):
    if label == "CLSD":
        return "DISPLAYED_CLOSED"
    if label == "ABND":
        return "DISPLAYED_ABANDONED"
    if re.fullmatch(r"\d+(?:,\s*\d+)+", label):
        return "DISPLAYED_RESULT"
    if not label and re.fullmatch(r"-(?:\d+m(?:\s+\d+s)?|\d+s)", displayed_text):
        return "DISPLAYED_OVERDUE"
    if not label and re.fullmatch(r"(?:\d+h(?:\s+\d+m)?|\d+m(?:\s+\d+s)?|\d+s|\d{1,2}:\d{2})", displayed_text):
        return "DISPLAYED_TIME"
    return "UNKNOWN"


def read_meeting_row(row, prefix, racing_code):
    meeting_cells = [
        cell for cell in row.descendants()
        if cell.tag == "td" and re.fullmatch(prefix + r"-section-row-\d+-meeting-cell", cell.automation_id)
    ]
    if len(meeting_cells) != 1:
        raise ValueError("Missing or ambiguous meeting cell")
    meeting = meeting_cells[0]
    row_id = meeting.automation_id.removesuffix("-meeting-cell")
    name = text_of(single_element(meeting, row_id + "-meeting-name"))
    region = text_of(single_element(meeting, row_id + "-meeting-region"))
    meeting_path = local_path(require_one_link(meeting))
    if not name or not region or not MEETING_PATH.fullmatch(meeting_path):
        raise ValueError("Unverified schedule meeting")
    if not meeting_path.startswith("/" + prefix + "/"):
        raise ValueError("Meeting racing code does not match its section")

    references = []
    for cell in row.descendants():
        if cell.tag != "td" or not re.fullmatch(row_id + r"-col-\d+-event-cell", cell.automation_id):
            continue
        link = require_one_link(cell)
        path = local_path(link)
        if not path.startswith(meeting_path + "/"):
            raise ValueError("Race link does not belong to its meeting")
        match = RACE_SUFFIX.fullmatch(path[len(meeting_path):])
        if not match:
            raise ValueError("Unverified race link")
        race_number = int(match.group(1))
        title = link.attrs.get("title", "").strip()
        column = re.fullmatch(row_id + r"-col-(\d+)-event-cell", cell.automation_id)
        # The first two columns are meeting/track report; column 2 is R1.
        if int(column.group(1)) != race_number + 1:
            raise ValueError("Schedule column and race URL disagree")
        # Overseas race titles sometimes begin with a local clock, not R1.
        # In that format the verified table column and URL establish the number.
        if not (re.match(rf"R{race_number}\b", title, re.I)
                or re.match(r"(?:[01]?\d|2[0-3]):[0-5]\d\b", title)):
            raise ValueError("Race title and URL disagree or title format is unknown")
        cell_id = cell.automation_id.removesuffix("-event-cell")
        label_node = single_element(cell, cell_id + "-event-label")
        if label_node is None:
            raise ValueError("Missing race status label")
        label = text_of(label_node)
        displayed_text = text_of(cell)
        fixed = single_element(cell, cell_id + "-event-fixed-odds-icon") is not None
        references.append(RaceReference(
            racing_code, name, region, meeting_path, row_id, race_number,
            match.group(2), "https://" + HOST + path, title, displayed_text,
            status_hint(label, displayed_text), fixed,
        ))
    if not references:
        raise ValueError("Meeting contains no verified race links")
    return references


def discover_races(html):
    """Read the desktop schedule tables, ignoring the separate Next to Jump bar."""
    document = RenderedHTML()
    document.feed(html)
    document.close()
    by_id = {}
    by_row_race = {}
    for path_code, racing_code in RACING_CODES.items():
        prefix = path_code + "-racing"
        section = single_element(document.root, prefix + "-section-content")
        if section is None:
            continue
        tables = [node for node in section.descendants() if node.tag == "table"]
        if len(tables) != 1:
            raise ValueError("Missing or ambiguous schedule table for " + racing_code)
        for row in tables[0].descendants():
            if row.tag != "tr":
                continue
            for race in read_meeting_row(row, prefix, racing_code):
                identity = (race.schedule_row, race.race_number)
                if race.source_race_key in by_id and by_id[race.source_race_key] != race:
                    raise ValueError("Conflicting source race identity")
                if identity in by_row_race and by_row_race[identity] != race.source_race_key:
                    raise ValueError("Conflicting race numbers inside one schedule row")
                by_id[race.source_race_key] = race
                by_row_race[identity] = race.source_race_key

    if not by_id:
        raise ValueError("No rendered schedule races found")
    return list(by_id.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--list", action="store_true", help="Show every discovered race")
    args = parser.parse_args()
    try:
        races = discover_races(args.html.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        print(f"Schedule parser failed: {error}")
        return 1

    print(f"Source: {SOURCE_NAME}")
    for code in RACING_CODES.values():
        matches = [race for race in races if race.racing_code == code]
        meetings = {race.schedule_row for race in matches}
        print(f"{code}: {len(meetings)} schedule rows, {len(matches)} race links")
    print(f"Total race links: {len(races)} (schedule completeness unverified)")
    # A venue can appear in multiple rows. Do not invent a durable meeting ID.
    venue_rows = {}
    for race in races:
        venue_rows.setdefault(race.meeting_path, set()).add(race.schedule_row)
    ambiguous_paths = {path: rows for path, rows in venue_rows.items() if len(rows) > 1}
    print(f"Venue paths with multiple schedule rows: {len(ambiguous_paths)}")
    for path, rows in sorted(ambiguous_paths.items()):
        print(f"  {path}: {len(rows)} separate rows; meeting mapping unverified")
    for status, count in sorted(Counter(race.status_hint for race in races).items()):
        print(f"  {status}: {count}")
    print(f"Fixed odds icon displayed: {sum(race.fixed_odds_indicator for race in races)}")
    if args.list:
        for race in races:
            print(f"{race.racing_code} | {race.meeting_name} | R{race.race_number} | "
                  f"{race.displayed_text or 'Unknown'} | {race.schedule_row} | {race.race_url}")
    print("Offline diagnostics only. No network requests, database writes or Discord alerts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
