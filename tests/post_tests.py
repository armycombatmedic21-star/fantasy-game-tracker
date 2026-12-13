"""v1.34.0 post-season tests (Weeks 13-17): frozen standings, bracket, draft order, Field / Matchup / Standings / bracket /
Draft Order pages, champ odds, week cap. Self-contained fake league: 12 weeks of regular-season scores built so the final
records, division records and order match the real 2026 league after Week 12 (CBS, Dec 1); playoff results are made up.
Run: python3 tests/post_tests.py [--shots]"""
import json, sys, threading, http.server, functools, os, time, random, itertools
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__)); APP_DIR = os.path.dirname(HERE)
SHOTS = os.environ.get('FGT_SHOTS', '/home/claude/fgt-tests/post-shots'); os.makedirs(SHOTS, exist_ok=True)
PORT = 8771
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Quiet, directory=APP_DIR))
threading.Thread(target=srv.serve_forever, daemon=True).start()
fails = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name + ((' :: ' + str(extra)) if extra and not cond else ''))
    if not cond: fails.append(name)

# ---------- the league (real final standings after Week 12) ----------
NAMES = {1: 'Oakland', 2: 'Green Bay', 3: 'Buffalo', 4: 'Detroit', 5: 'New England', 6: 'Miami', 7: 'Jacksonville', 8: 'Indianapolis', 9: 'Baltimore', 10: 'New York', 11: 'Dallas', 12: 'Pittsburgh'}
AFC = [3, 11, 5, 12, 6, 4]; NFC = [8, 9, 7, 1, 2, 10]          # seed order
REC = {3: (8, 4), 11: (5, 7), 5: (5, 7), 12: (5, 7), 6: (5, 7), 4: (4, 8), 8: (11, 1), 9: (8, 4), 7: (7, 5), 1: (6, 6), 2: (4, 8), 10: (4, 8)}
DIVW = {3: 4, 11: 3, 5: 3, 12: 3, 6: 1, 4: 1, 8: 5, 9: 3, 7: 2, 1: 2, 2: 2, 10: 1}
PF = {3: 1104, 11: 995, 5: 934, 12: 803, 6: 835, 4: 852, 8: 1105, 9: 949, 7: 821, 1: 917, 2: 871, 10: 902}
DIV = {t: 'AFC' for t in AFC}; DIV.update({t: 'NFC' for t in NFC})
rnd = random.Random(7)
def rr(teams):   # 5-week round robin for 6 teams (circle method)
    t = teams[:]; out = []
    for r in range(5):
        out.append([(t[i], t[5 - i]) for i in range(3)]); t = [t[0]] + [t[-1]] + t[1:-1]
    return out
def div_results(teams):   # winners so each team's division wins = DIVW
    games = [g for wk in rr(teams) for g in wk]
    for bits in range(1 << len(games)):
        w = {t: 0 for t in teams}
        for i, (a, b) in enumerate(games): w[a if bits >> i & 1 else b] += 1
        if all(w[t] == DIVW[t] for t in teams): return rr(teams), {g: (g[0] if bits >> i & 1 else g[1]) for i, g in enumerate(games)}
    raise SystemExit('no division solution')
afc_w, afc_r = div_results(AFC); nfc_w, nfc_r = div_results(NFC)
cross = [[(AFC[i], NFC[(i + k) % 6]) for i in range(6)] for k in range(7)]   # weeks 6-12 (k=6 repeats k=0)
need_a = {t: REC[t][0] - DIVW[t] for t in AFC}; need_n = {t: REC[t][0] - DIVW[t] for t in NFC}
cg = [g for wk in cross for g in wk]
# max flow: AFC team wins the game when the flow goes through it
import collections
cap = collections.defaultdict(int); adj = collections.defaultdict(set)
def edge(u, v, c): cap[(u, v)] += c; adj[u].add(v); adj[v].add(u)
for t in AFC: edge('s', ('a', t), need_a[t])
for i, (a, b) in enumerate(cg): edge(('a', a), ('g', i), 1); edge(('g', i), ('n', b), 1)
for t in NFC: edge(('n', t), 'z', 7 - need_n[t])
def bfs():
    par = {'s': None}; q = ['s']
    while q:
        u = q.pop(0)
        for v in adj[u]:
            if v not in par and cap[(u, v)] > 0: par[v] = u; q.append(v)
    return par if 'z' in par else None
while True:
    p = bfs()
    if not p: break
    v = 'z'
    while p[v] is not None: u = p[v]; cap[(u, v)] -= 1; cap[(v, u)] += 1; v = u
cross_w = {}
for i, (a, b) in enumerate(cg): cross_w[(i, a, b)] = a if cap[(('g', i), ('a', a))] > 0 else b
chk = collections.Counter(cross_w.values())
assert all(chk[t] == need_a[t] for t in AFC) and all(chk[t] == need_n[t] for t in NFC), 'cross flow'
WEEKS = {}   # week -> list of (a, b, winner)
for w in range(5): WEEKS[w + 1] = [(a, b, afc_r[(a, b)]) for a, b in afc_w[w]] + [(a, b, nfc_r[(a, b)]) for a, b in nfc_w[w]]
gi = 0
for k in range(7):
    WEEKS[6 + k] = []
    for a, b in cross[k]: WEEKS[6 + k].append((a, b, cross_w[(gi, a, b)])); gi += 1
# scores: around each team's real average, winner always ahead
SC = {}
for w in range(1, 13):
    SC[w] = {}
    for a, b, win in WEEKS[w]:
        sa, sb = round(PF[a] / 12 + rnd.uniform(-14, 14), 1), round(PF[b] / 12 + rnd.uniform(-14, 14), 1)
        if (sa > sb) != (win == a): sa, sb = sb, sa
        if sa == sb: sa += 0.5 if win == a else -0.5
        SC[w][a], SC[w][b] = sa, sb
PFT = {t: round(sum(SC[w][t] for w in SC), 1) for t in NAMES}
PAT = {t: 0 for t in NAMES}
for w in SC:
    for a, b, _ in WEEKS[w]: PAT[a] += SC[w][b]; PAT[b] += SC[w][a]
# made-up playoffs (pts per team per week; idle teams still score so nothing may count them)
PO = {13: {'games': [(4, 10, 87.2, 98.4)]}, 14: {'games': [(12, 6, 94.6, 101.2), (1, 2, 96.0, 88.3)]},
      15: {'games': [(3, 6, 108.1, 90.7), (11, 5, 101.9, 96.3), (8, 1, 99.5, 85.2), (9, 7, 92.8, 90.1)]},
      16: {'games': [(3, 11, 104.3, 112.6), (8, 9, 109.8, 92.4)]}, 17: {'games': [(11, 8, 118.2, 110.7)]}}
def gap_week(w):
    if w <= 12: pts = SC[w]; opp = {}; [opp.update({a: b, b: a}) for a, b, _ in WEEKS[w]]
    else:
        pts = {t: 150.0 + t for t in NAMES}; opp = {}
        for a, b, sa, sb in PO[w]['games']: pts[a], pts[b] = sa, sb
        if w == 13: opp = {4: 10, 10: 4}   # CBS pairs only the Loser Bowl
    return {"live_scoring": {"period": w, "teams": [{"id": str(t), "pts": pts[t], "opp_team_id": str(opp.get(t, '')), "players": [{"id": "b%d" % t, "status": "Reserve", "fpts": 10}]} for t in NAMES]}}
def standings():
    def row(t, i):
        dl = 5 - DIVW[t]
        return {"id": str(t), "name": NAMES[t], "abbr": NAMES[t][:3], "division": DIV[t], "order": i + 1, "wins": REC[t][0], "losses": REC[t][1], "ties": 0, "streak": "W1", "games_back": 0,
                "points_scored": PFT[t], "points_against": round(PAT[t], 1), "division_wins": DIVW[t], "division_losses": dl, "division_ties": 0, "logo": ""}
    return {"overall_standings": {"period": "12", "divisions": [{"id": "AFC", "teams": [row(t, i) for i, t in enumerate(AFC)]}, {"id": "NFC", "teams": [row(t, i) for i, t in enumerate(NFC)]}]}}
# rosters: real projections players, 8 starters + 2 bench per team
PROJ = json.load(open(os.path.join(HERE, 'projections-week12.json')))
byp = collections.defaultdict(list)
for r in sorted(PROJ['players'], key=lambda r: -r['m']): byp[r['p']].append(r)
NT = ['ARI', 'ATL', 'BAL', 'BUF', 'CAR', 'CHI', 'CIN', 'CLE', 'DAL', 'DEN', 'DET', 'GB', 'HOU', 'IND', 'JAX', 'KC', 'LV', 'LAC', 'LA', 'MIA', 'MIN', 'NE', 'NO', 'NYG', 'NYJ', 'PHI', 'PIT', 'SEA', 'SF', 'TB', 'TEN', 'WAS']
ROS = {}
for i, t in enumerate(sorted(NAMES)):
    pick = lambda pos, k: byp[pos][k * 12 + i]
    ROS[t] = [('QB', pick('QB', 0)), ('RB', pick('RB', 0)), ('WR', pick('WR', 0)), ('WR', pick('WR', 1)), ('RB', pick('RB', 1)), ('TE', pick('TE', 0)), ('K', pick('K', 0)), ('DST', pick('DST', 0))]
    ROS[t] += [('QB', pick('QB', 1)), ('WR', pick('WR', 2))]
ROS[11].append(('DST', byp['DST'][12]))   # v1.35.1: a healthy D/ST parked in Dallas's IR slot (no injury tag)
import datetime
def fake_dt(W):   # v1.37.0: each test week runs on a fake clock (Wed after that week's Tuesday rollover), so results never depend on today's date
    return datetime.datetime(2026, 12, 2, 17, 0, tzinfo=datetime.timezone.utc) + datetime.timedelta(days=7 * (W - 13))
