from decimal import Decimal
import unittest

from app.bookmakers.sportsbet_temp_rendered import parse_rendered_rows


def price(outcome_id, column, text, disabled=False):
    button_id = (
        f"outcome-{outcome_id}-in-bet-slip-false-"
        f"disabled-{str(disabled).lower()}-odds-button"
    )
    return (
        f'<div data-automation-id="racecard-outcome-{column}-L-price">'
        f'<button data-automation-id="{button_id}">'
        f'<span data-automation-id="{button_id}-text">{text}</span>'
        '<span>Fav</span></button></div>'
    )


def card(outcome_id="123", number=1, name="Fictional Runner", win="5.00",
         place="2.00", disabled=False, extra=""):
    return (
        f'<div data-automation-id="racecard-outcome-{outcome_id}">'
        '<div data-automation-id="racecard-outcome-name">'
        f'<span>{number}. {name}</span><span>&nbsp;({number})</span></div>'
        + price(outcome_id, 0, win, disabled)
        + price(outcome_id, 1, place, disabled)
        + extra + '</div>'
    )


class RenderedSportsbetTests(unittest.TestCase):
    def test_visible_runner_and_prices(self):
        rows = parse_rendered_rows(card(name="Fictional &amp; Fast"))
        self.assertEqual(rows, [{
            "source_runner_key": "123", "runner_number": 1,
            "runner_name": "Fictional & Fast",
            "scratched": False, "vacant_box": False,
            "reported_opening_price": None, "reported_fluctuations": [],
            "win_price": Decimal("5.0000"), "place_price": Decimal("2.0000"),
        }])

    def test_multiple_rows_sorted(self):
        rows = parse_rendered_rows(card("456", 2) + card("123", 1))
        self.assertEqual([r["source_runner_key"] for r in rows], ["123", "456"])

    def test_unavailable_prices(self):
        row = parse_rendered_rows(card(win="-", place="1.00"))[0]
        self.assertIsNone(row["win_price"])
        self.assertIsNone(row["place_price"])

    def test_disabled_prices_not_usable(self):
        row = parse_rendered_rows(card(disabled=True))[0]
        self.assertIsNone(row["win_price"])
        self.assertIsNone(row["place_price"])

    def test_unrelated_price_ignored(self):
        row = parse_rendered_rows(card(extra=price("999", 2, "99.00")))[0]
        self.assertEqual(row["win_price"], Decimal("5.0000"))

    def test_duplicate_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            parse_rendered_rows(card() + card())

    def test_duplicate_column_rejected(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            parse_rendered_rows(card(extra=price("123", 0, "7.00")))

    def test_no_rendered_cards(self):
        with self.assertRaisesRegex(ValueError, "No rendered runner cards"):
            parse_rendered_rows("<html><script>var x = 1;</script></html>")

    def test_missing_name_rejected(self):
        with self.assertRaisesRegex(ValueError, "Runner name missing"):
            parse_rendered_rows('<div data-automation-id="racecard-outcome-123"></div>')


def body(cards, win_label="Win <br>Fixed", labels=("Open", "Fluc 1", "Fluc 2")):
    return (
        '<div data-automation-id="racecard-body">'
        '<button data-automation-id="racecard-0-L-sorter">' + win_label + '</button>'
        '<button data-automation-id="racecard-1-L-sorter">Place <br>Fixed</button>'
        '<div class="priceFlucsLabelsContainer_test">'
        + "".join(f'<span class="priceFlucsLabelTextDesktop_test">{label}</span>'
                  for label in labels)
        + '</div>' + cards + '</div>'
    )


def fluc_cells(*values):
    return '<div class="priceFlucsContainer_test">' + "".join(
        f'<span class="priceFlucsTextDesktop_test">{value}</span>'
        for value in values
    ) + '</div>'


def scratched_card(outcome_id="456", number=2, name="Vacant Box 2"):
    return (
        f'<div data-automation-id="racecard-outcome-{outcome_id}">'
        '<div data-automation-id="racecard-outcome-scratched">'
        f'<span>{number}. {name}</span><span>({number})</span></div>'
        + price(outcome_id, 0, "5.00") + '</div>'
    )


class FullCardTests(unittest.TestCase):
    def test_open_and_fluctuation_slots(self):
        row = parse_rendered_rows(body(card(extra=fluc_cells("5.00", "6.00", "4.00"))))[0]
        self.assertEqual(row["reported_opening_price"], Decimal("5.0000"))
        self.assertEqual(row["reported_fluctuations"], [Decimal("6.0000"), Decimal("4.0000")])

    def test_partial_slots_not_shifted(self):
        row = parse_rendered_rows(body(card(extra=fluc_cells("-", "6.00", "4.00"))))[0]
        self.assertIsNone(row["reported_opening_price"])
        self.assertEqual(row["reported_fluctuations"], [Decimal("6.0000"), Decimal("4.0000")])

    def test_missing_cell_count_not_guessed(self):
        row = parse_rendered_rows(body(card(extra=fluc_cells("6.00", "4.00"))))[0]
        self.assertIsNone(row["reported_opening_price"])
        self.assertEqual(row["reported_fluctuations"], [])

    def test_unknown_fluctuation_labels_not_guessed(self):
        row = parse_rendered_rows(body(card(extra=fluc_cells("5.00", "6.00", "4.00")),
                                       labels=("Recent", "Earlier", "Oldest")))[0]
        self.assertIsNone(row["reported_opening_price"])

    def test_wrong_market_labels_rejected(self):
        with self.assertRaisesRegex(ValueError, "column labels"):
            parse_rendered_rows(body(card(), win_label="Win Tote"))

    def test_scratch_and_vacant_no_prices(self):
        rows = parse_rendered_rows(body(card() + scratched_card()
                                       + scratched_card("789", 3, "Fictional Scratching")))
        self.assertFalse(rows[0]["scratched"])
        self.assertTrue(rows[1]["scratched"])
        self.assertTrue(rows[1]["vacant_box"])
        self.assertIsNone(rows[1]["win_price"])
        self.assertTrue(rows[2]["scratched"])
        self.assertFalse(rows[2]["vacant_box"])
        self.assertIsNone(rows[2]["win_price"])

    def test_cards_outside_body_ignored(self):
        rows = parse_rendered_rows(body(card()) + card("999", 9))
        self.assertEqual(len(rows), 1)
