import base64
import hmac
import html
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get('DATA_DIR', '/data'))
DATABASE = DATA_DIR / 'contact.sqlite3'
PASSWORD = os.environ.get('INBOX_PASSWORD', '')
CHOICES = json.loads((ROOT / 'choices.json').read_text(encoding='utf-8'))
FORM_FIELDS = {'identity': '请选择你的身份。', 'region': '请选择国家或地区。', 'occupation': '请选择你的职业。'}


def page_assets():
    page = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    for field, options in CHOICES.items():
        tags = '\n'.join(f'<option value="{key}">{html.escape(label)}</option>' for key, label in options.items())
        page = page.replace(f'<!-- options:{field} -->', tags)
    files = {'/': ('text/html; charset=utf-8', page.encode())}
    for name, kind in [('style.css', 'text/css; charset=utf-8'), ('contact.js', 'text/javascript; charset=utf-8'),
                       ('envelope.webp', 'image/webp')]:
        path = ROOT / 'static' / name
        if path.is_file():
            files[f'/static/{name}'] = (kind, path.read_bytes())
    return files


def inbox_page(records, page):
    cards = []
    for _, received, name, email, identity, region, occupation, message in records[:25]:
        stamp = html.escape(received)
        received_label = stamp.replace('T', ' ').removesuffix('+00:00') + ' UTC'
        identity = html.escape(CHOICES['identity'][identity])
        region = html.escape(CHOICES['region'][region])
        occupation = html.escape(CHOICES['occupation'][occupation])
        cards.append(f'''<article class="inbox-message">
          <div class="inbox-message-heading"><h2>{html.escape(name or email)}</h2><time datetime="{stamp}">{received_label}</time></div>
          <dl><div><dt>邮箱</dt><dd>{html.escape(email)}</dd></div><div><dt>身份</dt><dd>{identity}</dd></div>
          <div><dt>国家 / 地区</dt><dd>{region}</dd></div><div><dt>职业</dt><dd>{occupation}</dd></div></dl>
          <p class="message-body">{html.escape(message)}</p>
        </article>''')
    contents = '\n'.join(cards) or '<p class="inbox-empty">暂无留言。访客提交后，留言会显示在这里。</p>'
    previous = f'<a href="?page={page - 1}">上一页</a>' if page > 1 else ''
    following = f'<a href="?page={page + 1}">下一页</a>' if len(records) > 25 else ''
    pagination = f'<nav class="pagination" aria-label="留言分页">{previous}{following}</nav>' if previous or following else ''
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#eef2f8"><meta name="robots" content="noindex"><title>联系收件箱</title>
<link rel="icon" href="/static/envelope.webp" type="image/webp"><link rel="stylesheet" href="/static/style.css"></head><body>
<a class="skip-link" href="#inbox">跳到留言</a>
<main class="inbox" id="inbox"><header><p class="eyebrow">访客留言</p><h1>联系收件箱</h1></header>
{contents}{pagination}</main></body></html>'''


class ContactHandler(BaseHTTPRequestHandler):
    def respond(self, status, content_type, content, headers=None):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def reply(self, status, data):
        self.respond(status, 'application/json; charset=utf-8', json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self):
        target = urlsplit(self.path)
        path = target.path
        if path in FILES:
            self.respond(200, *FILES[path])
        elif path == '/healthz':
            try:
                with closing(sqlite3.connect(DATABASE, timeout=1)) as db:
                    db.execute('SELECT id FROM contact_messages LIMIT 1').fetchone()
            except sqlite3.Error:
                self.reply(503, {'status': 'unavailable'})
                return
            self.reply(200, {'status': 'ok'})
        elif path == '/inbox':
            if not PASSWORD:
                self.reply(503, {'message': '收件箱密码尚未配置。'})
                return
            expected = b'Basic ' + base64.b64encode(f'admin:{PASSWORD}'.encode())
            actual = self.headers.get('Authorization', '').encode()
            if not hmac.compare_digest(actual, expected):
                self.respond(401, 'text/plain; charset=utf-8', '请使用收件箱账号登录。'.encode(),
                             {'WWW-Authenticate': 'Basic realm="Contact inbox", charset="UTF-8"'})
                return
            page = parse_qs(target.query).get('page', ['1'])[0]
            page = max(1, int(page)) if re.fullmatch(r'[0-9]{1,6}', page) else 1
            try:
                with closing(sqlite3.connect(DATABASE)) as db:
                    records = db.execute('''SELECT id, created_at, name, email, identity, region, occupation, message
                                            FROM contact_messages ORDER BY id DESC LIMIT 26 OFFSET ?''',
                                         ((page - 1) * 25,)).fetchall()
            except sqlite3.Error:
                self.reply(503, {'message': '暂时无法读取留言，请稍后重试。'})
                return
            self.respond(200, 'text/html; charset=utf-8', inbox_page(records, page).encode())
        else:
            self.reply(404, {'message': '找不到这个页面。'})

    def do_POST(self):
        if urlsplit(self.path).path != '/api/contact':
            self.reply(404, {'message': '找不到这个页面。'})
            return
        if self.headers.get_content_type() != 'application/json':
            self.reply(415, {'message': '请通过联系表单提交留言。'})
            return
        length = self.headers.get('Content-Length', '')
        if not re.fullmatch(r'[0-9]{1,5}', length) or not 1 <= int(length) <= 16_384:
            self.reply(413, {'message': '提交内容超过限制，请缩短留言后重试。'})
            return
        try:
            body = json.loads(self.rfile.read(int(length)).decode('utf-8'))
        except (UnicodeError, ValueError, RecursionError):
            self.reply(400, {'message': '无法读取提交内容，请刷新页面后重试。'})
            return
        if not isinstance(body, dict):
            self.reply(400, {'message': '请通过联系表单提交留言。'})
            return
        fields = (*FORM_FIELDS, 'name', 'email', 'message')
        values = {key: body[key].strip() if isinstance(body.get(key), str) else '' for key in fields}
        errors = {key: prompt for key, prompt in FORM_FIELDS.items() if values[key] not in CHOICES[key]}
        if len(values['name']) > 80:
            errors['name'] = '称呼最多可填写 80 个字符。'
        if len(values['email']) > 254 or not re.fullmatch(r'[^\s@\x00-\x1f]+@[^\s@.\x00-\x1f]+(?:\.[^\s@.\x00-\x1f]+)+', values['email']):
            errors['email'] = '请输入有效的邮箱地址。'
        if not 1 <= len(values['message']) <= 1000:
            errors['message'] = '请输入 1 至 1,000 个字符的留言。'
        if errors:
            self.reply(422, {'errors': errors})
            return
        try:
            # SQLite text values must be valid UTF-8 even when JSON escaped the original characters.
            for key, value in values.items():
                value.encode('utf-8')
        except UnicodeError:
            self.reply(422, {'errors': {key: '请检查此项中无法识别的字符。'}})
            return
        try:
            with closing(sqlite3.connect(DATABASE)) as db, db:
                db.execute('''INSERT INTO contact_messages (identity, region, occupation, name, email, message, created_at)
                              VALUES (?, ?, ?, ?, ?, ?, ?)''',
                           (*[values[field] for field in fields], datetime.now(timezone.utc).isoformat(timespec='seconds')))
        except sqlite3.Error:
            self.log_error('Could not save contact message')
            self.reply(503, {'message': '暂时无法提交，你填写的信息仍在表单中。请稍后重试。'})
            return
        self.reply(201, {'message': '留言已提交。'})


if __name__ == '__main__':
    os.umask(0o077)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
            identity TEXT NOT NULL, region TEXT NOT NULL, occupation TEXT NOT NULL, message TEXT NOT NULL
        )''')
    FILES = page_assets()
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '8080'))), ContactHandler).serve_forever()
