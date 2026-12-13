from datetime import date, timedelta
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


spec = importlib.util.spec_from_file_location("generate_stats", Path(__file__).resolve().parents[1] / "scripts" / "generate_stats.py")
stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stats)


def calendar(today, count=0):
    return [{"date": (today - timedelta(days=offset)).isoformat(), "count": count} for offset in range(364, -1, -1)]


def repo(name, language="Python", **extra):
    return {"name": name, "language": language, "owner": {"login": "harrisong"},
            "private": False, "fork": False, "archived": False, "disabled": False, **extra}


class ProfileStatsTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 13)

    def test_calendar_pairs_exact_counts_with_dates_instead_of_color_levels(self):
        parser = stats.ContributionParser()
        for index, day in enumerate(calendar(self.today)):
            parser.feed(f'<td id="cell-{index}" data-date="{day["date"]}" data-level="4"></td>')
            label = "1,234 contributions" if index == 364 else "1 contribution" if index == 363 else "No contributions"
            parser.feed(f'<tool-tip for="cell-{index}"><strong>{label}</strong> on a day.</tool-tip>')
        days = parser.calendar(self.today)
        self.assertEqual(len(days), 365)
        self.assertEqual(days[0], {"date": "2025-12-14", "count": 0})
        self.assertEqual(days[-2]["count"], 1)
        self.assertEqual(days[-1]["count"], 1234)

    def test_incomplete_calendar_is_not_silently_filled_with_zeroes(self):
        parser = stats.ContributionParser()
        parser.feed('<td id="a" data-date="2026-12-13" data-level="4"></td>')
        with self.assertRaises(ValueError):
            parser.calendar(self.today)

    def test_calendar_request_uses_githubs_rolling_year_view(self):
        markup = "".join(f'<td id="day-{index}" data-date="{day["date"]}" data-count="0"></td>'
                         for index, day in enumerate(calendar(self.today)))
        with patch.object(stats, "fetch", return_value=markup) as fetch:
            days = stats.public_calendar("harrisong", self.today)
        fetch.assert_called_once_with("https://github.com/users/harrisong/contributions")
        self.assertEqual(len(days), 365)

    def test_calendar_supports_explicit_counts_and_leap_days(self):
        today = date(2024, 3, 1)
        parser = stats.ContributionParser()
        for index, day in enumerate(calendar(today, 2)):
            parser.feed(f'<rect id="d-{index}" data-date="{day["date"]}" data-count="2"/>')
        days = parser.calendar(today)
        self.assertIn({"date": "2024-02-29", "count": 2}, days)
        self.assertEqual(sum(day["count"] for day in days), 730)

    def test_project_filter_and_primary_language_counts(self):
        repos = [repo("one"), repo("two", "TypeScript"), repo("three"), repo("unknown", None),
                 repo("harrisong"), repo("fork", fork=True), repo("private", private=True),
                 repo("old", archived=True), repo("disabled", disabled=True),
                 repo("other", owner={"login": "someone-else"})]
        data = stats.summarize("harrisong", repos, calendar(self.today, 1), 7, 12, self.today)
        self.assertEqual(data["active_public_projects"], 4)
        self.assertEqual(data["languages"], [{"name": "Python", "projects": 2}, {"name": "TypeScript", "projects": 1}])
        self.assertEqual(data["annual_contributions"], 365)
        self.assertEqual(data["public_pull_requests"], 7)
        self.assertEqual(data["public_issues"], 12)

    def test_weekly_aggregation_covers_the_correct_364_days(self):
        days = calendar(self.today)
        days[-365]["count"] = 1000
        days[-364]["count"] = 2
        days[-358]["count"] = 3
        days[-1]["count"] = 8
        data = stats.summarize("harrisong", [], days, 0, 0, self.today)
        weeks = data["weekly_contributions"]
        self.assertEqual(len(weeks), 52)
        self.assertEqual(weeks[0]["count"], 5)
        self.assertEqual(weeks[-1]["count"], 8)
        self.assertEqual(sum(week["count"] for week in weeks), 13)
        self.assertEqual(weeks[-1]["to"], self.today.isoformat())

    def test_svg_escaping_empty_data_and_both_themes(self):
        data = stats.summarize("harrisong", [repo("one", '<script>&"')], calendar(self.today), 0, 0, self.today)
        for theme in stats.THEMES.values():
            for renderer in [stats.stats_svg, stats.languages_svg, stats.activity_svg]:
                svg = renderer(data, theme)
                root = ET.fromstring(svg)
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertNotIn("<script>", svg)
                self.assertNotIn("nan", svg.lower())
            data["languages"] = []
            self.assertIn("Language data will appear", stats.languages_svg(data, theme))

    def test_extra_languages_are_grouped_without_losing_counts(self):
        data = stats.summarize("harrisong", [repo(str(i), f"Language-{i}") for i in range(8)], calendar(self.today), 0, 0, self.today)
        svg = stats.languages_svg(data, stats.THEMES["light"])
        self.assertIn("Other", svg)
        self.assertIn("3 projects", svg)
        self.assertIn("8 projects with language data", svg)

    def test_authentication_is_not_attached_to_public_calendar_requests(self):
        requests = []

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return b"{}"

        def fake_open(request, timeout):
            requests.append(request)
            return Response()

        with patch.dict(stats.os.environ, {"GH_TOKEN": "test-only-token"}), patch.object(stats, "urlopen", fake_open):
            stats.fetch("https://api.github.com/users/harrisong", api=True)
            stats.fetch("https://github.com/users/harrisong/contributions")
        self.assertEqual(requests[0].get_header("Authorization"), "Bearer test-only-token")
        self.assertIsNone(requests[1].get_header("Authorization"))


if __name__ == "__main__":
    unittest.main()
