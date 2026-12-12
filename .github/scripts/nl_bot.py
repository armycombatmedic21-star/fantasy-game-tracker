# Newsletter bot (Dec 12, 2026). Started by the fgt-cron Cloudflare Worker at 8:31 AM ET (not Wednesdays).
# Opens the live app in a hidden browser so the edition that's due gets built and published even if no phone has the
# app open. The app publishes it the normal way (nlTick); this only waits and reports. No team is picked, so the bot
# never shows as "online" or counts as a visit. Exit 0 = the due edition is out (or none is due); 1 = it didn't publish.
import sys, time
from playwright.sync_api import sync_playwright

URL = 'https://armycombatmedic21-star.github.io/fantasy-game-tracker/?nlbot=' + str(int(time.time()))
STATE = """() => { const F = window.__fgt; if(!F || !F.NL || !F.nlSlot) return null;
  const sl = F.nlSlot(Date.now()), NL = F.NL;
  return { slot: sl && sl.id, due: !!sl && Date.now() - sl.t < 3 * 3600000, out: !!sl && NL.ids.indexOf(sl.id) >= 0,
           why: NL.why || '', err: NL.err || '', n: NL.ids.length }; }"""

def main():
    with sync_playwright() as p:
        try: b = p.chromium.launch(channel='chrome')      # the runner's own Chrome (no download)
        except Exception: b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 393, 'height': 852})
        pg.on('pageerror', lambda e: print('page error:', e))
        pg.goto(URL, wait_until='load', timeout=60000)
        t0, last = time.time(), None
        while time.time() - t0 < 480:
            pg.wait_for_timeout(5000)
            s = pg.evaluate(STATE)
            if s != last: print(round(time.time() - t0), 's', s, flush=True); last = s
            if not s: continue
            if s['slot'] and s['out']: print('Edition is out:', s['slot']); return 0
            if s['n'] and not s['due']: print('No edition due right now.'); return 0
        print('Timed out: the edition did not publish.'); return 1

sys.exit(main())
