"""Deploy this checkout on the owner's existing Ubuntu VPS, without logging keys."""
import base64
import getpass
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path('/opt/yasakat')
CODE = ROOT / 'code'
CONFIG = ROOT / 'runtime.json'
PYTHON = ROOT / '.venv/bin/python'
UNIT = Path('/etc/systemd/system/yasakat.service')
HOST = 'yasakat.187.54.0.154.sslip.io'
URL = 'https://' + HOST
KEYS = {'APP_URL', 'BOT_TOKEN', 'SUPABASE_URL', 'SUPABASE_SECRET_KEY', 'WEBHOOK_SECRET'}


def run(*args, quiet=False):
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        if not quiet:
            print(result.stdout[-1600:])
        raise RuntimeError('Command failed: ' + args[0])
    return result.stdout


def private_json(path, data):
    temporary = path.with_suffix(path.suffix + '.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as file:
        json.dump(data, file, ensure_ascii=False)
    temporary.replace(path)
    path.chmod(0o600)


def config():
    data = json.loads(CONFIG.read_text())
    if not KEYS.issubset(data) or not all(isinstance(data[k], str) and data[k] for k in KEYS):
        raise ValueError('Missing booking configuration fields')
    return data


def request(url, headers=None, data=None):
    payload = json.dumps(data).encode() if data is not None else None
    request_headers = dict(headers or {})
    if payload is not None:
        request_headers['Content-Type'] = 'application/json'
    with urllib.request.urlopen(urllib.request.Request(url, data=payload, headers=request_headers), timeout=25) as response:
        return json.load(response)


def telegram(data, method, body=None):
    result = request('https://api.telegram.org/bot' + data['BOT_TOKEN'] + '/' + method, data=body or {})
    if not result.get('ok'):
        raise RuntimeError('Telegram did not accept ' + method)
    return result['result']


def counts(data):
    result = {}
    for table in ['nail_services', 'nail_bookings', 'nail_settings', 'nail_admins']:
        req = urllib.request.Request(data['SUPABASE_URL'].rstrip('/') + '/rest/v1/' + table + '?select=id', method='HEAD', headers={'apikey': data['SUPABASE_SECRET_KEY'], 'Authorization': 'Bearer ' + data['SUPABASE_SECRET_KEY'], 'Prefer': 'count=exact'})
        if table == 'nail_admins':
            req.full_url = req.full_url.replace('select=id', 'select=telegram_id')
        with urllib.request.urlopen(req, timeout=20) as response:
            result[table] = response.headers.get('Content-Range', '').split('/')[-1]
    return result


def inspect():
    result = {'config_present': CONFIG.exists(), 'python_present': PYTHON.exists(), 'checkout': run('git', '-C', str(CODE), 'rev-parse', 'HEAD').strip()}
    for binary in ['nginx', 'caddy', 'certbot']:
        result[binary] = shutil.which(binary)
    proxy = Path('/etc/caddy/Caddyfile')
    if proxy.exists():
        result['caddy_hosts'] = re.findall(r'^([a-zA-Z0-9.*:-]+)\s*\{', proxy.read_text(), re.M)
    sites = Path('/etc/nginx/sites-enabled')
    if sites.exists():
        result['nginx_hosts'] = {p.name: re.findall(r'\bserver_name\s+([^;]+);', p.read_text()) for p in sites.iterdir() if p.is_file()}
    if CONFIG.exists():
        try:
            result['configuration_valid'] = bool(config())
        except (ValueError, OSError):
            result['configuration_valid'] = False
    print(json.dumps(result, ensure_ascii=False))


def import_config():
    # Hex is case insensitive and survives imperfect VNC keyboard mappings.
    raw = getpass.getpass('Paste booking configuration as hex, then Enter: ')
    print('PRIVATE_INPUT_CHECK', {'length': len(raw), 'non_hex_count': sum(c not in '0123456789abcdefABCDEF' for c in raw)})
    data = json.loads(bytes.fromhex(raw).decode())
    if not KEYS.issubset(data) or not all(isinstance(data[k], str) and data[k] for k in KEYS):
        raise ValueError('Incomplete booking configuration')
    if CONFIG.exists():
        backup = ROOT / ('runtime.before-import-' + str(time.time_ns()) + '.json')
        shutil.copyfile(CONFIG, backup)
        backup.chmod(0o600)
    private_json(CONFIG, data)
    print('BOOKING_CONFIGURATION_SAVED')



def import_parts():
    import hashlib
    parts = []
    while True:
        raw = getpass.getpass('Private configuration part ' + str(len(parts) + 1) + ' (dot to finish): ').strip()
        if raw == '.':
            break
        if not raw:
            continue
        if len(raw) > 120 or len(raw) % 2 or any(c not in '0123456789abcdefABCDEF' for c in raw):
            print('PART_REJECTED', len(raw))
            continue
        parts.append(raw)
        print('PART_ACCEPTED', len(parts), len(raw))
    payload = bytes.fromhex(''.join(parts))
    data = json.loads(payload.decode())
    if not KEYS.issubset(data) or not all(isinstance(data[k], str) and data[k] for k in KEYS):
        raise ValueError('Incomplete booking configuration')
    if CONFIG.exists():
        backup = ROOT / ('runtime.before-import-' + str(time.time_ns()) + '.json')
        shutil.copyfile(CONFIG, backup)
        backup.chmod(0o600)
    private_json(CONFIG, data)
    print('BOOKING_CONFIGURATION_SAVED', hashlib.sha256(payload).hexdigest())


def wait_health(public=False, configured=False):
    endpoint = (URL if public else 'http://127.0.0.1:19083') + '/health'
    for _ in range(24):
        try:
            health = request(endpoint)
            if health.get('ok') and (not configured or health.get('telegram', {}).get('webhook_state') == 'configured'):
                return health
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError('Booking health check failed')


def write_unit(lifespan):
    UNIT.write_text('[Unit]\nDescription=Yasa Kat booking bot\nAfter=network-online.target\nWants=network-online.target\n\n[Service]\nUser=yasakat\nGroup=yasakat\nWorkingDirectory=/opt/yasakat/code\nExecStart=/opt/yasakat/.venv/bin/python /opt/yasakat/runner.py\nEnvironment=PYTHONUNBUFFERED=1\nEnvironment=YASA_LIFESPAN=' + lifespan + '\nRestart=on-failure\nRestartSec=5\nUMask=0077\nNoNewPrivileges=true\nPrivateTmp=true\nProtectHome=true\nProtectSystem=strict\nReadWritePaths=/opt/yasakat\n\n[Install]\nWantedBy=multi-user.target\n')
    run('systemctl', 'daemon-reload')


def stage():
    data = config()
    identity = telegram(data, 'getMe')
    if identity.get('username', '').lower() != 'yasakatnails_bot':
        raise RuntimeError('The configured token belongs to another bot')
    before = counts(data)
    private_json(ROOT / 'before-deploy.json', {'counts': before, 'webhook': telegram(data, 'getWebhookInfo'), 'previous_url': data['APP_URL']})
    print('EXISTING_DATABASE', json.dumps(before))
    data['APP_URL'] = URL
    private_json(CONFIG, data)
    if not PYTHON.exists():
        run('python3', '-m', 'venv', str(ROOT / '.venv'))
    run(str(PYTHON), '-m', 'pip', 'install', '-q', '-r', str(CODE / 'requirements.txt'))
    run(str(PYTHON), '-m', 'compileall', '-q', str(CODE))
    try:
        account = pwd.getpwnam('yasakat')
    except KeyError:
        run('useradd', '--system', '--home-dir', str(ROOT), '--shell', '/usr/sbin/nologin', 'yasakat')
        account = pwd.getpwnam('yasakat')
    os.chown(CONFIG, account.pw_uid, account.pw_gid)
    runner = ROOT / 'runner.py'
    runner.write_text("import json,os\nfrom pathlib import Path\nvalues=json.loads(Path('/opt/yasakat/runtime.json').read_text())\nos.environ.update(values)\nos.chdir('/opt/yasakat/code')\nos.execv('/opt/yasakat/.venv/bin/python',['python','-m','uvicorn','app:app','--host','127.0.0.1','--port','19083','--lifespan',os.environ.get('YASA_LIFESPAN','off')])\n")
    runner.chmod(0o644)
    write_unit('off')
    run('systemctl', 'start', 'yasakat')
    health = wait_health()
    catalog = request('http://127.0.0.1:19083/api/config')
    if not catalog.get('services'):
        raise RuntimeError('No existing services loaded')
    photos = request('http://127.0.0.1:19083/api/work-photos')
    print('STAGED', json.dumps({'health': health, 'services': len(catalog['services']), 'photos': len(photos.get('photos', []))}))


def proxy():
    caddy = Path('/etc/caddy/Caddyfile')
    if shutil.which('caddy') and caddy.exists():
        original = caddy.read_text()
        if HOST not in original:
            backup = caddy.with_name('Caddyfile.before-yasakat-' + str(time.time_ns()))
            shutil.copyfile(caddy, backup)
            backup.chmod(0o600)
            caddy.write_text(original.rstrip() + '\n\n' + HOST + ' {\n    encode gzip\n    reverse_proxy 127.0.0.1:19083\n}\n')
            try:
                run('caddy', 'validate', '--config', str(caddy), quiet=True)
                run('systemctl', 'reload', 'caddy')
            except Exception:
                caddy.write_text(original)
                raise
        print('HTTPS_PROXY_CONFIGURED', HOST)
        return
    if not shutil.which('nginx'):
        raise RuntimeError('No supported existing HTTPS proxy')
    if not shutil.which('certbot'):
        run('apt-get', 'update', '-qq')
        run('apt-get', 'install', '-y', '-qq', 'certbot')
    path = Path('/etc/nginx/sites-available/yasakat')
    enabled = Path('/etc/nginx/sites-enabled/yasakat')
    if path.exists():
        shutil.copyfile(path, path.with_name('yasakat.before-' + str(time.time_ns())))
    webroot = Path('/var/lib/letsencrypt')
    (webroot / '.well-known/acme-challenge').mkdir(parents=True, exist_ok=True)
    http = 'server {\n    listen 80;\n    server_name ' + HOST + ';\n    location /.well-known/acme-challenge/ { root /var/lib/letsencrypt; }\n    location / { proxy_pass http://127.0.0.1:19083; proxy_set_header Host $host; }\n}\n'
    path.write_text(http)
    if not enabled.exists():
        enabled.symlink_to(path)
    run('nginx', '-t')
    run('systemctl', 'reload', 'nginx')
    run('certbot', 'certonly', '--webroot', '-w', str(webroot), '-d', HOST, '--non-interactive', '--agree-tos', '--register-unsafely-without-email', quiet=True)
    tls = 'server {\n    listen 443 ssl;\n    server_name ' + HOST + ';\n    ssl_certificate /etc/letsencrypt/live/' + HOST + '/fullchain.pem;\n    ssl_certificate_key /etc/letsencrypt/live/' + HOST + '/privkey.pem;\n    client_max_body_size 12m;\n    location / {\n        proxy_pass http://127.0.0.1:19083;\n        proxy_set_header Host $host;\n        proxy_set_header X-Forwarded-Proto $scheme;\n        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n        proxy_read_timeout 45s;\n    }\n}\n'
    path.write_text(http.replace('proxy_pass http://127.0.0.1:19083; proxy_set_header Host $host;', 'return 301 https://$host$request_uri;') + '\n' + tls)
    run('nginx', '-t')
    run('systemctl', 'reload', 'nginx')
    print('HTTPS_PROXY_CONFIGURED', HOST)


def finish():
    wait_health(public=True)
    data = config()
    write_unit('on')
    run('systemctl', 'restart', 'yasakat')
    health = wait_health(configured=True)
    telegram(data, 'setChatMenuButton', {'menu_button': {'type': 'web_app', 'text': 'Записаться', 'web_app': {'url': URL}}})
    run('systemctl', 'enable', 'yasakat')
    after = counts(data)
    before = json.loads((ROOT / 'before-deploy.json').read_text())['counts']
    if after != before:
        print('DATABASE_COUNTS_CHANGED', json.dumps({'before': before, 'after': after}))
    info = telegram(data, 'getWebhookInfo')
    print('DEPLOYED', json.dumps({'url': URL, 'health': health, 'webhook': info.get('url'), 'counts': after, 'database_counts_preserved': after == before}, ensure_ascii=False))


if __name__ == '__main__':
    if Path(__file__).resolve().parent != CODE or os.geteuid() != 0:
        raise SystemExit('Run this helper from /opt/yasakat/code as root')
    actions = {'inspect': inspect, 'import': import_config, 'parts': import_parts, 'stage': stage, 'proxy': proxy, 'finish': finish}
    try:
        actions[sys.argv[1]]()
    except Exception as error:
        # Exception URLs can contain a Telegram token. Never print exception text.
        print('DEPLOY_STEP_FAILED', type(error).__name__)
        raise SystemExit(1)
