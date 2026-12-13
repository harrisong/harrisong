"""Generate profile SVGs from public GitHub data, using only Python's stdlib."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


THEMES = {
    "light": {"bg": "#f8f7f2", "ink": "#183b3a", "muted": "#606c68", "line": "#dce2d5", "accent": "#ad4b2a", "soft": "#e6eddf", "graph": "#38775f"},
    "dark": {"bg": "#0d242e", "ink": "#eff4e9", "muted": "#aec4c6", "line": "#35505a", "accent": "#efb56e", "soft": "#1a3942", "graph": "#9bc6ab"},
}
COLORS = ["#689f7d", "#b28a4b", "#5e95ad", "#ac796e", "#8e85b5", "#8fa365", "#709d9c"]


class ContributionParser(HTMLParser):
    """Pair dated calendar cells with their exact public tooltip counts."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.tooltip = None
        self.text = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag in {"td", "rect"} and attrs.get("data-date") and attrs.get("id"):
            self.cells[attrs["id"]] = date.fromisoformat(attrs["data-date"])
            if "data-count" in attrs:
                self.counts[attrs["id"]] = int(attrs["data-count"])
        if tag == "tool-tip" and attrs.get("for"):
            self.tooltip = attrs["for"]
            self.text = []

    def handle_data(self, data):
        if self.tooltip is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag != "tool-tip" or self.tooltip is None:
            return
        match = re.match(r"^(No|[\d,]+) contributions?\b", "".join(self.text).strip())
        if match:
            self.counts[self.tooltip] = 0 if match[1] == "No" else int(match[1].replace(",", ""))
        self.tooltip = None

    def calendar(self, today):
        found = {day: self.counts[key] for key, day in self.cells.items() if key in self.counts}
        days = [today - timedelta(days=offset) for offset in range(364, -1, -1)]
        missing = [day for day in days if day not in found]
        if missing or any(found[day] < 0 for day in days if day in found):
            raise ValueError("GitHub's public contribution calendar was incomplete; retaining the existing charts")
        return [{"date": day.isoformat(), "count": found[day]} for day in days]


def fetch(url, api=False):
    headers = {"User-Agent": "harrisong-profile-stats", "Accept": "application/vnd.github+json" if api else "text/html", "Accept-Language": "en-US"}
    # Authentication is only sent to the GitHub API. Calendar data is anonymous.
    if api and os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        result = response.read().decode("utf-8")
    return json.loads(result) if api else result


def repositories(user):
    result = []
    page = 1
    while True:
        batch = fetch(f"https://api.github.com/users/{user}/repos?type=owner&per_page=100&page={page}", api=True)
        if not isinstance(batch, list):
            raise ValueError("Unexpected repository response")
        result.extend(batch)
        if len(batch) < 100:
            return result
        page += 1


def public_count(user, kind):
    query = urlencode({"q": f"author:{user} is:{kind} is:public", "per_page": 1})
    result = fetch(f"https://api.github.com/search/issues?{query}", api=True)
    if result.get("incomplete_results") or not isinstance(result.get("total_count"), int):
        raise ValueError("GitHub search returned incomplete counts")
    return result["total_count"]


def public_calendar(user, today):
    parser = ContributionParser()
    # The default view is rolling. from/to parameters select a calendar year.
    parser.feed(fetch(f"https://github.com/users/{user}/contributions"))
    return parser.calendar(today)


def summarize(user, repos, calendar, prs, issues, today):
    active = [repo for repo in repos if repo.get("private") is False and repo.get("fork") is False
              and repo.get("archived") is False and not repo.get("disabled")
              and repo.get("owner", {}).get("login", "").lower() == user.lower()
              and repo.get("name", "").lower() != user.lower()]
    languages = Counter(repo["language"] for repo in active if repo.get("language"))
    recent = calendar[-364:]
    weekly = [{"from": recent[i]["date"], "to": recent[i + 6]["date"],
               "count": sum(day["count"] for day in recent[i:i + 7])} for i in range(0, 364, 7)]
    return {
        "username": user,
        "updated": today.isoformat(),
        "annual_contributions": sum(day["count"] for day in calendar),
        "active_public_projects": len(active),
        "public_pull_requests": prs,
        "public_issues": issues,
        "languages": [{"name": name, "projects": count} for name, count in sorted(languages.items(), key=lambda item: (-item[1], item[0]))],
        "weekly_contributions": weekly,
    }


