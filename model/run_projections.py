"""One automated projection run (GitHub Actions; no Claude, no laptop).

1. Pick the NFL week (first regular-season week with an unplayed game).
2. Pull FantasyPros consensus raw stats for that week (model/fetch_fp.py). If FantasyPros hasn't posted the week yet
   or can't be reached, reuse this week's last good pull (fp-cache/, kept in the Actions cache, not in the repo);
   if there is none, run our model alone and label it unblended.
3. Pull the outside projection sources (model/fetch_sources.py: CBS via our Worker, Sleeper, ESPN, FantasyPros) and
   run model/fgt_model.py: consensus of the sources for every player with 2+ sources (Nov 11 2026); our Drop 1 model
   (50/50 FantasyPros blend) only as the fallback. If every source fails, the fallback runs for everyone.
4. Sanity checks (same as the old Claude task): 400+ players, week 1-18, no player mean above 45 or below -3.
   A failed check keeps the previous projections.json.
5. Write projections-status.json (what happened, in plain fields) so anyone can see the last run from the repo.
"""
import datetime, json, os, shutil, sys, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nflreadpy as nfl
import fgt_model as M
import fetch_fp
import fetch_sources

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "fp-cache")
OUT = os.path.join(ROOT, "projections.json")
STATUS = os.path.join(ROOT, "projections-status.json")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def main():
    st = {"at": now(), "ok": False, "runner": "github-actions" if os.environ.get("GITHUB_ACTIONS") else "local"}
    try:
        week = int(os.environ.get("FGT_WEEK") or M.target_week(nfl.load_schedules([M.SEASON])))
        st["week"] = week
        os.makedirs(CACHE, exist_ok=True)
        fp_file, cached = os.path.join(CACHE, f"fp-week{week}.json"), None
        try:
            players, info, code = fetch_fp.fetch_best(week)
        except Exception as e:
            players, info, code = None, {"error": str(e)[:300]}, 1
        st["fp_fetch"] = {"code": code, "info": info}
        st["fp_source"] = (info or {}).get("source", "?")
        if code == 0:
            json.dump({"source": f"FantasyPros consensus raw stats ({st['fp_source']}), week {week}", "at": now(), "week": week,
                       "players": players}, open(fp_file, "w"), separators=(",", ":"))
            st["fp"] = "fresh"
        elif os.path.exists(fp_file):
            cached = json.load(open(fp_file))
            st["fp"] = "reused pull from " + cached.get("at", "?")
        else:
            fp_file = None
            st["fp"] = "not posted yet" if code == 2 else "unavailable"

        src_file, src_cached = os.path.join(CACHE, f"sources-week{week}.json"), None
        try:
            recs, sst = fetch_sources.fetch_all(week, only=["sleeper", "espn", "cbs"])
            if players and code == 0:     # FantasyPros was already pulled above: reuse it as the 4th source
                recs += fetch_sources.fetch_fp_src_from(players)
                sst["fp"] = {"ok": True, "records": len(players)}
        except Exception as e:
            recs, sst = [], {"error": f"{type(e).__name__}: {e}"[:200]}
        st["sources"] = sst
        ok_srcs = [k for k, v in sst.items() if isinstance(v, dict) and v.get("ok")]
        if len(ok_srcs) >= 2:
            json.dump({"week": week, "at": now(), "status": sst, "records": recs}, open(src_file, "w"), separators=(",", ":"))
        elif os.path.exists(src_file):
            src_cached = json.load(open(src_file)).get("at", "?")
            st["sources_note"] = f"fewer than 2 sources answered; reused the pull from {src_cached}"
        else:
            src_file = None
            st["sources_note"] = "fewer than 2 sources answered; our model used for everyone"

        res = M.build(week, fp_file, None, src_file)
        pl_ = res["players"]
        bad = [f"{p['n']} {p['m']}" for p in pl_ if p.get("m", 0) > 45 or p.get("m", 0) < -3]
        checks = {"players": len(pl_), "week_ok": 1 <= week <= 18, "outliers": bad[:10]}
        st["checks"] = checks
        if len(pl_) < 400 or not checks["week_ok"] or bad:
            st["error"] = "sanity check failed; kept the previous projections.json"
            return st, 1
        # who got no FantasyPros number (for spotting name mismatches)
        if fp_file:
            miss = [p["n"] + " " + p["t"] for p in pl_ if p.get("p") in ("QB", "RB", "WR", "TE") and p.get("c")
                    and p.get("m", 0) >= 5 and p.get("fp") is None and "FantasyPros" not in (p.get("b") or "")]
            st["fp_unmatched_5plus"] = miss[:25]
            st["fp_unmatched_5plus_count"] = len(miss)
        # v1.21.1 (Wes, Nov 21): future weeks from Sleeper + ESPN (they post every remaining week); never fails the run
        try:
            st["future"] = add_future(week, res)
        except Exception as e:
            st["future"] = {"error": f"{type(e).__name__}: {e}"[:300]}
        tmp = OUT + ".tmp"
        json.dump(res, open(tmp, "w"), separators=(",", ":"))
        shutil.move(tmp, OUT)
        open(os.path.join(ROOT, "proj-stamp.txt"), "w").write(res["generated"] + "\n")   # v1.21.2: phones check this tiny file every 2 min
        try:
            st["scorecard"] = snapshot(week, res)
        except Exception as e:
            st["scorecard"] = f"snapshot failed: {type(e).__name__}: {e}"[:200]
        st["consensus"] = {k: v for k, v in (res.get("consensus") or {}).items() if k != "status"}
        st.update({"ok": True, "fp_blended": res["fp_blended"], "fp_matched": res.get("fp_matched", 0),
                   "players": len(pl_), "spread_k": res.get("spread_k"), "spread_rho": res.get("spread_rho"),
                   "no_games_yet": sum(1 for p in pl_ if any("NO 2026 GAMES" in f for f in p.get("f", [])))})
        return st, 0
    except Exception as e:
        st["error"] = f"{type(e).__name__}: {e}"[:500]
        st["trace"] = traceback.format_exc()[-1500:]
        return st, 1


