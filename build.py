#!/usr/bin/env python3
"""Build the Innings Share data file from Cricsheet ball-by-ball data.

Innings Share: for each innings, a batsman's runs as a percentage of the HIGHER
of his own team's innings total and the opponent's matched innings total, with
first innings paired against first and second against second. The percentages
are averaged across the matches in range.

This script does the extraction only — it writes one row per batsman per
innings. The site averages them in the browser so the date range and the
minimum-innings threshold stay adjustable without a rebuild.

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

# The nine World Test Championship sides. Tests against Afghanistan, Ireland
# or Zimbabwe are not part of the championship and are filtered out.
WTC9 = {
    "Australia", "Bangladesh", "England", "India", "New Zealand",
    "Pakistan", "South Africa", "Sri Lanka", "West Indies",
}

# The 2025-27 cycle opened once the 2023-25 final at Lord's was done.
FROM_DATE = os.environ.get("WTC_FROM", "2025-06-17")
TO_DATE = os.environ.get("WTC_TO", "2027-12-31")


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
    rows, kept, scanned = [], [], 0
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
            if in_range(match):
                kept.append(match)
                rows.extend(rows_for(match))
            if scanned % 200 == 0:
                print(f"  scanned {scanned}, kept {len(kept)}")

    if not kept:
        print("No matches in range — check WTC_FROM / WTC_TO.", file=sys.stderr)
        return 1

    dates = sorted(m["date"] for m in kept)
    payload = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Cricsheet (cricsheet.org), Open Data Commons Attribution Licence",
        "from": FROM_DATE, "to": TO_DATE,
        "matches": len(kept), "firstDate": dates[0], "lastDate": dates[-1],
        "fields": ["name", "team", "date", "opponent", "seq", "runs", "out",
                   "ownTotal", "oppTotal"],
        "rows": rows,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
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