def text(x, y, value, color, size=13, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>'


def card(width, height, title, description, theme, content):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">
<title id="title">{escape(title)}</title><desc id="description">{escape(description)}</desc>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="{theme['bg']}" stroke="{theme['line']}"/>
<g font-family="Segoe UI, Ubuntu, Arial, sans-serif">{''.join(content)}</g>
</svg>
'''


def stats_svg(data, theme):
    metrics = [
        ("Contributions · past year", data["annual_contributions"], "↗"),
        ("Active public projects", data["active_public_projects"], "⌘"),
        ("Public pull requests", data["public_pull_requests"], "+"),
        ("Public issues opened", data["public_issues"], "#"),
    ]
    content = [text(24, 35, "GitHub at a glance", theme["ink"], 19, 600), text(24, 56, "A snapshot of my public work", theme["muted"], 11)]
    for index, (label, value, icon) in enumerate(metrics):
        y = 96 + index * 42
        content.extend([
            f'<rect x="24" y="{y - 17}" width="27" height="27" rx="7" fill="{theme["soft"]}"/>',
            text(37.5, y + 2, icon, theme["accent"], 17, 600, "middle"),
            text(64, y + 1, label, theme["muted"], 13),
            text(376, y + 2, f"{value:,}", theme["ink"], 19, 650, "end"),
        ])
    content.append(text(24, 260, f"Updated {data['updated']} · UTC", theme["muted"], 10))
    description = "; ".join(f"{label}: {value:,}" for label, value, _ in metrics)
    return card(400, 280, "Cheuk Ming Ng's GitHub statistics", description, theme, content)


def languages_svg(data, theme):
    content = [text(24, 35, "Language mix", theme["ink"], 19, 600), text(24, 56, "Primary language by active public project", theme["muted"], 11)]
    languages = data["languages"]
    displayed = languages[:6]
    if len(languages) > 6:
        displayed = languages[:5] + [{"name": "Other", "projects": sum(item["projects"] for item in languages[5:])}]
    total = sum(item["projects"] for item in languages)
    for index, item in enumerate(displayed):
        y = 91 + index * 27
        width = round(item["projects"] / total * 157, 2)
        label = item["name"] if len(item["name"]) <= 15 else item["name"][:14] + "…"
        content.extend([
            text(24, y, label, theme["ink"], 13, 500),
            f'<rect x="139" y="{y - 8}" width="157" height="7" rx="3.5" fill="{theme["soft"]}"/>',
            f'<rect x="139" y="{y - 8}" width="{width}" height="7" rx="3.5" fill="{COLORS[index]}"/>',
            text(376, y, f"{item['projects']} {'project' if item['projects'] == 1 else 'projects'}", theme["muted"], 11, anchor="end"),
        ])
    if not languages:
        content.append(text(24, 120, "Language data will appear as projects grow.", theme["muted"], 12))
    content.append(text(24, 260, f"{total} projects with language data · Forks excluded", theme["muted"], 10))
    description = "; ".join(f"{item['name']}: {item['projects']} projects" for item in languages) or "No language data yet"
    return card(400, 280, "Languages across Cheuk Ming Ng's public projects", description, theme, content)


def activity_svg(data, theme):
    weeks = data["weekly_contributions"]
    ceiling = max(4, math.ceil(max(week["count"] for week in weeks) / 4) * 4)
    left, top, width, height = 51, 85, 744, 124
    bottom = top + height
    points = [(round(left + index * width / (len(weeks) - 1), 2), round(bottom - week["count"] / ceiling * height, 2)) for index, week in enumerate(weeks)]
    content = [
        text(24, 35, "Contribution activity", theme["ink"], 20, 600),
        text(24, 57, "Seven-day totals · last 52 weeks", theme["muted"], 12),
        text(796, 36, f"{sum(week['count'] for week in weeks):,} contributions", theme["accent"], 13, 600, "end"),
    ]
    for tick in range(5):
        value = ceiling * tick // 4
        y = bottom - tick / 4 * height
        content.extend([
            f'<path d="M {left} {y} H {left + width}" stroke="{theme["line"]}" stroke-width="1"/>',
            text(40, y + 4, value, theme["muted"], 10, anchor="end"),
        ])
    path = "M " + " L ".join(f"{x} {y}" for x, y in points)
    content.extend([
        f'<path d="{path} L {left + width} {bottom} L {left} {bottom} Z" fill="{theme["graph"]}" opacity="0.12"/>',
        f'<path d="{path}" stroke="{theme["graph"]}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>',
    ])
    for index, ((x, y), week) in enumerate(zip(points, weeks)):
        if week["count"]:
            label = f"{week['from']} to {week['to']}: {week['count']} contributions"
            color = theme["accent"] if index == len(weeks) - 1 else theme["graph"]
            content.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{color}"><title>{escape(label)}</title></circle>')
    for index in [round(step * (len(weeks) - 1) / 5) for step in range(6)]:
        label = date.fromisoformat(weeks[index]["to"]).strftime("%b %d")
        content.append(text(points[index][0], 231, label, theme["muted"], 10, anchor="middle"))
    content.append(text(24, 263, f"GitHub public contribution calendar · Updated {data['updated']} UTC", theme["muted"], 10))
    description = f"Weekly contribution totals from {weeks[0]['from']} through {weeks[-1]['to']}. Total: {sum(week['count'] for week in weeks)}."
    return card(824, 282, "Cheuk Ming Ng's contribution activity", description, theme, content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default="harrisong")
    parser.add_argument("--output", type=Path, default=Path("assets"))
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", args.username):
        parser.error("Invalid GitHub username")
    today = datetime.now(timezone.utc).date()
    with ThreadPoolExecutor(max_workers=4) as pool:
        repos = pool.submit(repositories, args.username)
        calendar = pool.submit(public_calendar, args.username, today)
        prs = pool.submit(public_count, args.username, "pr")
        issues = pool.submit(public_count, args.username, "issue")
        data = summarize(args.username, repos.result(), calendar.result(), prs.result(), issues.result(), today)
    # Fetch and validate all inputs before replacing any last-known-good images.
    files = {"profile-data.json": json.dumps(data, indent=2, ensure_ascii=False) + "\n"}
    for name, theme in THEMES.items():
        files[f"stats-{name}.svg"] = stats_svg(data, theme)
        files[f"languages-{name}.svg"] = languages_svg(data, theme)
        files[f"activity-{name}.svg"] = activity_svg(data, theme)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (args.output / name).write_text(content, encoding="utf-8")
    print(f"Updated {len(files)} profile assets for {args.username}: {data['active_public_projects']} projects, {data['annual_contributions']} yearly contributions")


if __name__ == "__main__":
    main()
