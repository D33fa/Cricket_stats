# Test Batsman Ranking

A small static site that ranks Test batsmen across the 2025–27 World Test
Championship cycle. Batsmen with fewer than 10 innings are left out.

- **World batsman rankings:** each innings is scored as the batsman's runs as a
  percentage of the **higher** of his own team's innings total and the
  opponent's matched innings total. First innings are paired against first
  innings and second against second.
- **By country:** only that country's batsmen, each innings scored as a
  percentage of their **own team's** innings total.

Either way, the ranking is the average over the batsman's innings. Arrows beside
the rank show places gained or lost since the most recently added Tests.

- **Form guide:** each batsman's average over his last 20 Test innings against
  his career average, using every Test in the archive. It lists batsmen with 10+
  innings this cycle and leaves out bowlers. A batsman with 20 or fewer career
  innings has no difference to show.
  - **Expected ave** blends the career, extra weight on the last 20 innings and
    a typical batsman's average. It is a long-run average, not a prediction of
    the next score.
  - **On watch** marks batsmen with 40+ career innings whose last 20 average is
    at least 30% below their average before that. The numbers behind both, and
    where they come from, are at the top of `build.py`.

## How it works

| | |
|---|---|
| `build.py` | Downloads the Cricsheet men's Test archive, keeps the matches in range, writes one row per batsman per innings to `data/innings.json`, and the form guide to `data/form.json`. Each match keeps the date it was first added, which is how the page knows what moved. Standard library only — nothing to install. |
| `index.html` | The site. Reads those files. Both rankings are averaged in the browser from the same data. The innings minimum is `MIN_INNINGS` in `index.html`. |
| `.github/workflows/update.yml` | Runs `build.py` daily on GitHub's servers, commits the result and publishes the site. |

The whole thing is static. GitHub Pages serves it for free and there is no
backend to pay for or maintain.

## Setting it up

1. Create a repository.
2. **Settings → Pages →** Source: *GitHub Actions*.
3. Push these files to `main`. That starts **Actions → Rebuild stats**, which
   downloads the archive, publishes the site and commits `data/innings.json`.
   It takes a couple of minutes.
4. The site is live at `https://<your-username>.github.io/<repo>/`.

If step 2 was missed, the run fails at the publishing step. Set it, then use
**Actions → Rebuild stats → Run workflow**.

After that it rebuilds itself every day. Note that GitHub pauses scheduled
workflows in a repository with no activity for 60 days; the daily commit keeps
it awake, but if the data ever stops moving, re-run it by hand once.

## Running it locally

```bash
python build.py                    # or: python build.py tests_male_json.zip
python -m http.server 8000         # then open http://localhost:8000
```

`python build.py --selftest` checks the metric against known cases, including a
follow-on, an unmatched fourth innings, and a worked example.

## Changing the range

Edit `FROM_DATE` and `TO_DATE` at the top of `build.py`, or set `WTC_FROM` and
`WTC_TO` as environment variables. The default covers the 2025–27 cycle from
the day after the previous final.

## Decisions worth knowing

- Every innings in which the batsman faced a ball counts. A batsman who did not
  come to the crease is not charged an innings.
- Not-outs count at face value — an unbeaten 10 is 10 runs, not a projection.
- Each innings percentage carries equal weight, so a share of a low-scoring Test
  counts as heavily as a share of a high-scoring one.
- In the world rankings, where the opponent never batted that innings, the batsman's own team total is
  the denominator, since no comparison exists.
- Innings totals are summed from deliveries, so they include extras and penalties.

- Cricsheet withholds matches involving Afghanistan, so the form guide misses them.

## Data

Ball-by-ball data from [Cricsheet](https://cricsheet.org), published under the
Open Data Commons Attribution Licence. If you publish anything derived from it,
credit Cricsheet.
