#!/usr/bin/env python3
"""Build the Test Batsman Ranking data file from Cricsheet ball-by-ball data.

World ranking: for each innings, a batsman's runs as a percentage of the HIGHER
of his own team's innings total and the opponent's matched innings total, with
first innings paired against first and second against second. The percentages
are averaged across the matches in range. The country ranking uses the
batsman's own team total alone.

This script does the extraction only — it writes one row per batsman per
innings. The site averages them in the browser. It also writes the form guide:
each current batsman's last 20 Test innings against his career average, taken
from every Test in the archive.

Usage:
    python build.py                      # download the archive from Cricsheet
    python build.py path/to/tests.zip    # use an archive already on disk
    python build.py --selftest           # check the metric against known cases

Standard library only. No pip install required.
"""

import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from io import BytesIO
from urllib.request import urlopen, Request

ARCHIVE_URL = "https://cricsheet.org/downloads/tests_male_json.zip"
OUT = os.path.join("data", "innings.json")
FORM_OUT = os.path.join("data", "form.json")

# The nine World Test Championship sides. Tests against Afghanistan, Ireland
# or Zimbabwe are not part of the championship and are filtered out.
WTC9 = {
    "Australia", "Bangladesh", "England", "India", "New Zealand",
    "Pakistan", "South Africa", "Sri Lanka", "West Indies",
}

# The 2025-27 cycle opened once the 2023-25 final at Lord's was done.
FROM_DATE = os.environ.get("WTC_FROM", "2025-06-17")
TO_DATE = os.environ.get("WTC_TO", "2027-12-31")


# Form guide: who is listed. Bowlers are left out by batting position, and
# anyone averaging at or above it over his career or his last 20 innings stays.
FORM_INNINGS = 20
FORM_MIN_CYCLE = 10
FORM_MAX_POSITION = 7

# Expected average: runs over dismissals, with each of the last 20 innings
# counted EXPECTED_WEIGHT times and EXPECTED_PRIOR dismissals at a typical
# batsman's average added, which steadies short careers. The three numbers were
# fitted to 16,569 innings by 347 past batsmen; on batsmen and years left out of
# the fit this was closer to what they went on to average than the career average.
EXPECTED_PRIOR = 73.6
EXPECTED_TYPICAL = 35.9
EXPECTED_WEIGHT = 2.5

# On watch: the last 20 average is at least 30% below the average before it.
# In the same data smaller drops did not carry into the next innings and drops
# this size did. Below 40 career innings there is too little to compare with.
WATCH_DROP = 0.30
WATCH_MIN_CAREER = 40


# Cricsheet lists these among the wickets, but the batsman is not out.
NOT_DISMISSALS = {"retired hurt", "retired not out"}


def extract_match(data, match_id):
    """Reduce one Cricsheet match to its innings aggregates, or None."""
    info = data.get("info") or {}
    if info.get("match_type") != "Test":
        return None
    if info.get("gender") and info["gender"] != "male":
        return None
    raw = data.get("innings") or []
    if not raw:
        return None

    seq_by_team, innings = {}, []
    for inn in raw:
        if inn.get("super_over"):
            continue
        overs = inn.get("overs") or []
        if not overs:            # forfeited or never bowled
            continue
        team = inn.get("team")
        # Penalty runs awarded outside any delivery are recorded separately.
        penalty = inn.get("penalty_runs") or {}
        total = penalty.get("pre", 0) + penalty.get("post", 0)
        runs, outs, order = {}, {}, []
        for over in overs:
            for d in over.get("deliveries") or []:
                total += (d.get("runs") or {}).get("total", 0)
                batter = d.get("batter")
                if batter is not None:
                    if batter not in runs:
                        runs[batter] = 0
                        order.append(batter)
                    runs[batter] += (d.get("runs") or {}).get("batter", 0)
                for w in d.get("wickets") or []:
                    who = w.get("player_out")
                    if who is not None and w.get("kind") not in NOT_DISMISSALS:
                        outs[who] = outs.get(who, 0) + 1
        seq = seq_by_team.get(team, 0) + 1
        seq_by_team[team] = seq
        innings.append({"team": team, "seq": seq, "total": total,
                        "runs": runs, "outs": outs, "order": order})
    if not innings:
        return None

    dates = info.get("dates") or []
    return {
        "id": match_id,
        "date": dates[0] if dates else None,
        "end": dates[-1] if dates else None,
        "people": (info.get("registry") or {}).get("people") or {},
        "teams": info.get("teams") or [],
        "players": info.get("players") or {},
        "innings": innings,
    }


def matched_innings(match, inn):
    """The opponent innings this one is measured against: same innings number."""
    for other in match["innings"]:
        if other["team"] != inn["team"] and other["seq"] == inn["seq"]:
            return other
    return None


def rows_for(match):
    """One row per batsman per innings: the shape the site consumes."""
    team_of = {p: team for team, names in match["players"].items() for p in names}
    out = []
    for inn in match["innings"]:
        opp = matched_innings(match, inn)
        opp_total = opp["total"] if opp else None
        for name in inn["order"]:
            out.append([
                name,
                team_of.get(name, inn["team"]),
                match["date"],
                next((t for t in match["teams"] if t != inn["team"]), None),
                inn["seq"],
                inn["runs"].get(name, 0),
                1 if inn["outs"].get(name, 0) else 0,
                inn["total"],
                opp_total,
            ])
    return out


def average(innings):
    return sum(i["runs"] for i in innings) / max(1, sum(i["out"] for i in innings))


