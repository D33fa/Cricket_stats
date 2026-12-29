"""Checks for the ranking metric. Run: python build.py --selftest"""

import build


def innings(team, batters, total, out=()):
    deliveries = []
    for batter, runs in batters.items():
        deliveries.append({"batter": batter, "runs": {"batter": runs, "total": runs}})
        if batter in out:
            deliveries.append({"batter": batter, "runs": {"batter": 0, "total": 0},
                               "wickets": [{"player_out": batter, "kind": "bowled"}]})
    extras = total - sum(batters.values())
    if extras > 0:
        deliveries.append({"batter": "X", "runs": {"batter": 0, "total": extras}})
    return {"team": team, "overs": [{"over": 0, "deliveries": deliveries}]}


def match(teams, inns, players, date="2026-01-10"):
    return {"info": {"match_type": "Test", "gender": "male", "dates": [date],
                     "teams": teams, "players": players}, "innings": inns}


def shares(m, who):
    """Reproduce what the site does with the rows build.py emits."""
    out = []
    for r in build.rows_for(build.extract_match(m, "t")):
        if r[0] != who:
            continue
        own, opp = r[7], r[8]
        denom = max(own, opp) if opp is not None else own
        out.append({"runs": r[5], "denom": denom, "share": r[5] / denom * 100,
                    "ownShare": r[5] / own * 100, "out": bool(r[6])})
    return out


