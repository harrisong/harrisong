# Profile charts

This is the profile README for [@harrisong](https://github.com/harrisong). The six SVGs in `assets/` provide light and dark versions of three charts. They are generated here and served by GitHub.

## Automatic updates

The **Refresh profile graphs** GitHub Actions workflow runs daily at **06:23 UTC**, when its code changes, and on manual dispatch. It uses the built-in `GITHUB_TOKEN`; no personal token or external stats-hosting account is required. GitHub may delay scheduled runs, and disables schedules on public repositories after 60 days without activity; re-enable the workflow in the Actions tab if needed.

To refresh manually: **Actions → Refresh profile graphs → Run workflow**.

## What the numbers mean

- **Contributions, past year:** the sum of daily counts shown on the public GitHub contribution calendar over the last 365 days. This follows GitHub’s contribution rules and its public visibility settings.
- **Active public projects:** public, non-fork, non-archived, enabled repositories owned by this account, excluding this profile repository.
- **Public pull requests / issues:** all-time public items authored by this account, including closed items.
- **Language mix:** how many active public projects use each primary language, as reported by GitHub. Repositories without a detected language are omitted from this chart. Additional languages are grouped into “Other” after the top five when needed.
- **Activity graph:** 52 consecutive seven-day contribution totals, ending on the update date.

The dates and aggregate chart data are available in [`assets/profile-data.json`](../assets/profile-data.json). Calendar requests are anonymous. The API token is only sent to `api.github.com`, and the API queries explicitly select public data. Failed or incomplete requests leave the previously published charts available.

## Local generation

Python 3.10 or newer, standard library only:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/generate_stats.py --username harrisong
```

An optional `GH_TOKEN` environment variable increases the REST API rate limit. It is never included in generated assets. The palette and SVG layout live in `scripts/generate_stats.py`; the introduction, latest highlights, and selected projects are edited directly in `README.md`.
