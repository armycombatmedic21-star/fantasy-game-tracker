"""v1.43.0 game weather tests (~1-2 min): icons in the kickoff pills, colors/icons by rule, tap -> slide-up (fits on one screen,
Done closes), during-game icons (still, not tappable), none after the game, Washington (WSH) alias, neutral site, retractable
roof, forecast failure -> gray, one request per refresh + the 15-minute refresh. Fake Week 15 Sunday (Dec 20, 2026), fake Open-Meteo.
Run: python3 tests/wx_tests.py [--shots]"""
import os, sys, json, datetime, time
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'post_tests.py')).read().split('\nwith sync_playwright() as pw:')[0].replace('PORT = 8771', 'PORT = 8772')
exec(_src)   # post_tests setup: fake league, routes, check()
SHOTS_WX = '/home/claude/fgt-tests/wx-shots'; os.makedirs(SHOTS_WX, exist_ok=True)
byname = {r['n']: r for r in PROJ['players']}
DAL_S = [('QB', 'Joe Burrow'), ('RB', 'Rhamondre Stevenson'), ('WR', "Ja'Marr Chase"), ('WR', 'Matthew Golden'), ('WR', 'Carnell Tate'),
         ('TE', 'T.J. Hockenson'), ('K', 'Will Reichard'), ('DST', 'KC D/ST')]
DAL_B = [('QB', 'Geno Smith'), ('RB', 'Breece Hall'), ('RB', 'Ollie Gordon II'), ('RB', 'Woody Marks'), ('WR', 'Luther Burden III'), ('TE', 'Harold Fannin Jr.'), ('TE', 'Dalton Kincaid')]
ROS[11] = [(s, byname[n]) for s, n in DAL_S + DAL_B]
UTC = datetime.timezone.utc
def ms(y, mo, d, h, mi): return int(datetime.datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp() * 1000)
K1, K4, KN = ms(2026, 12, 20, 18, 0), ms(2026, 12, 20, 21, 25), ms(2026, 12, 21, 1, 20)   # 1:00, 4:25, 8:20 PM ET
# away, home(CBS code), kick, hours from kickoff hour: (wind, gust, precip %, WMO code, snow in, temp, feels, is_day)
SLATE = [
  ('KC', 'CIN', K1, [(11, 20, 65, 61, 0, 41, 34, 1), (12, 22, 75, 63, 0, 41, 34, 1), (13, 24, 70, 61, 0, 40, 33, 1), (12, 21, 55, 61, 0, 39, 32, 1)]),   # rain -> orange
  ('TEN', 'DET', K1, []),                                                                                                                  # dome
  ('DEN', 'NYJ', K1, [(6, 12, 5, 0, 0, 36, 30, 1)] * 4),                                                                                  # sun -> green
  ('CHI', 'MIA', K1, [(10, 24, 80, 95, 0, 78, 82, 1), (11, 26, 70, 95, 0, 77, 81, 1), (9, 20, 55, 61, 0, 76, 79, 1), (8, 16, 40, 61, 0, 76, 78, 1)]),  # storms -> orange
  ('HOU', 'WAS', K1, [(21, 30, 10, 3, 0, 40, 35, 1)] * 4),                                                                                # wind 21 -> red (WSH alias)
  ('ATL', 'CLE', K4, [(16, 28, 85, 73, .4, 27, 16, 1), (17, 29, 90, 73, .5, 26, 15, 0), (16, 27, 85, 73, .4, 26, 15, 0), (15, 25, 70, 71, .3, 25, 14, 0)]),  # steady snow -> red
  ('MIN', 'NE', K4, [(17, 29, 10, 3, 0, 33, 23, 1)] * 4),                                                                                 # wind 17 -> orange
  ('BUF', 'GB', KN, [(26, 41, 25, 71, .1, 19, 2, 0), (27, 43, 30, 71, .1, 18, 0, 0), (28, 42, 30, 71, .1, 17, -1, 0), (25, 38, 20, 3, 0, 17, -2, 0)]),  # 25+ wind -> pulsing red
]
LAT = {'CIN': 39.0954, 'NYJ': 40.8135, 'MIA': 25.958, 'WAS': 38.9078, 'CLE': 41.5061, 'NE': 42.0909, 'GB': 44.5013, 'NYG': 40.8135}
TEAMS = {}
for a, h, k, _ in SLATE: TEAMS[a] = (h, 0, k); TEAMS[h] = (a, 1, k)
used = {n for _, n in DAL_S + DAL_B}
def ne_pick(pos):
    c = [r for r in sorted(PROJ['players'], key=lambda r: -r['m']) if r['p'] == pos and r['t'] in TEAMS and r['n'] not in used]
    used.add(c[0]['n']); return c[0]
