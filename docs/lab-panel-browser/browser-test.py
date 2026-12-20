from pathlib import Path
from urllib.parse import urlsplit
import os, re, subprocess, tempfile
import sys
from playwright.sync_api import sync_playwright, expect
p = Path(sys.argv[1])
password = (p / 'fixture-password.txt').read_text()
origins = {('https', 'localhost', 18502), ('https', 'localhost', 18443), ('wss', 'localhost', 18502)}
panel = 'https://localhost:18502'
subprocess.run([sys.executable, str(p/'probe-restored-identity.py'),str(p)],check=True)
phase = 'launch'
try:
    with tempfile.TemporaryDirectory(prefix='super-ticket-nss-') as home, sync_playwright() as pw:
        cert = p / 'cert.pem'
        db = Path(home) / '.local/share/pki/nssdb'
        db.mkdir(parents=True, mode=0o700)
        env = {'HOME':home,'PATH':os.defpath}
        subprocess.run([os.environ.get('ST_CERTUTIL','certutil'),'-N','--empty-password','-d','sql:'+str(db)],check=True,env=env,capture_output=True)
        subprocess.run([os.environ.get('ST_CERTUTIL','certutil'),'-A','-d','sql:'+str(db),'-n','SuperTicket local TLS leaf',
                        '-t','P,,','-i',str(cert)],check=True,env=env,capture_output=True)
        browser = pw.chromium.launch(executable_path=os.environ['ST_CHROMIUM'], headless=True,
            chromium_sandbox=True, env=env, args=['--no-proxy-server', '--disable-background-networking'])
        for account, expected in [('lead-a', 2), ('lead-b', 3), ('agent-a', None)]:
            phase = account + ':anonymous'
            context = browser.new_context(service_workers='block')
            def local_only(route):
                u = urlsplit(route.request.url)
                if (u.scheme, u.hostname, u.port) in origins:
                    route.continue_()
                else:
                    route.abort()
            context.route('**/*', local_only)
            page = context.new_page()
            page.goto(panel, wait_until='domcontentloaded', timeout=25000)
            entry = page.get_by_role('button', name='Sign in to staging', exact=True)
            expect(entry).to_be_visible(timeout=20000)
            expect(page.get_by_text('Tickets created', exact=True)).to_have_count(0)
            phase = account + ':login'
            entry.click()
            expect(page).to_have_url(re.compile(r'^https://localhost:18443/realms/support-staging/'), timeout=25000)
            page.locator('#username').fill(account)
            page.locator('#password').fill(password)
            page.locator('#kc-login').click()
            expect(page).to_have_url(re.compile(r'^https://localhost:18502(?:/|$)'), timeout=30000)
            phase = account + ':aggregate'
            page.get_by_role('button', name='Load aggregate counts', exact=True).click(timeout=20000)
            if expected is None:
                expect(page.get_by_text('Staging data is unavailable. No demo data is substituted.', exact=True)).to_be_visible(timeout=20000)
                expect(page.get_by_text('Tickets created', exact=True)).to_have_count(0)
            else:
                expect(page.get_by_test_id('stMetricValue')).to_have_text(str(expected), timeout=20000)
            phase = account + ':logout'
            page.get_by_role('button', name='Sign out', exact=True).click(timeout=15000)
            expect(entry).to_be_visible(timeout=25000)
            page.reload(wait_until='domcontentloaded', timeout=20000)
            expect(entry).to_be_visible(timeout=20000)
            expect(page.get_by_text('Tickets created', exact=True)).to_have_count(0)
            context.close()
            print('SUPPORT_FULL_BROWSER_' + account.upper().replace('-', '_') + '=PASS', flush=True)
        browser.close()
except Exception as exc:
    print(f'SUPPORT_FULL_BROWSER_FAILED={phase}:{type(exc).__name__}', file=sys.stderr, flush=True)
    raise SystemExit(51) from None
