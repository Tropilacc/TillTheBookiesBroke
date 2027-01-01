"""Fictional schedule markup matching the observed desktop table structure."""
import unittest
from app.bookmakers.sportsbet_temp_schedule import discover_races


def meeting(code, venue, key, label="", timer="17:00", fixed=False, row_number=1):
    prefix = f"{code}-racing-section-row-{row_number}"
    cell = prefix + "-col-2"
    path = f"/{code}-racing/australia-nz/{venue}"
    icon = f'<i data-automation-id="{cell}-event-fixed-odds-icon"></i>' if fixed else ""
    return f"""
    <div data-automation-id="{code}-racing-section-content"><table><tbody><tr>
      <td data-automation-id="{prefix}-meeting-cell"><a href="{path}">
        <span data-automation-id="{prefix}-meeting-name">{venue}</span>
        <span data-automation-id="{prefix}-meeting-region">Australia</span>
      </a></td><td>Track report</td>
      <td data-automation-id="{cell}-event-cell">
        <a href="{path}/race-1-{key}" title="R1 Fictional Race">
          {icon}<div data-automation-id="{cell}-event-label">{label}</div><span>{timer}</span>
        </a>
      </td><td></td>
    </tr></tbody></table></div>
    """


class SportsbetTempScheduleTests(unittest.TestCase):
    def test_all_three_codes_and_ignore_sidebar(self):
        html = '<a href="/horse-racing/australia-nz/other/race-2-999">Next to jump</a>'
        html += meeting("horse", "fiction-a", 101, fixed=True)
        html += meeting("greyhound", "fiction-b", 102, "1,2,3", "")
        html += meeting("harness", "fiction-c", 103, "CLSD", "")
        races = discover_races(html)
        self.assertEqual([r.racing_code for r in races], ["THOROUGHBRED", "GREYHOUND", "HARNESS"])
        self.assertEqual([r.source_race_key for r in races], ["101", "102", "103"])
        self.assertEqual([r.status_hint for r in races], ["DISPLAYED_TIME", "DISPLAYED_RESULT", "DISPLAYED_CLOSED"])
        self.assertEqual(races[0].displayed_text, "17:00")
        self.assertTrue(races[0].fixed_odds_indicator)
        self.assertFalse(races[1].fixed_odds_indicator)

    def test_countdown_and_abandoned(self):
        self.assertEqual(discover_races(meeting("horse", "a", 101, timer="2m 11s"))[0].status_hint, "DISPLAYED_TIME")
        self.assertEqual(discover_races(meeting("greyhound", "b", 102, "ABND", ""))[0].status_hint, "DISPLAYED_ABANDONED")

    def test_negative_countdown_is_overdue_not_confirmed_started(self):
        race = discover_races(meeting("horse", "a", 101, timer="-49s"))[0]
        self.assertEqual(race.status_hint, "DISPLAYED_OVERDUE")
        self.assertEqual(race.displayed_text, "-49s")

    def test_unknown_does_not_imply_open(self):
        self.assertEqual(discover_races(meeting("horse", "a", 101, "TBC", ""))[0].status_hint, "UNKNOWN")

    def test_wrong_host(self):
        html = meeting("horse", "a", 101).replace('href="/horse', 'href="https://evil.example/horse')
        with self.assertRaisesRegex(ValueError, "host"):
            discover_races(html)

    def test_wrong_meeting(self):
        html = meeting("horse", "a", 101).replace("/a/race-1", "/b/race-1")
        with self.assertRaisesRegex(ValueError, "belong"):
            discover_races(html)

    def test_international_clock_title_with_matching_column(self):
        html = meeting("horse", "fiction-a", 101).replace("R1 Fictional Race", "11:45 Fictional Race")
        race = discover_races(html)[0]
        self.assertEqual(race.race_number, 1)
        self.assertEqual(race.title, "11:45 Fictional Race")
        html = html.replace("-col-2-", "-col-3-")
        with self.assertRaisesRegex(ValueError, "column and race URL disagree"):
            discover_races(html)

    def test_unknown_title_format_fails(self):
        with self.assertRaisesRegex(ValueError, "title format is unknown"):
            discover_races(meeting("horse", "fiction-a", 101).replace("R1 Fictional Race", "Fictional Race"))

    def test_title_disagrees(self):
        with self.assertRaisesRegex(ValueError, "disagree"):
            discover_races(meeting("horse", "a", 101).replace('title="R1', 'title="R2'))

    def test_conflicting_source_ids(self):
        with self.assertRaisesRegex(ValueError, "Conflicting source"):
            discover_races(meeting("horse", "a", 101) + meeting("greyhound", "b", 101))

    def test_missing_status(self):
        with self.assertRaisesRegex(ValueError, "Missing race status"):
            discover_races(meeting("horse", "a", 101).replace("-event-label", "-unrecognised"))

    def test_same_venue_and_race_number_in_two_rows(self):
        # Separate event IDs cannot be merged merely because the venue path matches.
        first = meeting("horse", "fiction-a", 101)
        second = meeting("horse", "fiction-a", 201, row_number=2)
        html = first.replace("</tbody></table></div>", "")
        html += second.split("<tbody>", 1)[1]
        races = discover_races(html)
        self.assertEqual([race.source_race_key for race in races], ["101", "201"])
        self.assertNotEqual(races[0].schedule_row, races[1].schedule_row)
        self.assertEqual(races[0].meeting_path, races[1].meeting_path)

    def test_conflicting_column_inside_same_row_is_rejected(self):
        first = meeting("horse", "fiction-a", 101)
        second = meeting("horse", "fiction-a", 201)
        # Insert a second same-number race cell in the first row.
        extra = second.split('<td data-automation-id="horse-racing-section-row-1-col-2-event-cell">')[1].split('</td>', 1)[0]
        extra = '<td data-automation-id="horse-racing-section-row-1-col-3-event-cell">' + extra.replace("-col-2-", "-col-3-") + '</td>'
        with self.assertRaisesRegex(ValueError, "column and race URL disagree"):
            discover_races(first.replace("</tr>", extra + "</tr>"))

    def test_empty_page(self):
        with self.assertRaisesRegex(ValueError, "No rendered schedule"):
            discover_races("<html></html>")


if __name__ == "__main__":
    unittest.main()