ROS[5] = [('QB', ne_pick('QB')), ('RB', ne_pick('RB')), ('WR', ne_pick('WR')), ('WR', ne_pick('WR')), ('RB', ne_pick('RB')), ('TE', ne_pick('TE')), ('K', ne_pick('K')), ('DST', ne_pick('DST')), ('QB', ne_pick('QB')), ('WR', ne_pick('WR'))]
WXS = {'now': 0, 'reqs': [], 'fail': False, 'espn': []}
base_live = live
def live(w, period=None):   # noqa: F811
    d = base_live(w, period)
    if w != 15: return d
    now = WXS['now']
    for t in d['live_scoring']['teams']:
        for p in t['players']:
            if t['id'] == '11': p['status'] = 'Active' if p['fullname'] in {n for _, n in DAL_S} else 'Reserve'
            nfl = p['pro_team']
            if nfl not in TEAMS: continue
            opp, home, k = TEAMS[nfl]
            st = 'S' if now < k else ('P' if now < k + 3.3 * 3600e3 else 'F')
            p['game_info'] = dict(p['game_info'], game_status=st, game_start_timestamp=str(k // 1000), opponent=opp, home_game=home,
                                  quarter='3' if st == 'P' else '4' if st == 'F' else '1', time_remaining='8:14' if st == 'P' else '0:00' if st == 'F' else '15:00',
                                  away_score='10', home_score='13')
            p['stats_period'] = '40 RuYd' if st != 'S' and p['position'] == 'RB' else ''
    return d
def meteo(u):
    from urllib.parse import urlparse, parse_qs
    q = parse_qs(urlparse(u).query); lats = [float(x) for x in q['latitude'][0].split(',')]
    s0 = int(datetime.datetime.strptime(q['start_hour'][0], '%Y-%m-%dT%H:%M').replace(tzinfo=UTC).timestamp()); s1 = int(datetime.datetime.strptime(q['end_hour'][0], '%Y-%m-%dT%H:%M').replace(tzinfo=UTC).timestamp())
    out = []
    for la in lats:
        home = [h for h, v in LAT.items() if abs(v - la) < .001][0]
        g = [x for x in SLATE if x[1] == home or (home == 'NYG' and x[1] == 'NYJ')][0]
        k0 = g[2] // 1000 - (g[2] // 1000) % 3600
        H = {k0 + i * 3600: v for i, v in enumerate(g[3])}
        ts = list(range(s0, s1 + 1, 3600)); rows = [H.get(t, (5, 9, 0, 1, 0, 40, 36, 1)) for t in ts]
        out.append({'latitude': la, 'hourly_units': {'snowfall': 'inch', 'wind_speed_10m': 'mp/h'}, 'hourly': {'time': ts,
            'wind_speed_10m': [r[0] for r in rows], 'wind_gusts_10m': [r[1] for r in rows], 'precipitation_probability': [r[2] for r in rows], 'weather_code': [r[3] for r in rows],
            'snowfall': [r[4] for r in rows], 'temperature_2m': [r[5] for r in rows], 'apparent_temperature': [r[6] for r in rows], 'is_day': [r[7] for r in rows]}})
    return out[0] if len(out) == 1 else out
def route_wx(r):
    u = r.request.url
    if 'api.open-meteo.com' in u:
        WXS['reqs'].append(u)
        if WXS['fail']: return r.fulfill(status=500, body='down')
        return r.fulfill(json=meteo(u), headers={'Access-Control-Allow-Origin': '*'})
    if '/scoreboard' in u and WXS['espn']: return r.fulfill(json={"week": {"number": 15}, "season": {"type": 2}, "events": WXS['espn']})
    return route(r)
def espn_neutral():   # ATL @ CLE moved to a neutral site (ESPN says so)
    return [{"id": "901", "date": datetime.datetime.fromtimestamp(K4 / 1000, UTC).strftime('%Y-%m-%dT%H:%MZ'), "status": {"type": {"state": "pre", "completed": False, "name": "STATUS_SCHEDULED", "shortDetail": ""}, "displayClock": "0:00", "period": 0},
             "competitions": [{"neutralSite": True, "venue": {"fullName": "Wembley Stadium"}, "competitors": [{"homeAway": "home", "team": {"abbreviation": "CLE", "id": "5"}, "score": "0"}, {"homeAway": "away", "team": {"abbreviation": "ATL", "id": "1"}, "score": "0"}]}]}]
IOS_UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1'
AND_UA = 'Mozilla/5.0 (Linux; Android 13; SM-G988U) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36'
shots = '--shots' in sys.argv
from playwright.sync_api import sync_playwright
PILLS = """[...document.querySelectorAll('#mrows [data-wx]')].map(e => { const i = e.querySelector('.wxi'), s = i && i.querySelector('svg');
  return [e.closest('.pside').querySelector('.pnm').textContent.replace(/[A-Z]{2,3}$/, '').trim(), e.dataset.wx, (i.className.match(/lv-(\\w)/) || [])[1], s && s.dataset.ic, e.className.includes(' lv-') ? 'tint' : '', i.classList.contains('an') ? 'an' : ''].join('|'); })"""
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    def open_wx(now, gsm=False, fail=False, espn=None):
        WXS['now'] = now; WXS['reqs'] = []; WXS['fail'] = fail; WXS['espn'] = espn or []
        state['W'] = 15; state['period'] = 15
        size = (412, 915) if gsm else (393, 852)
        ctx = br.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, user_agent=AND_UA if gsm else IOS_UA, timezone_id='America/New_York', locale='en-US')
        ctx.route('**/*', route_wx)
        ctx.add_init_script(INIT + ("localStorage.setItem('fgt-gsm', JSON.stringify('ek7n5ti1hb'));" if gsm else ''))
        ctx.clock.install(time=datetime.datetime.fromtimestamp(now / 1000, UTC))
        state['clock'] = now; state['clock0'] = time.time()
        pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(f'http://127.0.0.1:{PORT}/index.html'); pg.wait_for_timeout(3500)
        pg.click('.tabbtn[data-tab="match"]'); pg.wait_for_timeout(2500)
        return ctx, pg, errs
    PRE, LIVE, SNF = ms(2026, 12, 20, 16, 5), ms(2026, 12, 20, 19, 35), ms(2026, 12, 21, 0, 45)

    # ===== before kickoff (iPhone) =====
    ctx, pg, errs = open_wx(PRE)
    check('wx no JS errors', not errs, errs)
    check('wx one Open-Meteo request on open', len(WXS['reqs']) == 1, len(WXS['reqs']))
    u = WXS['reqs'][0] if WXS['reqs'] else ''
    check('wx request asks only open-air stadiums (no DET dome), mph/F/inch, hourly', 'latitude=' in u and '42.34' not in u and 'wind_speed_unit=mph' in u and 'temperature_unit=fahrenheit' in u and 'start_hour=' in u, u[:300])
    P = pg.evaluate(PILLS); D = {x.split('|')[0]: x.split('|')[1:] for x in P}
    check('wx every player has a tappable pill (8+8 starters, 7+2 bench)', len(P) == 25, len(P))
    check('wx Burrow (KC @ CIN): orange rain, tinted, animated', D.get('J. Burrow') == ['CIN', 'o', 'rain', 'tint', 'an'], D.get('J. Burrow'))
    check('wx Tate (TEN @ DET): green dome, still', D.get('C. Tate') == ['DET', 'g', 'dome', '', ''], D.get('C. Tate'))
    check('wx Golden (BUF @ GB): pulsing red wind', D.get('M. Golden') == ['GB', 'x', 'wind', 'tint', 'an'], D.get('M. Golden'))
    check('wx Fannin (ATL @ CLE): red snow', D.get('H. Fannin Jr.') == ['CLE', 'r', 'snow', 'tint', 'an'], D.get('H. Fannin Jr.'))
    check('wx Hockenson (MIN @ NE): orange wind', D.get('T. Hockenson') == ['NE', 'o', 'wind', 'tint', 'an'], D.get('T. Hockenson'))
    check('wx Geno (DEN @ NYJ): green sun, still', D.get('G. Smith') == ['NYJ', 'g', 'sun', '', ''], D.get('G. Smith'))
    check('wx Marks (HOU @ WAS): Washington alias WSH works -> red wind', D.get('W. Marks') == ['WSH', 'r', 'wind', 'tint', 'an'], D.get('W. Marks'))
    check('wx Burden (CHI @ MIA): orange storm', D.get('L. Burden III') == ['MIA', 'o', 'storm', 'tint', 'an'], D.get('L. Burden III'))
    check('wx sun is yellow', pg.evaluate("(() => { const s = document.querySelector('#mrows svg[data-ic=sun]'); return s ? getComputedStyle(s).color : 'none'; })()") == 'rgb(255, 207, 51)')
    # tap -> slide-up, row stays closed
    pg.click('#mrows [data-wx="GB"]'); pg.wait_for_timeout(600)
    sh = pg.inner_text('#wxOverlay .sheet')
    check('wx tap opens the slide-up, not the row', pg.evaluate("document.getElementById('wxOverlay').classList.contains('show') && !document.querySelector('#view .detail')"))
    check('wx GB sheet: severe wind, 28 mph, gusts 43, 4 hours, Golden + Kincaid, source', 'Severe wind' in sh and '28' in sh and 'Gusts 43' in sh and 'KICKOFF TO FINAL' in sh and 'M. Golden' in sh and 'D. Kincaid' in sh and 'Open-Meteo' in sh and 'Lambeau Field' in sh, sh)
    fit = pg.evaluate("(() => { const s = document.querySelector('#wxOverlay .sheet'); return [s.scrollHeight, s.clientHeight]; })()")
    check('wx sheet fits on one screen (iPhone)', fit[0] <= fit[1] + 1, fit)
    if shots: pg.screenshot(path=SHOTS_WX + '/pre-gb-sheet.png')
    pg.click('#wxOverlay [data-close]'); pg.wait_for_timeout(500)
    check('wx Done closes it', not pg.evaluate("document.getElementById('wxOverlay').classList.contains('show')"))
    pg.click('#mrows [data-wx="DET"]'); pg.wait_for_timeout(500)
    check('wx dome sheet: Indoors, no tiles', 'Indoors' in pg.inner_text('#wxOverlay .sheet') and not pg.query_selector('#wxOverlay .wxtl'))
    pg.evaluate("document.getElementById('wxOverlay').click()"); pg.wait_for_timeout(500)
    check('wx tapping outside closes it', not pg.evaluate("document.getElementById('wxOverlay').classList.contains('show')"))
    r0 = pg.query_selector('#mrows [data-row]'); r0.click(position={'x': 190, 'y': 20}); pg.wait_for_timeout(500)
    check('wx tapping the row (not the pill) still opens his stats', pg.evaluate("!!document.querySelector('#view .detail')"))
    if shots: pg.screenshot(path=SHOTS_WX + '/pre-iphone.png', full_page=True)
    n0 = len(WXS['reqs']); pg.wait_for_timeout(5000)
    check('wx no extra requests while fresh', len(WXS['reqs']) == n0, len(WXS['reqs']))
    pg.clock.run_for(16 * 60 * 1000); pg.wait_for_timeout(2500)
    check('wx refreshes after 15 min', len(WXS['reqs']) == n0 + 1, len(WXS['reqs']))
    ctx.close()

    # ===== Grandpa Safe Mode (S20, 412) =====
    ctx, pg, errs = open_wx(PRE, gsm=True)
    check('wx gsm no JS errors', not errs, errs)
    h = pg.evaluate("document.querySelector('#mrows [data-wx]').getBoundingClientRect().height")
    check('wx gsm pill is 24 px tall', abs(h - 24) < .6, h)
    pg.click('#mrows [data-wx="CLE"]'); pg.wait_for_timeout(600)
    fit = pg.evaluate("(() => { const s = document.querySelector('#wxOverlay .sheet'); return [s.scrollHeight, s.clientHeight]; })()")
    check('wx gsm sheet fits on one screen', fit[0] <= fit[1] + 1, fit)
    bh = pg.evaluate("document.querySelector('#wxOverlay .backbtn').getBoundingClientRect().height")
    check('wx gsm Done button is big (50 px)', abs(bh - 50) < .6, bh)
    check('wx gsm CLE sheet: steady snow', 'Steady snow' in pg.inner_text('#wxOverlay .sheet'))
    if shots: pg.screenshot(path=SHOTS_WX + '/gsm-cle-sheet.png')
    ctx.close()

    # ===== during the 1 PM games =====
    ctx, pg, errs = open_wx(LIVE)
    check('wx live no JS errors', not errs, errs)
    P = pg.evaluate(PILLS); live_icons = pg.evaluate("document.querySelectorAll('#mrows .wxs').length")
    check('wx live: only 4:25 / 8:20 players still tappable', all(x.split('|')[1] in ('CLE', 'NE', 'GB') for x in P) and len(P) == 8, P)
    check('wx live: 1 PM players show the still, info-only icon', live_icons >= 12 and pg.evaluate("[...document.querySelectorAll('#mrows .wxs .wxi')].every(i => !i.classList.contains('an')) && getComputedStyle(document.querySelector('#mrows .wxs')).pointerEvents === 'none'"), live_icons)
    if shots: pg.screenshot(path=SHOTS_WX + '/live-iphone.png', full_page=True)
    ctx.close()

    # ===== only SNF left =====
    ctx, pg, errs = open_wx(SNF)
    check('wx snf: finished games have no icon, BUF @ GB still tappable', pg.evaluate("document.querySelectorAll('#mrows .wxs').length") == 0 and [x.split('|')[1] for x in pg.evaluate(PILLS)] == ['GB', 'GB'], pg.evaluate(PILLS))
    ctx.close()

    # ===== weather service down, neutral site =====
    ctx, pg, errs = open_wx(PRE, fail=True, espn=espn_neutral())
    check('wx fail no JS errors', not errs, errs)
    P = pg.evaluate(PILLS); D = {x.split('|')[0]: x.split('|')[1:] for x in P}
    check('wx fail: outdoor games gray, dome still green', D.get('J. Burrow', [0, 0])[1] == 'n' and D.get('C. Tate', [0, 0])[1] == 'g', [D.get('J. Burrow'), D.get('C. Tate')])
    pg.click('#mrows [data-wx="CIN"]'); pg.wait_for_timeout(500)
    check('wx fail sheet: Forecast unavailable', 'Forecast unavailable' in pg.inner_text('#wxOverlay .sheet'))
    pg.click('#wxOverlay [data-close]'); pg.wait_for_timeout(400)
    check('wx neutral site: gray, "No forecast for this stadium"', D.get('H. Fannin Jr.', [0, 0])[1] == 'n' and (pg.click('#mrows [data-wx="CLE"]') or True) and 'No forecast for this stadium' in (pg.wait_for_timeout(400) or pg.inner_text('#wxOverlay .sheet')), D.get('H. Fannin Jr.'))
    n0 = len(WXS['reqs']); pg.wait_for_timeout(4000)
    check('wx fail: no hammering (waits ~2 min before retrying)', len(WXS['reqs']) == n0, len(WXS['reqs']))
    ctx.close()
    br.close()
print('\n%d FAIL' % len(fails) if fails else '\nALL PASS')
sys.exit(1 if fails else 0)
