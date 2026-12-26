"""Отправка текста релиза из stdin без передачи токена в аргументах процесса."""

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode


def settings():
    root = Path(__file__).resolve().parent.parent
    path = root / '.env.prod'
    if not path.exists():
        path = root / '.env'
    values = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        key, _, value = line.partition('=')
        if key.strip() in ('TELEGRAM_TOKEN', 'TELEGRAM_CHAT_ID'):
            values[key.strip()] = value.strip().strip('"\'')
    return values.get('TELEGRAM_TOKEN'), values.get('TELEGRAM_CHAT_ID')


def send(text):
    token, chat_id = settings()
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+', token or '') or not chat_id:
        raise ValueError('Проверьте TELEGRAM_TOKEN и TELEGRAM_CHAT_ID.')
    text = text.strip()
    if len(text) > 4096:
        text = text[:4095] + '…'
    payload = urlencode({
        'chat_id': chat_id,
        'text': text,
        'link_preview_options': '{"is_disabled":true}',
    })
    # curl использует системные сертификаты. URL с ключом передаём через stdin.
    config = f'url = "https://api.telegram.org/bot{token}/sendMessage"\ndata = "{payload}"\n'
    result = subprocess.run(
        ['curl', '-q', '--silent', '--max-time', '10', '--config', '-'],
        input=config.encode(), capture_output=True,
    )
    if result.returncode:
        print(f'Ошибка соединения с Telegram, код curl {result.returncode}.', file=sys.stderr)
        return False
    response = json.loads(result.stdout)
    if not response.get('ok'):
        print(f"Telegram отклонил сообщение, код {response.get('error_code')}.", file=sys.stderr)
        return False
    return True


def notify(text):
    try:
        return send(text)
    except (OSError, ValueError):
        print('Проверьте настройки Telegram и доступность Bot API.', file=sys.stderr)
        return False


def remote_release():
    # Логи видны в терминале. В stdout SSH идут только JSON-строки из notify().
    command = 'cd /opt/fbko && FBKO_NOTIFY_VIA_SSH=1 deploy/release.sh 3>&1 1>&2'
    with subprocess.Popen(
        ['ssh', '-T', 'root@194.67.102.188', command], stdout=subprocess.PIPE,
    ) as ssh:
        for line in ssh.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                print('Пропущена посторонняя строка SSH.', file=sys.stderr)
                continue
            if isinstance(message, str) and not notify(message):
                print('Уведомление о релизе не отправлено.', file=sys.stderr)
        return ssh.wait()


if __name__ == '__main__':
    if sys.argv[1:] == ['--remote']:
        sys.exit(remote_release())
    sys.exit(0 if notify(sys.stdin.read()) else 1)