def run():
    fails = []

    def near(got, want, label, tol=0.01):
        if got is None or abs(got - want) >= tol:
            fails.append(f"{label}: got {got}, expected {want}")
            print(f"FAIL {label}: got {got}, expected {want}")
        else:
            print(f"ok   {label} = {got:.3f}")

    # 1. The worked example: AUS 280, SA 300, Head 50 -> measured against 300.
    m = match(["Australia", "South Africa"],
              [innings("Australia", {"T Head": 50, "S Smith": 100}, 280, out=["T Head"]),
               innings("South Africa", {"A Markram": 90}, 300)],
              {"Australia": ["T Head", "S Smith"], "South Africa": ["A Markram"]})
    head = shares(m, "T Head")
    near(head[0]["denom"], 300, "worked example: denominator is the higher total")
    near(head[0]["share"], 50 / 300 * 100, "worked example: share")
    near(head[0]["ownShare"], 50 / 280 * 100, "worked example: own-team-only variant")

    # 2. Follow-on: the opponent has no matching second innings.
    m = match(["Australia", "Sri Lanka"],
              [innings("Australia", {"M Labuschagne": 200}, 500),
               innings("Sri Lanka", {"P Nissanka": 40}, 200),
               innings("Sri Lanka", {"P Nissanka": 60}, 250)],
              {"Australia": ["M Labuschagne"], "Sri Lanka": ["P Nissanka"]})
    n = shares(m, "P Nissanka")
    near(n[0]["denom"], 500, "follow-on: 1st innings against 500")
    near(n[1]["denom"], 250, "follow-on: unmatched 2nd uses own total")

    # 3. Pairing follows each side's innings number, not the order bowled.
    m = match(["England", "India"],
              [innings("England", {"J Root": 10}, 100),
               innings("India", {"S Gill": 10}, 400),
               innings("England", {"J Root": 60}, 300),
               innings("India", {"S Gill": 10}, 120)],
              {"England": ["J Root"], "India": ["S Gill"]})
    root = shares(m, "J Root")
    near(root[0]["denom"], 400, "pairing: 1st v 1st (100 v 400)")
    near(root[1]["denom"], 300, "pairing: 2nd v 2nd (300 v 120)")

    # 4. Filters: non-WTC opponent, and a date before the cycle.
    a = build.extract_match(match(["Australia", "Zimbabwe"],
        [innings("Australia", {"T Head": 50}, 200), innings("Zimbabwe", {"S Williams": 20}, 150)],
        {"Australia": ["T Head"], "Zimbabwe": ["S Williams"]}), "a")
    b = build.extract_match(match(["Australia", "England"],
        [innings("Australia", {"T Head": 50}, 200), innings("England", {"J Root": 20}, 150)],
        {"Australia": ["T Head"], "England": ["J Root"]}, date="2024-01-10"), "b")
    if build.in_range(a) or build.in_range(b):
        fails.append("filters")
        print("FAIL filters: a non-WTC or out-of-range match was kept")
    else:
        print("ok   filters: non-WTC team and pre-cycle date both excluded")

    # 5. Not-outs are flagged, and extras land in the total but in nobody's score.
    m = match(["Australia", "England"],
              [innings("Australia", {"T Head": 50}, 200),
               innings("England", {"J Root": 20}, 150)],
              {"Australia": ["T Head"], "England": ["J Root"]})
    h = shares(m, "T Head")
    if h[0]["out"]:
        fails.append("not-out flag")
        print("FAIL not-out flag")
    else:
        print("ok   not-out flagged correctly")
    near(h[0]["denom"], 200, "extras counted in the innings total")

    # 6. Retiring hurt is not a dismissal; penalty runs count in the total.
    aus = innings("Australia", {"T Head": 50}, 200, out=["T Head"])
    aus["overs"][0]["deliveries"][1]["wickets"][0]["kind"] = "retired hurt"
    aus["penalty_runs"] = {"post": 5}
    m = match(["Australia", "England"], [aus, innings("England", {"J Root": 20}, 150)],
              {"Australia": ["T Head"], "England": ["J Root"]})
    h = shares(m, "T Head")
    near(int(h[0]["out"]), 0, "retired hurt counts as not out")
    near(h[0]["denom"], 205, "penalty runs counted in the innings total")

    # 7. Form guide: last 20 against the whole career, bowlers out.
    careers = {}
    for k in range(40):
        runs = 20 if k < 20 else 50
        m = match(["Australia", "England"],
                  [innings("Australia", {"T Head": runs, "M Short": 5}, runs + 5, out=["T Head", "M Short"])],
                  {"Australia": ["T Head", "M Short"], "England": []},
                  date=f"2026-{k // 28 + 1:02d}-{k % 28 + 1:02d}")
        if k < 5:
            del m["innings"][0]["overs"][0]["deliveries"][2:4]
        build.add_careers(careers, build.extract_match(m, str(k)))
    form = build.form_guide(careers)
    form = {p["name"]: p for p in form}
    near(len(form), 2, "form guide has no career minimum")
    form = [form["T Head"]]
    near(form[0]["career"], 35, "form guide: career average")
    near(form[0]["last"], 50, "form guide: last 20 average")
    near(form[0]["expected"], (73.6 * 35.9 + 400 + 2.5 * 1000) / (73.6 + 20 + 50),
         "form guide: expected average")
    old, low, dip = ([{"runs": r, "out": 1}] * 20 for r in (50, 35, 36))
    near(build.on_watch(old, low), 1, "on watch at 30% down")
    near(build.on_watch(old, dip), 0, "not on watch at 28% down")
    near(build.on_watch(old[:19], low), 0, "not on watch under 40 innings")
    short = build.form_guide({"n": careers["T Head"][:12]})[0]
    near(short["last"] - short["career"], 0, "form guide: 12-innings career has no difference")
    near(len(short["scores"]), 12, "form guide: 12-innings career lists them all")
    for i in careers["T Head"] + careers["M Short"]:
        i["position"] = 9
    near(len(build.form_guide(careers)), 0, "form guide leaves out bowlers")

    # 8. Only matches not seen before take today's date.
    kept = [{"id": "a", "end": "2026-01-05"}, {"id": "b", "end": "2026-01-09"}]
    old = {"matchList": [{"id": "a", "added": "2026-01-06"}]}
    for got, want, label in (
            (build.date_added(kept, old, "2026-01-11"), ["2026-01-06", "2026-01-11"], "new match dated today"),
            (build.date_added(kept, None, "2026-01-11"), ["2026-01-05", "2026-01-09"], "first build uses end dates")):
        if got != want:
            fails.append(label)
            print(f"FAIL {label}: got {got}")
        else:
            print(f"ok   {label}")

    print("\nAll checks passed." if not fails else f"\n{len(fails)} check(s) failed.")
    return 1 if fails else 0