def add_careers(careers, match):
    """Add one match to each batsman's career, keyed by Cricsheet's person id."""
    position = {(name, inn["team"], inn["seq"]): k + 1
                for inn in match["innings"] for k, name in enumerate(inn["order"])}
    current = in_range(match)
    rows = iter(rows_for(match))
    for inn in match["innings"]:
        for name in inn["order"]:
            r = next(rows)
            careers.setdefault(match["people"].get(name, name), []).append({
                "name": name, "team": r[1], "date": r[2], "id": match["id"],
                "opponent": r[3], "seq": r[4], "runs": r[5], "out": r[6],
                "position": position[(name, inn["team"], inn["seq"])],
                "current": current})


def expected_average(earlier, last):
    def total(key):
        return sum(i[key] for i in earlier) + EXPECTED_WEIGHT * sum(i[key] for i in last)
    return ((EXPECTED_PRIOR * EXPECTED_TYPICAL + total("runs"))
            / (EXPECTED_PRIOR + total("out")))


def on_watch(earlier, last):
    return (len(earlier) + len(last) >= WATCH_MIN_CAREER
            and average(last) <= (1 - WATCH_DROP) * average(earlier))


def form_guide(careers):
    """Last 20 innings against the career average, biggest improvement first.

    With 20 or fewer career innings the two averages are the same."""
    n, out = FORM_INNINGS, []
    for innings in careers.values():
        innings.sort(key=lambda i: (i["date"], i["id"], i["seq"]))
        if sum(i["current"] for i in innings) < FORM_MIN_CYCLE:
            continue
        last = innings[-n:]
        if min(sum(i["position"] for i in x) / len(x)
               for x in (innings, last)) > FORM_MAX_POSITION:
            continue
        out.append({
            "name": last[-1]["name"], "team": last[-1]["team"], "inns": len(innings),
            "career": round(average(innings), 2), "last": round(average(last), 2),
            "earlier": round(average(innings[:-n]), 2) if len(innings) > n else None,
            "expected": round(expected_average(innings[:-n], last), 2),
            "watch": on_watch(innings[:-n], last),
            "scores": [[i["date"], i["opponent"], i["seq"], i["runs"], i["out"]] for i in last],
            "roll": [round(average(innings[k - n:k]), 1) for k in range(n, len(innings) + 1)],
        })
    out.sort(key=lambda p: (p["career"] - p["last"], p["name"]))
    return out


def date_added(kept, previous, today):
    """When each match first reached the site, so the page can show what moved.

    Matches already in the previous file keep their date and new ones get
    today's. With no earlier record, the day each match ended stands in."""
    seen = {m["id"]: m["added"] for m in (previous or {}).get("matchList") or []}
    return [seen.get(m["id"], today) if seen else m["end"] for m in kept]


def previous_build():
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def in_range(match):
    if not match or not match["date"]:
        return False
    if not (FROM_DATE <= match["date"] <= TO_DATE):
        return False
    return len(match["teams"]) == 2 and all(t in WTC9 for t in match["teams"])


def load_archive(source):
    if source:
        print(f"Reading {source}")
        return open(source, "rb")
    print(f"Downloading {ARCHIVE_URL}")
    req = Request(ARCHIVE_URL, headers={"User-Agent": "innings-share/1.0"})
    with urlopen(req, timeout=300) as r:
        return BytesIO(r.read())


def main(source=None):
    handle = load_archive(source)
    rows, kept, scanned, careers = [], [], 0, {}
    with zipfile.ZipFile(handle) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".json")]
        print(f"{len(names)} match files in the archive")
        for name in names:
            scanned += 1
            try:
                data = json.loads(zf.read(name))
            except (ValueError, zipfile.BadZipFile):
                continue
            match = extract_match(data, os.path.basename(name)[:-5])
            if match and match["date"]:
                add_careers(careers, match)
            if in_range(match):
                rows.extend(r + [len(kept)] for r in rows_for(match))
                kept.append(match)
            if scanned % 200 == 0:
                print(f"  scanned {scanned}, kept {len(kept)}")

    if not kept:
        print("No matches in range — check WTC_FROM / WTC_TO.", file=sys.stderr)
        return 1

    dates = sorted(m["date"] for m in kept)
    now = datetime.now(timezone.utc)
    added = date_added(kept, previous_build(), now.strftime("%Y-%m-%d"))
    payload = {
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Cricsheet (cricsheet.org), Open Data Commons Attribution Licence",
        "from": FROM_DATE, "to": TO_DATE,
        "matches": len(kept), "firstDate": dates[0], "lastDate": dates[-1],
        "fields": ["name", "team", "date", "opponent", "seq", "runs", "out",
                   "ownTotal", "oppTotal", "match"],
        "matchList": [{"id": m["id"], "teams": m["teams"], "end": m["end"], "added": a}
                      for m, a in zip(kept, added)],
        "rows": rows,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
    form = form_guide(careers)
    with open(FORM_OUT, "w", encoding="utf-8") as f:
        json.dump(form, f, separators=(",", ":"), ensure_ascii=False)
    print(f"Wrote {FORM_OUT}: {len(form)} batsmen")
    size = os.path.getsize(OUT) / 1024
    print(f"Wrote {OUT}: {len(kept)} Tests, {len(rows)} innings, {size:.0f} KB "
          f"({dates[0]} to {dates[-1]})")
    return 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    if "--selftest" in args:
        import selftest
        sys.exit(selftest.run())
    sys.exit(main(args[0] if args else None))
