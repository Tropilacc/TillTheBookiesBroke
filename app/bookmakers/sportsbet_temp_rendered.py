"""Read an authorised, locally saved rendered Sportsbet greyhound race card.

This is a diagnostic only. It makes no network requests, does not click
anything, and does not write race data or send alerts.
"""

import argparse
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
import re

from app.bookmakers.sportsbet_temp import SOURCE_NAME, decimal_price


ROW_ID = re.compile(r"racecard-outcome-(\d+)\Z")
RUNNER_NAME = re.compile(r"(\d+)\.\s+(.+)\Z")
DECIMAL_ODDS = re.compile(r"\d+(?:\.\d+)?\Z")
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


@dataclass
class Element:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    @property
    def automation_id(self):
        return self.attrs.get("data-automation-id", "")

    def descendants(self):
        for child in self.children:
            if isinstance(child, Element):
                yield child
                yield from child.descendants()

    def content(self):
        return "".join(
            child.content() if isinstance(child, Element) else child
            for child in self.children
        )


class RenderedHTML(HTMLParser):
    """A small HTML tree for offline inspection; no scripts are executed."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Element(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Element(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def single_element(parent, automation_id):
    matches = [
        node for node in parent.descendants()
        if node.automation_id == automation_id
    ]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous elements for {automation_id}")
    return matches[0] if matches else None


def has_class_prefix(node, prefix):
    return any(part.startswith(prefix) for part in node.attrs.get("class", "").split())


def class_elements(parent, prefix):
    return [node for node in parent.descendants() if has_class_prefix(node, prefix)]


def verify_columns(body):
    """Only accept the observed fixed Win/Place layout and named fluc slots."""
    for column, label in ((0, "WinFixed"), (1, "PlaceFixed")):
        header = single_element(body, f"racecard-{column}-L-sorter")
        if header is None or "".join(header.content().split()) != label:
            raise ValueError("Fixed win/place column labels not verified")
    labels = class_elements(body, "priceFlucsLabelsContainer_")
    if not labels:
        return False
    if len(labels) != 1:
        raise ValueError("Ambiguous fluctuation column labels")
    names = [
        node.content().strip() for node in class_elements(
            labels[0], "priceFlucsLabelTextDesktop_"
        )
    ]
    return names == ["Open", "Fluc 1", "Fluc 2"]


def read_fluctuations(row, verified_labels):
    """Preserve the displayed slot order without inventing timestamps."""
    if not verified_labels:
        return None, []
    containers = class_elements(row, "priceFlucsContainer_")
    if not containers:
        return None, []
    if len(containers) != 1:
        raise ValueError("Ambiguous runner fluctuation group")
    cells = class_elements(containers[0], "priceFlucsTextDesktop_")
    if len(cells) != 3:
        # Never shift a later price into the opening slot.
        return None, []
    values = []
    for cell in cells:
        text = cell.content().strip()
        values.append(decimal_price(text) if DECIMAL_ODDS.fullmatch(text) else None)
    return values[0], values[1:]


def read_price(row, column, outcome_id):
    # Only the observed greyhound fixed win/place racecard layout is supported.
    wrapper = single_element(row, f"racecard-outcome-{column}-L-price")
    if wrapper is None:
        return None

    button_id = f"outcome-{outcome_id}-in-bet-slip-false-disabled-false-odds-button"
    button = single_element(wrapper, button_id)
    if button is None or "disabled" in button.attrs:
        return None
    price = single_element(button, button_id + "-text")
    if price is None:
        return None
    value = price.content().strip()
    if not DECIMAL_ODDS.fullmatch(value):
        return None
    return decimal_price(value)


def parse_rendered_rows(html):
    """Return visible runner identities and displayed fixed prices.

    Missing or unavailable quotes stay None. A partial HTML sample is not
    evidence of a whole field, an open market, or a race identity.
    """
    document = RenderedHTML()
    document.feed(html)
    document.close()
    body = single_element(document.root, "racecard-body")
    verified_labels = verify_columns(body) if body is not None else False
    scope = body if body is not None else document.root
    rows = []
    outcome_ids = set()
    runner_numbers = set()

    for row in scope.descendants():
        match = ROW_ID.fullmatch(row.automation_id)
        if match is None:
            continue
        outcome_id = match.group(1)
        runner_name = single_element(row, "racecard-outcome-name")
        scratched_name = single_element(row, "racecard-outcome-scratched")
        if runner_name is not None and scratched_name is not None:
            raise ValueError("Conflicting runner status")
        if runner_name is None and scratched_name is None:
            raise ValueError("Runner name missing")
        scratched = scratched_name is not None
        runner_name = scratched_name if scratched else runner_name
        # The first span contains the number and name; the next is the box.
        spans = [node for node in runner_name.descendants() if node.tag == "span"]
        name_match = RUNNER_NAME.fullmatch(spans[0].content().strip()) if spans else None
        if name_match is None:
            raise ValueError("Unrecognised runner name")
        runner_number = int(name_match.group(1))
        if outcome_id in outcome_ids or runner_number in runner_numbers:
            raise ValueError("Duplicate runner identity")
        outcome_ids.add(outcome_id)
        runner_numbers.add(runner_number)
        name = name_match.group(2).strip()
        vacant_box = scratched and bool(re.fullmatch(r"Vacant Box\s+\d+", name, re.I))
        opening, fluctuations = (None, []) if scratched else read_fluctuations(row, verified_labels)
        rows.append({
            "source_runner_key": outcome_id,
            "runner_number": runner_number,
            "runner_name": name,
            "scratched": scratched,
            "vacant_box": vacant_box,
            "reported_opening_price": opening,
            "reported_fluctuations": fluctuations,
            "win_price": None if scratched else read_price(row, 0, outcome_id),
            "place_price": None if scratched else read_price(row, 1, outcome_id),
        })

    if not rows:
        raise ValueError("No rendered runner cards found")
    return sorted(rows, key=lambda row: row["runner_number"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path,
                        help="Locally saved rendered runner cards")
    args = parser.parse_args()
    try:
        rows = parse_rendered_rows(args.html.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        print(f"Parser failed: {error}")
        return 1
    print(f"Source: {SOURCE_NAME}")
    print(f"Visible runner cards: {len(rows)} (field completeness unknown)")
    print(f'Scratched/vacant entries: {sum(row["scratched"] for row in rows)}')
    for row in rows:
        prefix = f'{row["runner_number"]}. {row["runner_name"]} [{row["source_runner_key"]}]'
        if row["scratched"]:
            print(prefix + (" | VACANT BOX" if row["vacant_box"] else " | SCRATCHED"))
            continue
        def display(price):
            return str(price) if price is not None else "Unavailable"

        flucs = ", ".join(display(price) for price in row["reported_fluctuations"])
        print(f'{prefix} | Open: {display(row["reported_opening_price"])} | '
              f'Flucs: {flucs or "Unavailable"} | '
              f'Win: {display(row["win_price"])} | Place: {display(row["place_price"])}')
    print("Offline diagnostics only. No database writes or Discord alerts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