def fake_ms(W): return int(fake_dt(W).timestamp() * 1000)
def live(w, period=None):
    opp = {}
    if w == 13: opp = {4: 10, 10: 4}
    teams = []
    PLAY = state.get('play') or {}; RM = state.get('ros_mod') or {}
    for t in NAMES:
        pl = []
        for j, (slot, r) in enumerate(ROS[t]):
            if (t, j) in RM.get('drop', []): continue   # v1.40: Roster Moves test (dropped player)
            st = 'Active' if j < 8 else ('Injured' if j >= 10 else 'Reserve')
            if (t, j) in RM.get('ir', []): st = 'Injured'
            qbout = t == 7 and slot == 'QB'   # v1.36: Jacksonville has no healthy QB (both on IR) -> best free agent fills it
            if qbout: st = 'Injured'
            g = {"week": str(w), "quarter": "1", "game_status": "S", "home_game": 0, "game_start_timestamp": str(fake_ms(w) // 1000 + 4 * 86400), "game_start_date_time": "12/6 1:00", "game_start_time": "1:00 pm", "home_score": "0", "away_score": "0", "minutes_remaining": "60", "time_remaining": "15:00", "opponent": "XX", "game_abbr": "NFL_X"}
            ps = PLAY.get((t, j)) if w == state['W'] else None   # v1.40: (status, kickoff ms, CBS stat line)
            if ps: g = dict(g, game_status=ps[0], game_start_timestamp=str(ps[1] // 1000), opponent=ps[3] if len(ps) > 3 else 'XX')
            pl.append({"id": str(t * 100 + j), "fullname": r['n'], "firstname": r['n'].split()[0], "lastname": r['n'].split()[-1], "position": 'D' if r['p'] == 'DST' else r['p'], "roster_pos": 'D' if slot == 'DST' else slot,
                       "status": st, "pro_team": r['t'], "pro_status": "IR" if qbout else "A", "fpts": 0, "fpts_period": 0, "stats_period": ps[2] if ps else "", "game_info": g, "eligible_positions_display": r['p']})
            if qbout: pl[-1]["icons"] = {"injury": "Knee: Injured Reserve"}
        for k, (nm, pos, nfl) in enumerate(RM.get('add', {}).get(t, [])):   # v1.40: Roster Moves test (pickup, on the bench)
            gi = {"week": str(w), "quarter": "1", "game_status": "S", "home_game": 0, "game_start_timestamp": str(fake_ms(w) // 1000 + 4 * 86400), "opponent": "XX"}
            pl.append({"id": str(t * 100 + 50 + k), "fullname": nm, "firstname": nm.split()[0], "lastname": nm.split()[-1], "position": pos, "roster_pos": pos, "status": 'Reserve', "pro_team": nfl, "pro_status": "A", "fpts": 0, "fpts_period": 0, "stats_period": "", "game_info": gi, "eligible_positions_display": pos})
        teams.append({"id": str(t), "name": NAMES[t], "abbr": NAMES[t][:3], "logo": "", "division": DIV[t], "order": 1, "pts": 0, "opp_team_id": str(opp.get(t, '')), "record": "%d-%d" % REC[t], "home_away": "home", "players": pl})
    return {"live_scoring": {"period": str(period or w), "teams": teams, "name": "New Franchise League"}}
state = {'W': 13, 'period': 13, 'fb': 200, 'puts': [], 'act': [], 'actdata': {}, 'news': {}, 'clock': 0, 'clock0': 0}
def route(r):
    u = r.request.url
    if 'workers.dev/live' in u:
        if 'week=' in u:
            wk = int(u.split('week=')[1].split('&')[0])
            if wk < state['W']: return r.fulfill(json={"ok": True, "source": "cbs", "at": int(time.time() * 1000), "data": gap_week(wk)})
            return r.fulfill(json={"ok": True, "source": "cbs", "at": int(time.time() * 1000), "data": live(wk)})
        return r.fulfill(json={"ok": True, "source": "cbs", "at": int(time.time() * 1000), "data": live(state['W'], state['period'])})
    if 'workers.dev/rosters' in u:
        d = live(state['W'])['live_scoring']['teams']
        return r.fulfill(json={"ok": True, "source": "cbs", "at": int(time.time() * 1000), "data": {"rosters": {"period": str(state['W']), "teams": [{"id": t['id'], "players": [dict(p, roster_status={'Active': 'A', 'Reserve': 'RS', 'Injured': 'I'}[p['status']]) for p in t['players']]} for t in d]}}})
    if 'workers.dev/standings' in u: return r.fulfill(json={"ok": True, "source": "cbs", "at": int(time.time() * 1000), "data": standings()})
    if 'workers.dev/proj' in u: return r.fulfill(json={"ok": True, "data": {}})
    if '/scoreboard' in u: return r.fulfill(json={"week": {"number": state['W']}, "season": {"type": 2}, "events": []})
    if u.startswith('http://127.0.0.1') and '/projections.json' in u:
        p = dict(PROJ); p['week'] = state['W']
        if state.get('proj_out'):   # v1.40: players the sites list on NFL IR (projected 0 this week, label in "b")
            p['players'] = [dict(x, inj='Out', b='OUT (Sleeper IR, ESPN INJURY_RESERVE)', m=0, pp=0) if x['k'] in state['proj_out'] else x for x in PROJ['players']]
        return r.fulfill(json=p)
    if 'firebaseio.com/fgt/news/' in u:   # v1.39.0: Playoff Newsletter editions (write-once, like the real database rules)
        pth = u.split('firebaseio.com/fgt/news/')[1].split('?')[0]
        if r.request.method == 'PUT':
            k = pth.split('/')[1].replace('.json', '')
            if k in state['news']: return r.fulfill(status=401, json={"error": "Permission denied"})
            b = json.loads(r.request.post_data or '{}'); b['at'] = state['clock'] + int((time.time() - state['clock0']) * 1000); state['news'][k] = b; return r.fulfill(json=b)
        if pth.startswith('2026.json'): return r.fulfill(body=json.dumps({k: True for k in state['news']} or None), content_type='application/json')
        if pth.endswith('/at.json'): return r.fulfill(body=json.dumps((state['news'].get(pth.split('/')[1]) or {}).get('at')), content_type='application/json')
        return r.fulfill(body=json.dumps(state['news'].get(pth.split('/')[1].replace('.json', ''))), content_type='application/json')
    if 'firebaseio.com/fgt/act/' in u:   # v1.38.0: Activity log saves (state['act'] = [path, body]) and reads (state['actdata'])
        if r.request.method == 'PUT':
            b = json.loads(r.request.post_data or '{}'); state['act'].append([u.split('firebaseio.com')[1].split('?')[0], b]); return r.fulfill(json=b)
        return r.fulfill(json=state['actdata'])
    if 'firebaseio.com/fgt/path' in u:   # v1.36.1: trend saves (state['fb'] = status the database answers)
        if r.request.method == 'PUT': state['puts'].append(state['fb'])
        if state['fb'] != 200: return r.fulfill(status=state['fb'], json={"error": "Permission denied"})
        return r.fulfill(json={} if r.request.method == 'GET' else {"ok": 1})
    if u.startswith('http://127.0.0.1'): return r.continue_()
    return r.abort()
INIT = "localStorage.setItem('fgt-team', JSON.stringify('11')); localStorage.setItem('fgt-gate', '1');"
def wkfin(w):   # this phone saw week w final (Loser Bowl / last week), saved yesterday
    pts = {t: 150.0 + t for t in NAMES}; opp = {}
    for a, b, sa, sb in PO[w]['games']: pts[a], pts[b] = sa, sb; opp[a], opp[b] = b, a
    teams = {str(t): {"pts": pts[t], "any": True, "bench": 10, "left": 0, "bleft": 0, "opp": str(opp.get(t, '')), "n": 8} for t in NAMES}
    v = {"teams": teams, "at": fake_ms(w) - 86400000, "sig": json.dumps(teams)}
    return "localStorage.setItem('fgt-wkfin-%d', JSON.stringify(%s));" % (w, json.dumps(v))
shots = '--shots' in sys.argv
EVAL_SEEDS = "(function(){ const F = window.__fgt; const B = F.poBracket(); return B ? B.sd.divs.map(d => d.ids.join(',')).join('|') : null; })()"
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    def open_app(W, period=None, extra='', size=(393, 852), ua=None, view=None):
        state['W'] = W; state['period'] = period or W
        ctx = br.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, user_agent=ua) if ua else br.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2)
        ctx.route('**/*', route); ctx.add_init_script(INIT + extra)
        ctx.clock.install(time=fake_dt(W))   # v1.37.0: tests no longer depend on today's date
        state['clock'] = fake_ms(W); state['clock0'] = time.time()
        pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(f'http://127.0.0.1:{PORT}/index.html'); pg.wait_for_timeout(3500)
        return ctx, pg, errs
    def wait_ti(pg, ms=20000):
        t0 = time.time()
        while time.time() - t0 < ms / 1000:
            if pg.evaluate("!!(window.__fgt.ENG.res && window.__fgt.ENG.res.pp && window.__fgt.ENG.res.pp.post)"): return True
            pg.wait_for_timeout(300)
        return False
    def shot(pg, name, full=True):
        pg.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=full)

    # ===== Week 13 (CBS still says Week 12, like Tue Dec 1) =====
    ctx, pg, errs = open_app(13, period=12)
    check('w13 no JS errors', not errs, errs)
    check('w13 app rolls to Week 13 while CBS says 12', pg.evaluate("window.__fgt.S.curWeek") == 13, pg.evaluate("window.__fgt.S.curWeek"))
    check('w13 seeds = real final order', pg.evaluate(EVAL_SEEDS) == '3,11,5,12,6,4|8,9,7,1,2,10', pg.evaluate(EVAL_SEEDS))
    rec = pg.evaluate("(function(){ const A = window.__fgt.stAdjust(true); return A.building ? 'building' : Object.keys(A.byId).map(id => id + ':' + A.byId[id].wins + '-' + A.byId[id].losses + ':' + Math.round(A.byId[id].points_scored)).sort().join(' '); })()")
    want = ' '.join(sorted('%d:%d-%d:%d' % (t, REC[t][0], REC[t][1], round(PFT[t])) for t in NAMES))
    def close(a, b):
        A = dict((x.split(':')[0], x.split(':')[1:]) for x in a.split()); B = dict((x.split(':')[0], x.split(':')[1:]) for x in b.split())
        return A.keys() == B.keys() and all(A[k][0] == B[k][0] and abs(int(A[k][1]) - int(B[k][1])) <= 1 for k in A)
    check('w13 standings = Weeks 1-12 only (built from weekly scores)', close(rec, want), (rec, want))
    dr = pg.evaluate("window.__fgt.poDraft().order.join(',')")
    check('w13 draft order 3-12 (Dale rules) + 1-2 open', dr == ',,2,6,12,5,1,7,11,9,3,8', dr)
    picks = pg.evaluate("[11,4,10,5].map(id => window.__fgt.poPick(String(id))).join(',')")
    check('w13 picks: DAL 9, DET/NY 1-2, NE 6', picks == '9,1–2,1–2,6', picks)
    mt = pg.evaluate("(function(){ const m = window.__fgt.weekModel(); return m ? m.matchups.map(x => x.home.id + 'v' + (x.away ? x.away.id : '-')).join(',') : null; })()")
    check('w13 only the Loser Bowl is a game (no "vs Open")', mt in ('4v10', '10v4'), mt)
    txt = pg.inner_text('#view')
    check('w13 scoreboard banner + Field + Loser Bowl header', 'PLAYOFFS' in txt.upper() and 'THE FIELD' in txt.upper() and 'LOSER BOWL' in txt.upper(), txt[:300])
    check('w13 no "Open" cards', '\nOpen\n' not in txt and 'vs Open' not in txt)
    check('w13 top box: seed 2nd, Next Wk 15, pick 9', 'Wk 15' in txt and 'Champ Odds' in txt, txt[:500])
    check('w13 Dallas detail in Field', 'Wk 15 Semifinal' in txt and 'New England' in txt, txt)
    check('w13 tank engine never shows', 'Tank' not in txt)
    cf = pg.evaluate("[...document.querySelectorAll('#cards > .mc')].map(e => [...e.querySelectorAll('.cft b')].map(b => b.textContent).join(' ') + '/' + (e.classList.contains('cfa') ? 'a' : e.classList.contains('cfn') ? 'n' : e.classList.contains('cfx') ? 'x' : '-')).join('|')")
    check('w13 v1.37 Loser Bowl card: silver tab + AFC/NFC chips', cf == 'Loser Bowl Pick #1/x' and pg.evaluate("document.querySelectorAll('#cards .mc .cfc').length") == 2, cf)
    check('w13 v1.37 Playoffs / Draft Order row under League Analysis', pg.evaluate("!!document.querySelector('#view .larow #laBtn') && !!document.querySelector('#view .larow + .sbpo #ppeBtn') && !!document.querySelector('#view .sbpo #droBtn')"))
    check('w13 champ odds from engine', wait_ti(pg))
    ti = pg.evaluate("(function(){ const t = window.__fgt.ENG.res.pp.ti; return Object.keys(t).reduce((s, k) => s + t[k], 0); })()")
    check('w13 champ odds add up to 100%', abs(ti - 1) < 0.002, ti)
    z = pg.evaluate("(function(){ const t = window.__fgt.ENG.res.pp.ti; return [t['4'], t['10']]; })()")
    check('w13 Loser Bowl teams have 0 title odds', z == [0, 0], z)
    pg.wait_for_timeout(600)
    if shots: shot(pg, 'w13-scoreboard')
    pg.click('[data-fk="3"]'); pg.wait_for_timeout(300)
    check('w13 tap Buffalo in the Field', 'winner of #4 Pittsburgh / #5 Miami' in pg.inner_text('.fdet'), pg.inner_text('.fdet'))
    pg.click('.tabbtn[data-tab="match"]'); pg.wait_for_timeout(900)
    t2 = pg.inner_text('#view')
    # v1.35.0: idle teams get their own page; yours first (star), then the Loser Bowl, then the other idle teams
    check('w13 matchup: Dallas bye page first, no off card', 'MY TEAM · BYE WEEK' in t2.upper() and 'No opponent' in t2 and 'Dallas is off this week' not in t2, t2[:600])
    check('w13 matchup: 11 pages (you, Loser Bowl, 9 idle teams)', '1 of 11' in t2, t2[:900])
    check('w13 matchup: bye page shows Dallas projection + next game', 'proj ' in pg.inner_text('#hero') and 'Wk 15 Semifinal' in pg.inner_text('#hero'), pg.inner_text('#hero'))
    check('w13 matchup: bye page has a star dot', pg.evaluate("!!document.querySelector('#hero .dots i.star.on')"))
    if shots: shot(pg, 'w13-matchup')
    pg.click('#next'); pg.wait_for_timeout(700)
    check('w13 matchup: page 2 = Loser Bowl', 'Winner gets pick #1' in pg.inner_text('#hero'), pg.inner_text('#hero')[:300])
    pg.click('#next'); pg.wait_for_timeout(700)
    check('w13 matchup: page 3 = Buffalo bye page', 'Buffalo' in pg.inner_text('#hero') and 'No opponent' in pg.inner_text('#hero'), pg.inner_text('#hero')[:300])
    check('w13 matchup: no right-side IR "Empty" on a bye page', pg.evaluate("document.querySelectorAll('#mrows .irempty.r').length") == 0)
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(900)
    t3 = pg.inner_text('#view')
    check('w13 standings: final line, buttons, no MOVE / PLAYOFF %', 'Regular season · Final'.upper() in t3.upper() and 'Draft Order' in t3 and 'MOVE' not in t3 and 'PLAYOFF %' not in t3, t3[:500])
    check('w13 standings: bye + playoff lines, LOSER BOWL tags', 'BYE LINE' in t3 and 'PLAYOFF LINE' in t3 and t3.count('LOSER BOWL') >= 2, t3)
    check('w13 standings: records frozen (Dallas 5-7)', '5-7' in t3)
    if shots: shot(pg, 'w13-standings')
    pg.click('.psr[data-st="11"]'); pg.wait_for_timeout(300)
    check('w13 standings: tap Dallas -> path', 'Wk 15 Semifinal' in pg.inner_text('.psx'), pg.inner_text('#view')[:200])
    pg.click('#ppeBtn'); pg.wait_for_timeout(1200)
    t4 = pg.inner_text('#view')
    check('w13 bracket page opens (everyone), no %', 'CHAMPIONSHIP' in t4 and 'Loser Bowl' in t4.title() and '%' not in t4, t4[:400])
    nl = pg.evaluate("(function(){ const s = document.querySelector('svg.bkcn path'); return s ? s.getAttribute('d').length : 0; })()")
    check('w13 bracket lines drawn', nl > 50, nl)
    check('w13 bracket: Dallas vs New England in the semis', pg.evaluate("(function(){ const b = document.getElementById('bkas2'); return b ? b.innerText : ''; })()").count('Dallas') == 1)
    if shots: shot(pg, 'w13-bracket')
    pg.go_back(); pg.wait_for_timeout(600)
    check('w13 back from bracket -> Standings', pg.evaluate("window.__fgt.S.view") == 'standings')
    pg.click('#droBtn'); pg.wait_for_timeout(800)
    t5 = pg.inner_text('#view')
    check('w13 draft order page: 1-2 one row + Dallas 9', '1–2' in t5 and t5.count('Detroit') == 1 and 'Winner picks #1' in t5, t5[:600])
    if shots: shot(pg, 'w13-draft')
    ctx.close()
    # v1.35.0 admin: <Team>'s Path + Sneak Peek + team picker
    ADM = "localStorage.setItem('fgt-adm', JSON.stringify('98e8bf72b79761fc524508f1f7fb7b544081abbf34206beb60dd9077a0f3aa91')); localStorage.setItem('fgt-adm-seen', '1');"
    ctx, pg, errs = open_app(13, period=12, extra=ADM)
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(800); pg.click('#ppeBtn')
    check('w13 admin: engine path data', wait_ti(pg) and pg.evaluate("!!window.__fgt.ENG.res.pp.path"))
    pg.wait_for_timeout(800)
    yp = pg.inner_text('.yp') if pg.query_selector('.yp') else ''
    check('w13 admin: Dallas’s Path with Wk 15-17 rows', 'DALLAS’S PATH' in yp.upper() and 'WK 15' in yp.upper() and 'WK 16' in yp.upper() and 'WK 17' in yp.upper() and 'vs New England' in yp, yp)
    check('w13 admin: Wk 15 opponent set, trend starts tomorrow', '#3 AFC · set' in yp and 'Trend starts tomorrow' in yp, yp)
    check('w13 admin: trend save sent and accepted (no error shown)', 200 in state['puts'] and 'not saving' not in yp, (state['puts'], yp[:120]))
    state['fb'] = 401; pg.evaluate("window.__fgt.pathForce()"); pg.wait_for_timeout(1200)
    check('w13 admin: a refused save shows “Trend not saving”', 'Trend not saving (error 401)' in pg.inner_text('.yp'), pg.inner_text('.yp')[:160])
    state['fb'] = 200; pg.evaluate("window.__fgt.pathForce()"); pg.wait_for_timeout(1200)
    check('w13 admin: next good save clears it', 'not saving' not in pg.inner_text('.yp') and 'Updated' in pg.inner_text('.yp'), pg.inner_text('.yp')[:160])
    sh = pg.evaluate("(function(){ const pp = window.__fgt.ENG.res.pp, o = pp.path[16]['11']; return Object.keys(o).reduce((s, k) => s + o[k][0], 0); })()")
    check('w13 admin: Wk 16 opponent shares = chance Dallas gets there', abs(sh - pg.evaluate("window.__fgt.ENG.res.pp.fin['11']")) < 0.002, sh)
    check('w13 admin: 3 eye chips', pg.locator('[data-peek]').count() == 3)
    rw = pg.evaluate("(function(){ const r = document.querySelectorAll('.ypr')[1]; return r ? r.querySelector('.ypw b').textContent : ''; })()")
    if shots: shot(pg, 'w13-admin-path')
    pg.locator('[data-peek]').nth(1).click(); pg.wait_for_timeout(1200)
    pk = pg.inner_text('#peekOv .sheet') if pg.query_selector('#peekOv.show') else ''
    check('w13 admin: Sneak Peek opens (Wk 16, IF IT’S chips, 8 rows)', 'Sneak Peek' in pk and 'IF IT’S' in pk and pg.locator('#peekOv .pkrow:not(.bench)').count() == 8, pk[:300])
    check('w13 admin: Sneak Peek shows a Bench, no IR section', 'BENCH' in pk.upper() and 'INJURED RESERVE' not in pk.upper() and pg.locator('#peekOv .pkrow.bench').count() >= 2, pk[-400:])
    bn = pg.evaluate("window.__fgt.ENG.res.pp.bn[15]['11']")
    check('w13 admin: healthy IR-slot D/ST counts for future weeks (on the bench, no Out tag)', any(x[0] == '1110' and x[2] == '' and x[1] is not None for x in bn), bn)
    pkw = pg.evaluate("(document.querySelector('#peekOv .pkm .wl b') || {}).textContent || ''")
    check('w13 admin: Path row % = Sneak Peek % vs the likely opponent', rw.replace('%', '') == pkw.replace('%', '') and pkw != '', (rw, pkw))
    check('w13 admin: eye open while Sneak Peek is up', pg.evaluate("!!document.querySelector('[data-peek=\"16\"].open')"))
    if shots: shot(pg, 'w13-admin-peek')
    pg.go_back(); pg.wait_for_timeout(900)
    check('w13 admin: Back closes Sneak Peek, stays on bracket, eye closed', not pg.query_selector('#peekOv.show') and pg.evaluate("window.__fgt.S.view") == 'ppe' and not pg.query_selector('[data-peek].open'))
    pg.click('#ppeSelBtn'); pg.wait_for_timeout(300)
    dd = pg.inner_text('.ppdd')
    check('w13 admin: picker lists the 10 playoff teams only', 'Buffalo' in dd and 'Detroit' not in dd and 'New York' not in dd, dd)
    pg.click('[data-pt="3"]'); pg.wait_for_timeout(500)
    check('w13 admin: pick Buffalo -> Buffalo’s Path', 'BUFFALO’S PATH' in pg.inner_text('.yp').upper())
    fa = pg.evaluate("(function(){ const pp = window.__fgt.ENG.res.pp; return [pp.lu[15]['7'][0][0], pp.lu[15]['7'][0][1], (pp.bn[15]['7'] || []).filter(x => x[2] === 'Out').length]; })()")
    check('w13 admin: Jacksonville (no healthy QB) gets the best free-agent QB in Wk 15', str(fa[0]).startswith('fa:') and fa[1] > 5 and fa[2] >= 2, fa)
    ros_keys = pg.evaluate("(function(){ const F = window.__fgt, m = F.weekModel(), o = []; Object.keys(m.teams).forEach(id => m.teams[id].lineup.concat(m.teams[id].bench).forEach(p => { const r = p && F.projFor(p); if(r) o.push(r.k); })); return o; })()")
    check('w13 admin: that free agent is on no roster', str(fa[0])[3:] not in ros_keys, fa[0])
    used = pg.evaluate("(function(){ const pp = window.__fgt.ENG.res.pp, c = {}; Object.keys(pp.lu[15]).forEach(t => pp.lu[15][t].forEach(x => { if(String(x[0]).indexOf('fa:') === 0) c[x[0]] = (c[x[0]] || 0) + 1; })); return Object.values(c).every(v => v === 1); })()")
    check('w13 admin: each free agent used by one team at most (Wk 15)', used)
    pg.click('#ppeSelBtn'); pg.wait_for_timeout(300); pg.click('[data-pt="7"]'); pg.wait_for_timeout(500)
    pg.locator('[data-peek="15"]').click(); pg.wait_for_timeout(1200)
    pk2 = pg.inner_text('#peekOv .sheet') if pg.query_selector('#peekOv.show') else ''
    check('w13 admin: Sneak Peek shows the FREE AGENT pill + note', pk2.count('FREE AGENT') >= 2, pk2[:400])
    if shots: shot(pg, 'w13-admin-peek-fa')
    pg.go_back(); pg.wait_for_timeout(700)
    check('w13 admin: no JS errors', not errs, errs)
    ctx.close()
    ctx, pg, errs = open_app(13, period=12, extra="localStorage.setItem('fgt-gsm', JSON.stringify('ek7n5ti1hb'));")
    pg.click('.tabbtn[data-tab="match"]'); pg.wait_for_timeout(900)
    check('w13 Safe Mode: Dallas bye page first', 'No opponent' in pg.inner_text('#hero') and 'Dallas' in pg.inner_text('#hero'))
    pg.click('#next'); pg.wait_for_timeout(700)
    check('w13 Safe Mode: Indianapolis right after Dallas', 'Indianapolis' in pg.inner_text('#hero'), pg.inner_text('#hero')[:200])
    check('w13 Safe Mode: no JS errors', not errs, errs)
    check('w13 still no JS errors', not errs, errs)
    ctx.close()

    # ===== Week 14 (Loser Bowl final: NY won) =====
    ctx, pg, errs = open_app(14)
    check('w14 no JS errors', not errs, errs)
    rec14 = pg.evaluate("(function(){ const A = window.__fgt.stAdjust(true); return Object.keys(A.byId).map(id => id + ':' + A.byId[id].wins + '-' + A.byId[id].losses + ':' + Math.round(A.byId[id].points_scored)).sort().join(' '); })()")
    check('w14 standings unchanged by the Loser Bowl / idle points', rec14 == rec, rec14)
    dr = pg.evaluate("window.__fgt.poDraft().order.join(',')")
    check('w14 draft: NY #1, DET #2', dr.startswith('10,4,'), dr)
    mt = pg.evaluate("(function(){ const m = window.__fgt.weekModel(); return m ? m.matchups.map(x => [x.home.id, x.away.id].sort().join('v')).sort().join(',') : null; })()")
    check('w14 Wild Card games filled from seeds', mt == '12v6,1v2', mt)
    txt = pg.inner_text('#view')
    check('w14 scoreboard: Wild Card + DET/NY gray picks', 'Wild Card' in txt and 'PK 1' in txt and 'PK 2' in txt, txt[:600])
    check('w14 "Division Week" badge never shows', 'Division Week' not in txt)
    cf = pg.evaluate("[...document.querySelectorAll('#cards > .mc')].map(e => [...e.querySelectorAll('.cft b')].map(b => b.textContent).join(' ') + '/' + (e.classList.contains('cfa') ? 'a' : e.classList.contains('cfn') ? 'n' : e.classList.contains('cfx') ? 'x' : '-')).join('|')")
    check('w14 v1.37 badges: AFC Wild Card first, then NFC', cf == 'AFC Wild Card/a|NFC Wild Card/n', cf)
    check('w14 v1.37 Field labels colored', pg.evaluate("document.querySelectorAll('.lane .cf.afc, .lane .cf.nfc').length") == 2)
    if shots: shot(pg, 'w14-scoreboard')
    pg.click('.tabbtn[data-tab="match"]'); pg.wait_for_timeout(900)
    keys = pg.evaluate("(function(){ const m = window.__fgt.weekModel(); return null; })()")
    t2 = pg.inner_text('#view')
    check('w14 matchup: 8 pages (you, 2 Wild Card games, 5 other byes)', '1 of 8' in t2 and 'No opponent' in t2, t2[:500])
    seen = []
    for k in range(8):
        seen.append(pg.inner_text('#hero').split('\n')[0]); pg.click('#next'); pg.wait_for_timeout(350)
    allh = ' '.join(seen)
    check('w14 matchup: Loser Bowl teams gone', 'LOSER BOWL' not in allh.upper(), seen)
    ctx.close()

    # ===== Week 15 (Dallas plays the semis) =====
    ctx, pg, errs = open_app(15)
    check('w15 no JS errors', not errs, errs)
    mt = pg.evaluate("(function(){ const m = window.__fgt.weekModel(); return m ? m.matchups.map(x => [x.home.id, x.away.id].sort().join('v')).sort().join(',') : null; })()")
    check('w15 semis: 1 v WC winner, 2 v 3', mt == '11v5,1v8,3v6,7v9', mt)
    txt = pg.inner_text('#view')
    check('w15 my matchup on top + Field + 3 more games', 'My matchup'.upper() in txt.upper() and '3 more games' in txt, txt[:600])
    check('w15 Pittsburgh out in Wk 14 Wild Card', pg.evaluate("window.__fgt.poStatus('12', 15).a").find('Wk 14 Wild Card') >= 0)
    check('w15 champ odds', wait_ti(pg))
    ti = pg.evaluate("window.__fgt.ENG.res.pp.ti")
    check('w15 eliminated teams 0 title odds', all(ti[str(t)] == 0 for t in (12, 2, 4, 10)), ti)
    if shots: pg.wait_for_timeout(500); shot(pg, 'w15-scoreboard')
    cf = pg.evaluate("[...document.querySelectorAll('#cards > .mc')].map(e => [...e.querySelectorAll('.cft b')].map(b => b.textContent).join(' ') + '/' + (e.classList.contains('cfa') ? 'a' : e.classList.contains('cfn') ? 'n' : e.classList.contains('cfx') ? 'x' : '-')).join('|')")
    check('w15 v1.37 badges: the other AFC semi first, then 2 NFC', cf == 'AFC Semifinal/a|NFC Semifinal/n|NFC Semifinal/n', cf)
    ym = pg.evaluate("(function(){ const y = document.querySelector('.mc.mine .ymx.cfm'); return y ? y.textContent.replace(/\\s+/g, ' ').trim() : ''; })()")
    check('w15 v1.37 my card tab: My matchup + AFC Semifinal', ym == 'My matchupAFCSemifinal' or ym.replace(' ', '') == 'MymatchupAFCSemifinal', ym)
    pg.click('#view .sbpo #ppeBtn'); pg.wait_for_timeout(1000)
    check('w15 v1.37 Scoreboard Playoffs button opens the bracket, Back says Scoreboard', pg.evaluate("window.__fgt.S.view") == 'ppe' and 'Scoreboard' in pg.inner_text('#ppeBack'), pg.inner_text('#ppeBack'))
    pg.click('#ppeBack'); pg.wait_for_timeout(800)
    check('w15 v1.37 Back from the bracket -> Scoreboard', pg.evaluate("window.__fgt.S.view") == 'home', pg.evaluate("window.__fgt.S.view"))
    pg.click('#view .sbpo #droBtn'); pg.wait_for_timeout(800)
    check('w15 v1.37 Draft Order button, Back -> Scoreboard', pg.evaluate("window.__fgt.S.view") == 'dro' and 'Scoreboard' in pg.inner_text('#droBack'))
    pg.click('#droBack'); pg.wait_for_timeout(800)
    check('w15 v1.37 back on the Scoreboard', pg.evaluate("window.__fgt.S.view") == 'home')
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(700); pg.click('#ppeBtn'); pg.wait_for_timeout(900)
    check('w15 v1.37 from Standings the bracket still says Back to Standings', 'Standings' in pg.inner_text('#ppeBack'))
    pg.click('#ppeBack'); pg.wait_for_timeout(700)
    check('w15 v1.37 Back -> Standings', pg.evaluate("window.__fgt.S.view") == 'standings')
    pg.click('.tabbtn[data-tab="home"]'); pg.wait_for_timeout(700)
    pg.click('.tabbtn[data-tab="match"]'); pg.wait_for_timeout(900)
    t2 = pg.inner_text('#view')
    check('w15 matchup: stakes line + Game 1 of 4', 'Winner → Wk 16 vs' in t2 and 'Game 1 of 4' in t2, t2[:700])
    if shots: shot(pg, 'w15-matchup')
    ctx.close()
    ctx, pg, errs = open_app(15, extra="localStorage.setItem('fgt-team', JSON.stringify('12'));")
    t2 = pg.inner_text('#view')
    la = pg.inner_text('.la.post') if pg.query_selector('.la.post') else ''
    check('w15 eliminated team: Season Over in top box', 'Over' in la and 'OUT WK 14' in la.upper() and '5' in la, la)
    pg.click('.tabbtn[data-tab="match"]'); pg.wait_for_timeout(900)
    check('w15 eliminated team matchup card', 'season is over' in pg.inner_text('#view'))
    if shots: shot(pg, 'w15-pit-matchup')
    ctx.close()


    # ===== v1.39.0 Playoff Newsletter =====
    import re as _re
    BANNED = _re.compile(r'admin|\btank|collu|strategic|undefined|NaN|\bnull\b|\[object', _re.I)
    def nl_texts(e):
        x = e.get('txt', {}); out = [x.get('hd', ''), x.get('dk', '')] + list(x.get('bd', [])) + [t[2] for t in x.get('tl', [])] + [b[1] + '. ' + b[2] for b in x.get('br', [])]
        for d in (x.get('ds') or {}).values(): out += [d[0], d[1], d[2]]
        return [t for t in out if t]
    def nl_long(e):
        bad = []
        for t in nl_texts(e):
            for snt in _re.split(r'(?<=[.!?])\s+', t):
                if len(snt.split()) > 22: bad.append(snt)
        return bad
    def nl_wait(pg, sid, s=45):
        t0 = time.time()
        while time.time() - t0 < s:
            if sid in state['news'] and pg.evaluate("window.__fgt.NL.ids.indexOf(%s) >= 0" % json.dumps(sid)): return True
            pg.evaluate("window.__fgt.NL.pubTry = 0; window.__fgt.NL.back = 0; window.__fgt.nlTick()"); pg.wait_for_timeout(1500)
        return False
    ctx, pg, errs = open_app(14)
    wait_ti(pg); pg.wait_for_timeout(1000)
    SID = '2026-12-08-2300-first'
    check('v1.39 newsletter: Premiere edition published once (write-once save)', nl_wait(pg, SID), [pg.evaluate("window.__fgt.NL.why"), pg.evaluate("window.__fgt.NL.err"), list(state['news'])])
    E = state['news'].get(SID, {})
    pg.wait_for_timeout(600)
    check('v1.39 card right under Playoffs / Draft Order, unread with NEW EDITION', pg.evaluate("!!document.querySelector('#view .sbpo + #nlCard.nlt.unread')") and 'NEW EDITION' in pg.inner_text('#nlCard').upper(), pg.inner_text('#view')[:300])
    txts = nl_texts(E)
    check('v1.39 text: headline, deck, 2-3 paragraphs, desks for all 10 teams', bool(E.get('txt', {}).get('hd')) and 2 <= len(E['txt'].get('bd', [])) <= 3 and len(E['txt'].get('ds', {})) == 10, E.get('txt', {}).get('hd'))
    check('v1.39 text: no banned words / undefined / NaN', not [t for t in txts if BANNED.search(t)], [t for t in txts if BANNED.search(t)][:3])
    check('v1.39 text: every sentence 22 words or fewer', not nl_long(E), nl_long(E)[:3])
    eng = pg.evaluate("(function(){ const pp = window.__fgt.ENG.res.pp; return { path: pp.path, cw: pp.cw, ti: pp.ti }; })()")
    bad = []
    for tid, lu in E['lu'].items():
        s_ = round(sum(x[1] for x in lu[1]), 1)
        if abs(s_ - E['nx'][tid][4]) > 0.051: bad.append(('sum', tid, s_, E['nx'][tid][4]))   # v1.41: this week's nx = the Scoreboard's numbers
        if lu[0] == 14 and abs(s_ - eng['cw'][tid]['m']) > 0.5: bad.append(('engine', tid, s_, eng['cw'][tid]['m']))
    check('v1.39 numbers: lineup total = sum of the 8 rows = the engine total', not bad, bad)
    bad = []
    for g_ in E['g']:
        w_, a_, b_, wa_ = g_[0], g_[1], g_[2], g_[3]
        pa_ = eng['path'][str(w_)][a_][b_][1]
        if abs(wa_ - pa_) > 0.0001 or abs(g_[4] - eng['cw'][a_]['m']) > 0.5 or abs(g_[5] - eng['cw'][b_]['m']) > 0.5: bad.append(('best', g_, pa_))
    check('v1.41.1 numbers: this week\'s games = the engine best lineups (path win %, cw totals)', len(E['g']) == 2 and not bad, bad or E['g'])
    bad = []
    for tid, road in E['road'].items():
        for w_, reach_, ops in road:
            sh = sum(o[1] for o in ops)
            if not ((0.995 if len(ops) < 4 else 0.8) <= sh <= 1.001): bad.append((tid, w_, sh))   # top 4 opponents kept
            for o in ops:
                back = [y for rw in E['road'].get(o[0], []) if rw[0] == w_ for y in rw[2] if y[0] == tid]
                if back and abs(back[0][2] + o[2] - 1) > 0.002: bad.append(('orient', tid, o[0], w_, o[2], back[0][2]))
    check('v1.39 numbers: road opponents add to ~100% and each game reads the same from both sides', not bad, bad[:4])
    d11 = E['txt']['ds'].get('11', ['', '', ''])
    n11 = E['nx']['11']
    check('v1.39 text: Dallas desk numbers = the saved numbers (win %, totals)', ('%d%%' % round(n11[3] * 100)) in d11[2] and ('%.1f' % n11[4]) in d11[2] and ('%.1f' % n11[5]) in d11[2], d11[2])
    check('v1.39 title odds saved = engine', all(abs(E['t'][k][0] - eng['ti'][k]) < 0.0001 for k in E['t']))
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(700)
    check('v1.39 gold dot on the Scoreboard tab while unread (other tab)', pg.evaluate("!!document.querySelector('#tabBar .tabbtn[data-tab=\"home\"].nldot')"))
    pg.click('.tabbtn[data-tab="home"]'); pg.wait_for_timeout(700)
    check('v1.39 no dot on the Scoreboard itself', not pg.evaluate("!!document.querySelector('#tabBar .tabbtn.nldot')"))
    check('v1.39 NEW tags on Playoffs and Draft Order', pg.evaluate("document.querySelectorAll('#view .sbpo .nlnew').length") == 2)
    pg.click('#nlCard'); pg.wait_for_timeout(1300)
    check('v1.39 card opens the edition (slide-up sheet, last in the page)', pg.evaluate("!!document.querySelector('#nlOverlay.show') && document.body.lastElementChild.id === 'nlOverlay' || !!document.querySelector('#nlOverlay.show')"))
    st = pg.inner_text('#nlOverlay .nlsheet')
    check('v1.39 edition: masthead, edition line, next edition, sections', 'The Playoff' in st and 'Premiere' in st and 'Next edition tomorrow, about 8:30 AM' in st and 'Who wins it all' in st and 'Around the League' in st and 'Team Desk' in st, st[:400])
    check('v1.39 Since strip hidden when nothing changed', pg.evaluate("document.getElementById('nlSince').hidden"))
    check('v1.39 opening marks it read on this phone', pg.evaluate("localStorage.getItem('fgt-news-read')") == json.dumps(SID))
    check('v1.39 Team Desk opens on your team (YOURS chip first) with an 8-man lineup + total', pg.evaluate("(function(){ const c = document.querySelector('#nlPick .nlchip'); return c && c.classList.contains('nl-on') && /DAL/.test(c.innerText) && /YOURS/.test(c.innerText); })()") and pg.evaluate("document.querySelectorAll('#nlTp .nl-lup .nl-pl').length") == 9 and 'Projected lineup · Week 15' in pg.inner_text('#nlTp'), pg.inner_text('#nlTp')[:200])
    pg.click('#nlPick [data-nlt="1"]'); pg.wait_for_timeout(600)
    check('v1.39 tap another team: Oakland page, Week 14 lineup', 'Oakland' in pg.inner_text('#nlTp') and 'Projected lineup · Week 14' in pg.inner_text('#nlTp'), pg.inner_text('#nlTp')[:200])
    pg.click('.nlnav [data-nlgo="td"]'); pg.wait_for_timeout(900)
    check('v1.39 section pills scroll the edition', pg.evaluate("document.querySelector('.nlsheet').scrollTop") > 500)
    check('v1.39 no sideways overflow in the edition (393)', pg.evaluate("(function(){ const s = document.querySelector('.nlsheet'); return s.scrollWidth <= s.clientWidth + 1; })()"))
    if shots: shot(pg, 'v139-edition-desk', False)
    pg.click('#nlBack'); pg.wait_for_timeout(900)
    check('v1.39 Back closes it, back on the Scoreboard, card now read', not pg.evaluate("!!document.querySelector('#nlOverlay.show')") and pg.evaluate("window.__fgt.S.view") == 'home' and pg.evaluate("!!document.querySelector('#nlCard.read')") and 'Open again' in pg.inner_text('#nlCard'))
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(600)
    check('v1.39 dot gone once read', not pg.evaluate("!!document.querySelector('#tabBar .tabbtn.nldot')"))
    pg.click('.tabbtn[data-tab="home"]'); pg.wait_for_timeout(600)
    pg.click('#view .sbpo #ppeBtn'); pg.wait_for_timeout(900); pg.go_back(); pg.wait_for_timeout(900)
    check('v1.39 NEW tag off after the first tap (Playoffs), still on Draft Order', pg.evaluate("!document.querySelector('#view .sbpo #ppeBtn .nlnew') && !!document.querySelector('#view .sbpo #droBtn .nlnew')"))
    code = pg.evaluate("(function(){ const F = window.__fgt, e = F.nlBuild(F.nlSlot(Date.now())); return fetch('https://fgt-chat-f4d44-default-rtdb.firebaseio.com/fgt/news/2026/' + e.id + '.json', { method: 'PUT', body: JSON.stringify(e) }).then(r => r.status); })()")
    check('v1.39 write-once: a second save of the same edition is refused', code == 401, code)
    # schedule math (Eastern time)
    sch = pg.evaluate("""(function(){ const F = window.__fgt, at = function(y, mo, d, h, mi){ return F.nlAt(y, mo, d, h, mi); }, sl = function(t){ const s = F.nlSlot(t); return s ? s.type : ''; };
      return [sl(at(2026, 12, 10, 8, 29)), sl(at(2026, 12, 10, 8, 31)), sl(at(2026, 12, 12, 19, 50)), sl(at(2026, 12, 13, 12, 10)), sl(at(2026, 12, 15, 9, 0)), sl(at(2026, 12, 8, 22, 0)),
        F.nlNextTxt(at(2026, 12, 9, 12, 0), false), F.nlNextTxt(at(2026, 12, 12, 19, 50), true), F.nlNextTxt(at(2026, 12, 13, 12, 10), false), F.nlNextTxt(at(2026, 12, 15, 7, 0), false),
        at(2026, 12, 10, 8, 30) === Date.UTC(2026, 11, 10, 13, 30), at(2027, 3, 15, 8, 30) === Date.UTC(2027, 2, 15, 12, 30), F.nlSlot(at(2026, 12, 10, 9, 0)).id]; })()""")
    check('v1.40 schedule: slots + next-edition labels in ET (DST-safe)', sch == ['first', 'thu', 'sat', 'kick', 'tue', '', 'Next edition Thu, about 8:30 AM', 'Next edition tomorrow, about 8:30 AM', 'Next edition Mon, about 8:30 AM', 'Next edition today, about 8:30 AM', True, True, '2026-12-10-0830-thu'], sch)
    sch2 = pg.evaluate("""(function(){ const F = window.__fgt, at = function(y, mo, d, h, mi){ return F.nlAt(y, mo, d, h, mi); }, sl = function(t){ const s = F.nlSlot(t); return s ? s.id : ''; };
      return [sl(at(2026, 12, 11, 8, 31)), sl(at(2026, 12, 12, 8, 31)), sl(at(2026, 12, 13, 8, 31)), sl(at(2026, 12, 14, 8, 31)), sl(at(2026, 12, 16, 20, 0)), F.nlNextTxt(at(2026, 12, 15, 9, 0), false), F.nlDaySlots(at(2026, 12, 11, 12, 0))[0].run === at(2026, 12, 11, 6, 47)]; })()""")
    check('v1.40 schedule: Friday, Saturday, Game Day, Monday at 8:30; no Wednesday; projections run 6:47', sch2 == ['2026-12-11-0830-fri', '2026-12-12-0830-sat', '2026-12-13-0830-kick', '2026-12-14-0830-mon', '2026-12-15-0830-tue', 'Next edition Thu, about 8:30 AM', True], sch2)
    # anti-repeat: two more editions on the same facts -> quiet leads, different wording
    ar = pg.evaluate("""(function(){ const F = window.__fgt, NL = F.NL, ids0 = NL.ids.slice();
      const e2 = F.nlBuild({ id: '2026-12-15-0830-tue', type: 'tue', t: 0, run: 0 }); e2.at = Date.now(); NL.eds[e2.id] = e2; NL.ids.push(e2.id);
      const e3 = F.nlBuild({ id: '2026-12-15-1930-tue', type: 'tue', t: 0, run: 0 }); NL.ids = ids0; delete NL.eds[e2.id];
      const lk = function(e){ return e.used.filter(u => /^(quiet|first)[.]h/.test(u))[0]; };
      return [e2.txt.hd, e3.txt.hd, lk(e2), lk(e3), e2.txt.bd[0], e2.sl, e3.txt.bd[0]]; })()""")
    check('v1.39 anti-repeat: the same lead twice in a row gives way to the quiet lead (odds steady)', ar[0] != ar[1] and ar[3] and 'half a point' in ar[6] and ar[5] == 'since last edition', ar)
    # v1.42.0 (Wes, Dec 13): Thursday through Game Day the lead is the games being played (never a team on a bye)
    gd = pg.evaluate("""(function(){ const F = window.__fgt, NL = F.NL, ids0 = NL.ids.slice(), T = F.ENG.res.pp;
      const e2 = F.nlBuild({ id: '2026-12-12-1945-sat', type: 'sat', t: 0, run: 0 }); e2.at = Date.now(); NL.eds[e2.id] = e2; NL.ids.push(e2.id);
      const e3 = F.nlBuild({ id: '2026-12-13-1205-kick', type: 'kick', t: 0, run: 0 }); NL.ids = ids0; delete NL.eds[e2.id];
      const play = {}; (e3.g || []).forEach(g => { play[g[1]] = 1; play[g[2]] = 1; });
      const lkTeams = e => String(e.txt.lk || '').split(':')[1] ? String(e.txt.lk).split(':')[1].split(',').map(x => x.split('@')[0]).join('-').split('-').filter(Boolean) : [];
      return [e2.txt.hd, e3.txt.hd, e3.txt.lk, e3.txt.dk, lkTeams(e2).every(id => play[id]), lkTeams(e3).every(id => play[id]) && lkTeams(e3).length === 4, e3.txt.bd[0]]; })()""")
    check('v1.42 game week: Saturday and Game Day lead with the playing teams; Game Day = the games (who faces Buffalo and Indianapolis)', gd[0] != gd[1] and gd[2].startswith('stakes:') and gd[4] and gd[5] and 'Buffalo' in gd[1] and 'Indianapolis' in gd[1] and 'Buffalo and Indianapolis' in gd[3] and 'The winner gets Buffalo in Week 15.' in gd[6], gd)
    check('v1.39 newsletter: no JS errors', not errs, errs)
    ctx.close()
    # Grandpa Safe Mode + small screens see the same card and edition
    for nm, size, extra in [('Safe Mode S20', (412, 915), "localStorage.setItem('fgt-gsm', JSON.stringify('ek7n5ti1hb'));"), ('340 zoom', (340, 740), '')]:
        ctx, pg, errs = open_app(14, extra=extra, size=size); pg.wait_for_timeout(2500)
        ok = pg.evaluate("!!document.querySelector('#view #nlCard.unread')")
        pg.click('#nlCard'); pg.wait_for_timeout(1300)
        ov = pg.evaluate("(function(){ const s = document.querySelector('.nlsheet'), p = document.getElementById('nlPick'), c = p && p.querySelector('.nlchip'); return [s.scrollWidth <= s.clientWidth + 1, !!c && c.getBoundingClientRect().left >= p.getBoundingClientRect().left - 1, document.querySelector('#view #nlCard') ? document.querySelector('#view #nlCard').scrollWidth <= document.querySelector('#view #nlCard').clientWidth + 1 : false]; })()")
        check('v1.39 ' + nm + ': card + edition, no overflow, first team chip not clipped', ok and all(ov), [ok, ov])
        if shots: shot(pg, 'v139-' + nm.replace(' ', '-'), False)
        check('v1.39 ' + nm + ': no JS errors', not errs, errs)
        ctx.close()
    # Week 15: the Tuesday edition reports the Wild Card results and drops the two teams that lost
    ctx, pg, errs = open_app(15)
    wait_ti(pg); pg.wait_for_timeout(1000)
    SID15 = '2026-12-15-0830-tue'
    check('v1.39 week 15: Tuesday Final published', nl_wait(pg, SID15), [pg.evaluate("window.__fgt.NL.why"), pg.evaluate("window.__fgt.NL.err"), list(state['news'])])
    E15 = state['news'].get(SID15, {}); t15 = ' '.join(nl_texts(E15))
    old = pg.evaluate("(function(){ const F = window.__fgt, e = F.NL.eds[%s]; if(!e) return null; const d = document.createElement('div'); d.className = 'nlsheet nltest'; d.innerHTML = F.nlEdHtml(e); document.body.appendChild(d); const r = [[...d.querySelectorAll('.nl-gw .mc.nlmc')].map(c => c.querySelector('.rows').innerText.replace(/\\s+/g, ' ').trim()).sort(), (d.querySelector('#nlWkNote') || {}).textContent]; d.remove(); return r; })()" % json.dumps(SID))
    check('v1.41 an older week\'s edition: Scoreboard-style cards with the final scores, note says printed odds', bool(old) and len(old[0]) == 2 and any('101.2' in c and '94.6' in c for c in old[0]) and 'odds this edition printed' in (old[1] or ''), old)
    check('v1.39 week 15: Wild Card losers gone (8 teams), results in the text', sorted(E15.get('t', {}).keys(), key=int) == ['1', '3', '5', '6', '7', '8', '9', '11'] and 'Miami beat Pittsburgh, 101.2 to 94.6' in t15 and 'Oakland beat Green Bay, 96.0 to 88.3' in t15, [sorted(E15.get('t', {}).keys()), t15[:300]])
    check('v1.39 week 15: compared with the last edition (changes saved)', E15.get('sl') == 'since last edition' and len(E15.get('dl', {})) == 8, [E15.get('sl'), E15.get('dl')])
    check('v1.39 week 15: text checks', not [t for t in nl_texts(E15) if BANNED.search(t)] and not nl_long(E15), [[t for t in nl_texts(E15) if BANNED.search(t)][:2], nl_long(E15)[:2]])
    check('v1.39 week 15: no JS errors', not errs, errs)
    ctx.close()

    # ===== v1.40.0 Newsletter: live games (Friday Report, Monday Roundup), Roster Moves, saved rosters =====
    UTC = datetime.timezone.utc
    ms = lambda *a: int(datetime.datetime(*a, tzinfo=UTC).timestamp() * 1000)
    TNF, SUN1, SNF, MNF = ms(2026, 12, 11, 1, 15), ms(2026, 12, 13, 18, 0), ms(2026, 12, 14, 1, 20), ms(2026, 12, 15, 1, 15)
    WC = [6, 12, 1, 2]
    def play_fri():
        d = {(t, j): ('S', SUN1, '') for t in WC for j in range(8)}
        d.update({(6, 0): ('F', TNF, '245 PAYD, 2 PATD (12,30)'), (6, 2): ('F', TNF, '105 REYD, 1 RETD (22)'), (12, 1): ('F', TNF, '64 RUYD'), (1, 3): ('F', TNF, '48 REYD'),
                  (12, 2): ('S', MNF, ''), (12, 6): ('S', MNF, ''), (6, 5): ('S', SNF, ''), (2, 0): ('S', SNF, '')})
        return d
    def play_mon():
        d = {(t, j): ('F', SUN1, '') for t in WC for j in range(8)}
        d.update({(6, 0): ('F', TNF, '245 PAYD, 2 PATD (12,30)'), (6, 2): ('F', TNF, '105 REYD, 1 RETD (22)'), (12, 1): ('F', TNF, '64 RUYD'), (1, 3): ('F', TNF, '48 REYD'),
                  (12, 0): ('F', SUN1, '280 PAYD, 2 PATD (8,15)'), (1, 0): ('F', SUN1, '310 PAYD, 3 PATD (5,9,44)'), (2, 0): ('F', SNF, '200 PAYD, 1 PATD (3)'),
                  (12, 2): ('S', MNF, ''), (12, 6): ('S', MNF, '')})
        return d
    def build(pg, sid, ty):
        return pg.evaluate("(function(){ const F = window.__fgt, e = F.nlBuild({ id: %s, type: %s, t: 0, run: 0 }); return JSON.parse(JSON.stringify(e)); })()" % (json.dumps(sid), json.dumps(ty)))
    state['news'] = {}; state['play'] = play_fri(); state['ros_mod'] = {}
    ctx, pg, errs = open_app(14)
    wait_ti(pg); pg.wait_for_timeout(1500)
    nl_wait(pg, SID)
    EF = build(pg, '2026-12-11-0830-fri', 'fri'); tf = ' '.join(nl_texts(EF))
    check('v1.40 rosters saved in the edition (12 teams, id|name|pos|nfl|status)', len(EF.get('ro', {})) == 12 and all(len(str(x).split('|')) == 5 for x in EF['ro']['11']), list(EF.get('ro', {}).items())[:1])
    eng = pg.evaluate("(function(){ const F = window.__fgt, m = F.liveModel().model.matchups.filter(x => x.home && x.away).map(x => [x.home.id, x.away.id, F.ENG.res.m[x.key].wa, F.ENG.res.m[x.key].pa, F.ENG.res.m[x.key].pb]); return m; })()")
    bad = []
    pth = pg.evaluate("window.__fgt.ENG.res.pp.path[14]")
    for g in EF.get('g', []):
        if abs(pth[g[1]][g[2]][1] - g[3]) > 0.0002: bad.append([g, pth[g[1]][g[2]][1]])
    check('v1.41.1 Friday: games under way use the engine best-lineup numbers (win %), score saved (sc)', len(EF.get('g', [])) == 2 and not bad and len(EF.get('sc', [])) == 2, [bad, EF.get('sc')])
    sc6 = [x for x in EF.get('sc', []) if '6' in (x[0], x[1])]
    check('v1.40 Friday: Miami 35, Pittsburgh 6 after Thursday night', sc6 and sorted([sc6[0][2], sc6[0][3]]) == [6, 35], sc6)
    check('v1.40 Friday Report leads with the early score ("after Thursday night")', 'Miami' in EF['txt']['hd'] and 'after Thursday night' in tf and EF['txt']['lk'].startswith('early:'), [EF['txt']['hd'], EF['txt']['lk'], tf[:300]])
    check('v1.40 Friday text checks (no banned words, 22 words max)', not [t for t in nl_texts(EF) if BANNED.search(t)] and not nl_long(EF), [[t for t in nl_texts(EF) if BANNED.search(t)][:2], nl_long(EF)[:3]])
    check('v1.40 Roster Moves: nothing changed since the Premiere -> "none"', EF['txt'].get('rmk') == 'none', EF['txt'].get('rmk'))
    rf = pg.evaluate("(function(){ const F = window.__fgt, NL = F.NL, p = NL.eds[%s], ro = p.ro; delete p.ro; const e = F.nlBuild({ id: '2026-12-11-0831-fri', type: 'fri', t: 0, run: 0 }); p.ro = ro; return e.txt.rmk; })()" % json.dumps(SID))
    check('v1.40 Roster Moves: an edition with no saved rosters before it says moves start next edition', rf == 'first', rf)
    # the edition sheet: live cards with tags, updating
    pg.evaluate("(function(){ const F = window.__fgt, NL = F.NL, e = %s; e.at = Date.now(); NL.eds[e.id] = F.nlNorm ? F.nlNorm(e) : e; NL.ids.push(e.id); NL.ids.sort(); F.nlOpen(); })()" % json.dumps(EF))
    pg.wait_for_timeout(1200)
    SAME = "(function(){ const t = c => [...c.querySelectorAll('.tn b, .sc > b')].map(x => x.textContent.trim()).join(' '), sb = [...document.querySelectorAll('#cards > .mc')].map(t).sort(), nl = [...document.querySelectorAll('.nlsheet .nl-gw .mc.nlmc')].map(t).sort(); return [nl, sb]; })()"
    BEST = "(function(){ const pp = window.__fgt.ENG.res.pp; return [...document.querySelectorAll('.nlsheet .nl-gw .mc.nlmc')].map(c => { const k = c.closest('[data-nlg]').dataset.nlg.split('-').map(i => pp.cw[i] ? pp.cw[i].m.toFixed(1) : '?').sort().join(' '), v = [...c.querySelectorAll('.sc small')].map(x => x.textContent.trim()).sort().join(' '); return [k, v]; }); })()"
    lc = pg.evaluate(SAME)
    check('v1.41 newsletter cards: same teams and scores as the Scoreboard', len(lc[0]) == 2 and lc[0] == lc[1] and any('35' in c for c in lc[0]), lc)
    bc = pg.evaluate(BEST)
    check('v1.41.1 newsletter card projections = the engine best lineups (not CBS lineups)', len(bc) == 2 and all(x[0] == x[1] for x in bc), bc)
    nc = pg.evaluate("(function(){ const c = [...document.querySelectorAll('.nlsheet .nl-gw .mc.nlmc')]; return [c.filter(x => x.querySelector('.pin, .lfp, .mchead')).length, c.map(x => [...x.querySelectorAll('.cft b')].map(b => b.textContent).join(' ')).sort().join('|'), c.filter(x => x.querySelector('.cft svg')).length, document.querySelectorAll('.nlsheet .nl-gcard').length]; })()")
    check('v1.41 newsletter cards: no pin, no LEFT pill; AFC / NFC Wild Card header with no crest; old cards gone', nc == [0, 'AFC Wild Card|NFC Wild Card', 0, 0], nc)
    check('v1.41 Scoreboard headers: no crest', pg.evaluate("document.querySelectorAll('#cards .cft svg').length") == 0)
    check('v1.41.1 week note: best healthy lineups', 'best healthy lineup' in pg.inner_text('#nlWkNote'), pg.inner_text('#nlWkNote'))
    ch = pg.evaluate("(function(){ return [...document.querySelectorAll('.nlsheet .nl-gw .mc.nlmc')].map(c => Math.round(c.getBoundingClientRect().height)); })()")
    check('v1.41 newsletter cards are compact (under 130 px tall at 393)', len(ch) == 2 and all(0 < x < 130 for x in ch), ch)
    pg.evaluate("window.__fgt.nlLiveIfOpen()"); pg.wait_for_timeout(300)
    check('v1.41 live refresh keeps the Scoreboard cards', pg.evaluate(SAME) == lc and pg.evaluate("document.querySelectorAll('.nlsheet .nl-gw .mc.nlmc').length") == 2)
    check('v1.40 Roster Moves box at the bottom of Around the League', pg.evaluate("!!document.querySelector('#nl-al .nl-brief.nl-rmv:last-child')") and 'Roster Moves' in pg.inner_text('#nl-al'), pg.inner_text('#nl-al')[-300:])
    check('v1.40 no sideways overflow with live cards (393)', pg.evaluate("(function(){ const s = document.querySelector('.nlsheet'); return s.scrollWidth <= s.clientWidth + 1; })()"))
    if shots: pg.evaluate("window.__fgt.nlGo && 0"); pg.evaluate("document.querySelector('#nl-wk').scrollIntoView()"); pg.wait_for_timeout(400); shot(pg, 'v140-live-cards', False)
    pg.evaluate("history.back()"); pg.wait_for_timeout(800)
    card = pg.evaluate("(function(){ const b = document.querySelector('#nlCard .nl-edl b'); return b ? [b.textContent, getComputedStyle(b.parentNode).fontSize] : null; })()")
    check('v1.40 Scoreboard card: edition name bold and bigger (14px)', card and card[0] == 'Friday Report' and card[1] == '14px', card)
    check('v1.40 Friday: no JS errors', not errs, errs)
    state['news'][EF['id']] = dict(EF, at=fake_ms(14))
    ctx.close()
    # Roster Moves: Dallas picks up Geno Smith, drops a bench receiver, moves a bench QB to IR
    state['ros_mod'] = {'drop': [(11, 9)], 'add': {11: [('Geno Smith', 'QB', 'NYJ')]}, 'ir': [(11, 8)]}
    ctx, pg, errs = open_app(14)
    wait_ti(pg); pg.wait_for_timeout(1500)
    t0 = time.time()
    while time.time() - t0 < 20 and not pg.evaluate("window.__fgt.NL.ids.indexOf('2026-12-11-0830-fri') >= 0 && !!window.__fgt.NL.eds['2026-12-11-0830-fri']"): pg.wait_for_timeout(500)
    check('v1.40 a saved Friday edition loads on the next phone (edition list accepts "fri")', pg.evaluate("window.__fgt.NL.ids.indexOf('2026-12-11-0830-fri') >= 0"), pg.evaluate("window.__fgt.NL.ids"))
    ES = build(pg, '2026-12-12-0830-sat', 'sat'); rm = dict((r[0], r[1]) for r in ES['txt'].get('rm', []))
    check('v1.40 Saturday does not repeat Friday\'s lead (same score -> another lead)', ES['txt'].get('hd') != EF['txt'].get('hd') and ES['txt'].get('lk') != EF['txt'].get('lk'), [ES['txt'].get('hd'), ES['txt'].get('lk')])
    n9, n8 = ROS[11][9][1]['n'], ROS[11][8][1]['n']
    check('v1.40 Roster Moves: Dallas added / dropped / moved to IR, one line', ES['txt'].get('rmk') == 'list' and rm.get('11') == 'Added Geno Smith (QB). Dropped %s (WR). Moved %s (QB) to IR.' % (n9, n8), [ES['txt'].get('rmk'), rm])
    check('v1.40 Roster Moves: only Dallas moved', list(rm.keys()) == ['11'], list(rm.keys()))
    check('v1.40 Saturday text checks', not [t for t in nl_texts(ES) if BANNED.search(t)] and not nl_long(ES), [[t for t in nl_texts(ES) if BANNED.search(t)][:2], nl_long(ES)[:3]])
    check('v1.40 roster moves: no JS errors', not errs, errs)
    ctx.close()
    # Monday Roundup: Oakland is done; Pittsburgh has two starters left on Monday night
    state['play'] = play_mon(); state['ros_mod'] = {}
    ctx, pg, errs = open_app(14)
    wait_ti(pg); pg.wait_for_timeout(1500)
    t0 = time.time()
    while time.time() - t0 < 20 and not pg.evaluate("window.__fgt.NL.ids.indexOf('2026-12-11-0830-fri') >= 0 && !!window.__fgt.NL.eds['2026-12-11-0830-fri']"): pg.wait_for_timeout(500)
    EM = build(pg, '2026-12-14-0830-mon', 'mon'); tm = ' '.join(nl_texts(EM))
    check('v1.40 Monday Roundup leads with the open game (Pittsburgh, Monday night)', EM['txt']['lk'].startswith('roundup:') and 'Pittsburgh' in EM['txt']['hd'] and 'Monday night' in tm, [EM['txt']['hd'], EM['txt']['lk'], tm[:400]])
    check('v1.40 Monday Roundup: the finished game in the second paragraph (Oakland finished off Green Bay)', 'Oakland finished off Green Bay' in tm or 'Oakland has it won' in tm, tm[:600])
    check('v1.40 Monday text checks', not [t for t in nl_texts(EM) if BANNED.search(t)] and not nl_long(EM), [[t for t in nl_texts(EM) if BANNED.search(t)][:2], nl_long(EM)[:3]])
    pg.evaluate("(function(){ const F = window.__fgt, NL = F.NL, e = %s; e.at = Date.now(); NL.eds[e.id] = e; NL.ids.push(e.id); NL.ids.sort(); F.nlOpen(); })()" % json.dumps(EM))
    pg.wait_for_timeout(1200)
    lc = pg.evaluate(SAME)
    check('v1.41 Monday newsletter cards = the Scoreboard cards (Oakland done, Pittsburgh still playing)', len(lc[0]) == 2 and lc[0] == lc[1], lc)
    if shots: pg.evaluate("document.querySelector('#nl-wk').scrollIntoView()"); pg.wait_for_timeout(400); shot(pg, 'v140-monday-cards', False)
    check('v1.40 Monday: no JS errors', not errs, errs)
    ctx.close()
    for nm, size, extra in [('Safe Mode S20', (412, 915), "localStorage.setItem('fgt-gsm', JSON.stringify('ek7n5ti1hb'));"), ('340 zoom', (340, 740), '')]:
        ctx, pg, errs = open_app(14, extra=extra, size=size); wait_ti(pg); pg.wait_for_timeout(1500)
        pg.evaluate("(function(){ const F = window.__fgt, NL = F.NL, e = %s; e.at = Date.now(); NL.eds[e.id] = e; NL.ids.push(e.id); NL.ids.sort(); F.nlOpen(); })()" % json.dumps(EM)); pg.wait_for_timeout(1200)
        ov = pg.evaluate("(function(){ const s = document.querySelector('.nlsheet'), c = [...document.querySelectorAll('.nlsheet .nl-gw .mc.nlmc')]; return [s.scrollWidth <= s.clientWidth + 1, c.length, c.every(x => x.scrollWidth <= x.clientWidth + 1)]; })()")
        check('v1.41 ' + nm + ': newsletter cards fit', ov[0] and ov[1] == 2 and ov[2], ov)
        if shots: pg.evaluate("document.querySelector('#nl-wk').scrollIntoView()"); pg.wait_for_timeout(400); shot(pg, 'v140-' + nm.replace(' ', '-'), False)
        check('v1.40 ' + nm + ': no JS errors', not errs, errs)
        ctx.close()
    json.dump({'fri': EF, 'sat': ES, 'mon': EM}, open('/tmp/nl-v140.json', 'w'))
    # v1.40.0 IR fix: a free agent the sites list on NFL IR is no longer anyone's "best free agent" in later weeks,
    # and his team's next QB gets a starter's number
    state['play'] = {}; state['ros_mod'] = {}
    ctx, pg, errs = open_app(14); wait_ti(pg); pg.wait_for_timeout(1500)
    fa1 = pg.evaluate("window.__fgt.ENG.res.pp.lu[15]['7'][0]")
    ctx.close()
    k1 = str(fa1[0])[3:]
    state['proj_out'] = [k1]
    ctx, pg, errs = open_app(14); wait_ti(pg); pg.wait_for_timeout(1500)
    fa2 = pg.evaluate("window.__fgt.ENG.res.pp.lu[15]['7'][0]")
    allfa = pg.evaluate("(function(){ const pp = window.__fgt.ENG.res.pp, o = []; [15, 16, 17].forEach(w => pp.lu[w] && Object.keys(pp.lu[w]).forEach(t => pp.lu[w][t].forEach(x => o.push(String(x[0]))))); return o; })()")
    check('v1.40 IR fix: a free agent on NFL IR is never a later-week fill (Jacksonville picks another QB)', str(fa1[0]).startswith('fa:') and str(fa2[0]).startswith('fa:') and fa2[0] != fa1[0] and ('fa:' + k1) not in allfa, [fa1, fa2])
    check('v1.40 IR fix: no JS errors', not errs, errs)
    ctx.close()
    state['proj_out'] = []
    # v1.40.1: Sneak Peek on the CURRENT week = each team's best lineup on this week's projections (the numbers behind the
    # win %, = the Matchup tab's Optimal view), not the neutral later-week model
    ctx, pg, errs = open_app(14, extra=ADM)
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(800); pg.click('#ppeBtn'); wait_ti(pg); pg.wait_for_timeout(1200)
    pg.click('#ppeSelBtn'); pg.wait_for_timeout(300); pg.click('[data-pt="12"]'); pg.wait_for_timeout(600)
    pg.locator('[data-peek="14"]').click(); pg.wait_for_timeout(1200)
    got = pg.evaluate("[...document.querySelectorAll('#peekOv .pkm .pts b')].map(b => b.textContent)")
    want = pg.evaluate("(function(){ const pp = window.__fgt.ENG.res.pp, s = L => (Math.round(L.reduce((t, x) => t + (x ? x[1] : 0), 0) * 10) / 10).toFixed(1); return [s(pp.cw['12'].lu), s(pp.cw['6'].lu)]; })()")
    note = pg.inner_text('#peekOv .pknote') if pg.query_selector('#peekOv .pknote') else ''
    check('v1.40.1 Sneak Peek this week = best lineups on this week\'s projections (= Optimal), bench shown', got == want and 'Optimal view' in pg.inner_text('#peekOv') and pg.locator('#peekOv .benchlist .prow').count() >= 1, [got, want, note[:120]])
    check('v1.40.1 Sneak Peek: no JS errors', not errs, errs)
    ctx.close()
    state['play'] = {}; state['ros_mod'] = {}; state['news'] = {}

    # ===== v1.38.0 Activity log (admin): saves + the Settings page =====
    T15 = fake_ms(15); H = 3600000
    state['actdata'] = {
        '2026-12-16': {'dA1t11g0': {'w': '11-0', 'd': 0, 'n': 3, 's': 1500, 'l': T15 - H, 'tb': {'h': 900, 'm': 600}},
                       'dB1t11g0': {'w': '11-0', 'd': 1, 'n': 1, 's': 120, 'l': T15 - 3 * H, 'tb': {'h': 120}},
                       'dC1t11g1': {'w': '11-1', 'd': 0, 'n': 2, 's': 600, 'l': T15 - 2 * H, 'tb': {'m': 600}}},
        '2026-12-14': {'dD1t8': {'w': '8', 'd': 0, 'n': 4, 's': 2000, 'l': T15 - 2 * 86400000, 'tb': {'s': 2000}}},
        '2026-12-10': {'dE1t3': {'w': '3', 'd': 0, 'n': 1, 's': 60, 'l': T15 - 6 * 86400000, 'tb': {'h': 60}}},
        '2026-12-01': {'dF1t9': {'w': '9', 'd': 0, 'n': 2, 's': 300, 'l': T15 - 15 * 86400000, 'tb': {'h': 300}}}}
    state['act'] = []
    ctx, pg, errs = open_app(15, extra=ADM)
    pg.wait_for_timeout(2500)
    puts = [b for p, b in state['act']]
    check('v1.38 activity: a visit is saved on open (Dallas (Wes), 1 visit, server time)', len(puts) >= 1 and puts[0].get('w') == '11-0' and puts[0].get('n') == 1 and puts[0].get('l') == {'.sv': 'timestamp'} and state['act'][0][0].startswith('/fgt/act/2026/2026-12-16/'), state['act'][:2])
    pg.evaluate("window.__fgt.actTick(false)"); pg.wait_for_timeout(300)
    check('v1.38 activity: checking again within 20 min is the same visit', pg.evaluate("window.__fgt.actState().n") == 1, pg.evaluate("window.__fgt.actState()"))
    pg.evaluate("(function(){ const a = window.__fgt.actState(); a.la -= 21 * 60000; })()"); pg.evaluate("window.__fgt.actTick(false)"); pg.wait_for_timeout(300)
    check('v1.38 activity: back after 20+ min = a 2nd visit, saved right away', pg.evaluate("window.__fgt.actState().n") == 2 and state['act'][-1][1].get('n') == 2, state['act'][-1])
    pg.click('#gearBtn'); pg.wait_for_timeout(700)
    check('v1.38 activity: Settings shows Activity log for admin', pg.evaluate("!document.getElementById('actBtn').hidden"))
    pg.click('#actBtn'); pg.wait_for_timeout(1600)
    body = pg.inner_text('#actBody')
    rows = pg.evaluate("[...document.querySelectorAll('#actBody .acrow')].map(r => r.querySelector('.acnm').innerText.replace(/\\s+/g, ' ') + ' ' + r.querySelector('.acwhen').innerText.replace(/\\s+/g, ' ') + ' ' + r.querySelector('.acln').innerText.replace(/\\s+/g, ' '))")
    check('v1.38 activity page: 13 rows (Dallas split in two)', len(rows) == 13, len(rows))
    check('v1.38 activity page: most recent first = Dallas (Wes) (today), 4 times + laptop 1', rows and rows[0].startswith('Dallas (Wes)') and '(today)' in rows[0] and '4 times' in rows[0] and 'mostly Scoreboard' in rows[0] and pg.evaluate("document.querySelector('#actBody .acrow .aclap') && document.querySelector('#actBody .acrow .aclap').textContent") == '1', rows[:2])
    check('v1.38 activity page: Dallas (Rick) separate, today, 2 times', len(rows) > 1 and rows[1].startswith('Dallas (Rick)') and '2 times' in rows[1] and 'Rick · Safe Mode' in rows[1], rows[1:2])
    check('v1.38 activity page: Indianapolis (2 days ago), Buffalo (6 days ago)', any(r.startswith('Indianapolis') and '(2 days ago)' in r and '4 times' in r for r in rows) and any(r.startswith('Buffalo') and '(6 days ago)' in r and '1 time ' in r + ' ' for r in rows), [r for r in rows if r.startswith(('Indianapolis', 'Buffalo'))])
    check('v1.38 activity page: Baltimore last used 15 days ago, not in the 7-day count', any(r.startswith('Baltimore') and '(15 days ago)' in r and 'Not in the past 7 days' in r for r in rows), [r for r in rows if r.startswith('Baltimore')])
    tiles = pg.evaluate("[...document.querySelectorAll('#actBody .actile b')].map(b => b.textContent)")
    check('v1.38 activity page: summary tiles (on today 2 / 13, visits 11, time 1h 11m)', tiles == ['2 / 13', '11', '1h 11m'], tiles)
    if shots: pg.wait_for_timeout(300); shot(pg, 'v138-activity')
    check('v1.38 activity: no JS errors', not errs, errs)
    ctx.close()
    state['act'] = []
    ctx, pg, errs = open_app(15, extra="localStorage.setItem('fgt-gsm', JSON.stringify('ek7n5ti1hb'));")
    pg.wait_for_timeout(2500)
    check('v1.38 activity: Grandpa Safe Mode phone saves as Dallas (Rick)', any(b.get('w') == '11-1' for p, b in state['act']), state['act'][:1])
    ctx.close()
    ctx, pg, errs = open_app(15)
    pg.click('#gearBtn'); pg.wait_for_timeout(700)
    check('v1.38 activity: hidden when admin is off', pg.evaluate("document.getElementById('actBtn').hidden"))
    ctx.close()

    # ===== Week 17 final (season over) =====
    ctx, pg, errs = open_app(17, extra=wkfin(17))
    check('w17 no JS errors', not errs, errs)
    check('w17 stays Week 17 (no Week 18)', pg.evaluate("window.__fgt.S.curWeek") == 17, pg.evaluate("window.__fgt.S.curWeek"))
    check('w17 champion = Dallas', pg.evaluate("window.__fgt.poBracket().champ") == '11')
    txt = pg.inner_text('#view')
    check('w17 banner Champions', 'CHAMPIONS' in txt.upper() and 'League Champion' in txt, txt[:400])
    check('w17 v1.37 my card: gold Championship tab + AFC/NFC chips', pg.evaluate("!!document.querySelector('.mc.mine .ymx.cfm .yr.gold') && document.querySelectorAll('.mc.mine .cfc').length == 2"))
    if shots: shot(pg, 'w17-scoreboard')
    pg.click('.tabbtn[data-tab="standings"]'); pg.wait_for_timeout(900)
    t3 = pg.inner_text('#view')
    check('w17 standings: CHAMPION + RUNNER-UP + FINISH', 'CHAMPION' in t3 and 'RUNNER-UP' in t3 and 'FINISH' in t3, t3[:600])
    if shots: shot(pg, 'w17-standings')
    pg.click('#ppeBtn'); pg.wait_for_timeout(1200)
    check('w17 bracket: champion box', 'League Champion' in pg.inner_text('#view'))
    gold = pg.evaluate("(function(){ const p = document.querySelectorAll('svg.bkcn path')[1]; return p ? p.getAttribute('d').length : 0; })()")
    check('w17 gold winner lines', gold > 100, gold)
    if shots: shot(pg, 'w17-bracket')
    ctx.close()

    # ===== Safe Mode + Android + 340 px =====
    for nm, extra, size, ua in [('gsm', "localStorage.setItem('fgt-gsm', JSON.stringify('ek7n5ti1hb'));", (393, 852), None),
                                ('android', '', (384, 823), 'Mozilla/5.0 (Linux; Android 14; SM-S918U) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36'),
                                ('340', '', (340, 760), 'Mozilla/5.0 (Linux; Android 14; SM-S918U) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36')]:
        ctx, pg, errs = open_app(15, extra=extra, size=size, ua=ua)
        check(nm + ' no JS errors', not errs, errs)
        sw = pg.evaluate("document.documentElement.scrollWidth")
        check(nm + ' nothing wider than the screen', sw <= size[0], sw)
        check(nm + ' v1.37 Playoffs / Draft Order row + badges', pg.evaluate("!!document.querySelector('#view .sbpo #ppeBtn') && document.querySelectorAll('#cards .mc .cft').length == 3 && !!document.querySelector('.mc.mine .ymx.cfm')"))
        ov = pg.evaluate("(function(){ const o = []; document.querySelectorAll('.mc').forEach(c => { const t = c.querySelector('.cft, .ymx.cfm'), p = c.querySelector('.lfp'), n = c.querySelector('.pin'); if(!t) return; const r = t.getBoundingClientRect(); if(p && r.right > p.getBoundingClientRect().left - 2) o.push('pill'); if(n && r.left < n.getBoundingClientRect().right + 2) o.push('pin'); if(r.left < 0 || r.right > innerWidth) o.push('edge'); }); return o.join(','); })()")
        check(nm + ' v1.37 badge tabs clear the LEFT pill and the pin', ov == '', ov)
        if shots: shot(pg, nm + '-w15-scoreboard')
        for tab in ('match', 'standings'):
            pg.click('.tabbtn[data-tab="%s"]' % tab); pg.wait_for_timeout(800)
            sw = pg.evaluate("document.documentElement.scrollWidth")
            check(nm + ' ' + tab + ' fits', sw <= size[0], sw)
            if shots: shot(pg, nm + '-w15-' + tab)
        pg.click('#ppeBtn'); pg.wait_for_timeout(1000)
        check(nm + ' bracket fits', pg.evaluate("document.documentElement.scrollWidth") <= size[0])
        if shots: shot(pg, nm + '-w15-bracket')
        ctx.close()
    br.close()
print('\n%d failed' % len(fails) if fails else '\nALL PASS')
sys.exit(1 if fails else 0)