def add_future(week, res, last=17):
    """res["fut"][week] = {"srcs": [...], "p": {key: [mean, sd, sites]}} for every week after this one through the
    Super Bowl (Week 17), and res["nm_scale"] (our model's calibration for anyone the sites miss)."""
    fut, info, paths = {}, {}, {}
    for w in range(week + 1, last + 1):
        try:
            recs, sst = fetch_sources.fetch_all(w, only=["sleeper", "espn"])
        except Exception as e:
            info[str(w)] = f"{type(e).__name__}: {e}"[:120]
            continue
        ok = [k for k, v in sst.items() if isinstance(v, dict) and v.get("ok")]
        if not ok:
            info[str(w)] = "no site answered"
            continue
        path = os.path.join(CACHE, f"future-week{w}.json")
        json.dump({"week": w, "at": now(), "status": sst, "records": recs}, open(path, "w"), separators=(",", ":"))
        paths[w] = (path, ok)
    # v1.36 (Wes, Dec 1): players the sites project later but who aren't in our list yet (Aiyuk) -> add them first
    try:
        extra = M.future_extras(res["players"], [v[0] for v in paths.values()])
        res["players"].extend(extra)
        info["added_for_future"] = sorted(f"{r['n']} {r['t']} {r['p']}" for r in extra)[:60]
    except Exception as e:
        info["added_for_future"] = f"{type(e).__name__}: {e}"[:200]
    for w, (path, ok) in paths.items():
        f = M.future_proj(res["players"], path)
        f["at"] = now()
        fut[str(w)] = f
        info[str(w)] = {"sites": ok, "players": len(f["p"]), "projected": sum(1 for v in f["p"].values() if v[0] > 0)}
    # compact: player keys once, then per week a flat list [mean, sd, mean, sd, ...] in key order (-1 = no number ->
    # the app uses our own model for him that week)
    keys = sorted({k for f in fut.values() for k in f["p"]})
    res["fut"] = {"k": keys, "w": {w: {"srcs": f["srcs"], "at": f["at"], "v": [x for k in keys for x in
                  ((round(f["p"][k][0], 1), round(f["p"][k][1], 1)) if k in f["p"] else (-1, -1))]} for w, f in fut.items()}}
    res["nm_scale"] = M.nm_scale(res["players"])
    info["nm_scale"] = res["nm_scale"]
    return info


def snapshot(week, res):
    """Projection scorecard: keep each player's last projection made BEFORE his game kicked off (history/proj-wN.json),
    so model/grade.py can grade ours, FantasyPros alone and our model alone against the real CBS points afterwards."""
    import zoneinfo
    hist = os.path.join(ROOT, "history"); os.makedirs(hist, exist_ok=True)
    path = os.path.join(hist, f"proj-w{week}.json")
    old = json.load(open(path)) if os.path.exists(path) else {"week": week, "players": {}}
    sched = nfl.load_schedules([M.SEASON])
    s = sched.filter((sched["week"] == week) & (sched["game_type"] == "REG"))
    et = zoneinfo.ZoneInfo("America/New_York")
    kick = {}
    for r in s.iter_rows(named=True):
        try:
            t = datetime.datetime.strptime(f"{r['gameday']} {r['gametime']}", "%Y-%m-%d %H:%M").replace(tzinfo=et)
        except Exception:
            continue
        for tm in (r["home_team"], r["away_team"]):
            kick[M.ALIAS.get(tm, tm)] = t
    t_now = datetime.datetime.now(datetime.timezone.utc)
    n = 0
    for p in res["players"]:
        k = kick.get(p.get("t"))
        if p.get("bye") or k is None or t_now >= k or any("FUTURE WEEKS ONLY" in f for f in p.get("f", [])):
            continue                      # v1.36: future-only additions have no projection this week -> not graded                      # no game, or his game already started: keep the pre-kickoff snapshot
        e = {"m": p.get("m"), "pos": p.get("p")}
        for f in ("fp", "own", "fps", "sp", "cs"):
            if p.get(f) is not None:
                e[f] = p[f]
        old["players"][p["k"]] = e
        n += 1
    old["at"] = now()
    json.dump(old, open(path, "w"), separators=(",", ":"))
    return f"week {week}: {n} pre-kickoff projections saved"


if __name__ == "__main__":
    st, code = main()
    json.dump(st, open(STATUS, "w"), indent=1)
    print(json.dumps({k: v for k, v in st.items() if k != "trace"}, indent=1))
    sys.exit(code)
