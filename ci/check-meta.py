#!/usr/bin/env python3
"""Check inventory CRUD and account lifecycle flags through the demo entry without printing credentials.

Called by bin/demo with its exported .env, or by ci/check-entry.sh. Captcha
answers are read from this isolated stack's Redis, never from a public API.
"""
import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid


def env_value(name):
    value = os.environ.get(name)
    if value:
        return value
    env_file = Path(__file__).resolve().parent.parent / '.env'
    if env_file.is_file():
        for line in env_file.read_text(encoding='utf-8').splitlines():
            if line.startswith(name + '='):
                value = line.split('=', 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    raise AssertionError(f'Missing required variable {name} in environment or .env')


def run(arguments, data=None):
    result = subprocess.run(arguments, input=data, capture_output=True, check=True)
    return result.stdout


def request(method, path, body=None, token=None):
    scheme = os.environ.get('DEMO_SCHEME') or 'https'
    host = env_value('DEMO_ADMIN_HOST')
    arguments = ['docker', 'compose', 'exec', '-T', 'app', 'curl', '-sk', '-m', '20',
                 '--connect-to', '::caddy:', '-X', method, '-w', '\n%{http_code}',
                 '-H', 'Content-Type: application/json']
    if token:
        arguments += ['-H', 'Authorization: Bearer ' + token]
    payload = None
    if body is not None:
        arguments += ['--data-binary', '@-']
        payload = json.dumps(body).encode()
    arguments += [f'{scheme}://{host}/api{path}']
    raw, status = run(arguments, payload).rsplit(b'\n', 1)
    return int(status), json.loads(raw)


def ok(method, path, body=None, token=None):
    status, response = request(method, path, body, token)
    if status != 200 or response.get('code') != 0:
        # Responses can contain login tokens. Report only the status/code.
        raise AssertionError(f'{method} {path}: HTTP {status}, code={response.get("code")}')
    return response.get('data')


def encrypted_password(public_key, password):
    if not public_key:
        raise AssertionError('The production RSA public key is missing')
    with tempfile.TemporaryDirectory() as directory:
        key = Path(directory) / 'public.pem'
        encoded = base64.b64encode(base64.b64decode(public_key, validate=True)).decode()
        key.write_text('-----BEGIN PUBLIC KEY-----\n' +
                       '\n'.join(encoded[i:i + 64] for i in range(0, len(encoded), 64)) +
                       '\n-----END PUBLIC KEY-----\n')
        cipher = run(['openssl', 'pkeyutl', '-encrypt', '-pubin', '-inkey', str(key),
                      '-pkeyopt', 'rsa_padding_mode:oaep', '-pkeyopt', 'rsa_oaep_md:sha256',
                      '-pkeyopt', 'rsa_mgf1_md:sha256'], password.encode())
        return base64.b64encode(cipher).decode()


def sign_in(username, password, config):
    body = {'username': username, 'password': encrypted_password(config['rsaPublicKey'], password)}
    if config.get('isCaptchaOn'):
        captcha = ok('GET', '/admin/auth/captchaImage')
        key = captcha['captchaCodeKey']
        answer = run(['docker', 'compose', 'exec', '-T', 'redis', 'redis-cli', '--raw',
                      'GET', 'captcha_codes:' + key]).decode().strip()
        # RedisCacheTemplate serializes values as JSON strings.
        try:
            answer = str(json.loads(answer))
        except json.JSONDecodeError:
            pass
        body.update(captchaCodeKey=key, captchaCode=answer)
    return ok('POST', '/admin/auth/login', body)


def main():
    config = ok('GET', '/admin/auth/getConfig')
    identity = sign_in('demo', env_value('DEMO_PASSWORD'), config)
    token = identity['accessToken']
    assert not identity.get('passwordChangeRequired'), 'Demo lifecycle exemption was not seeded'
    table = '/admin/meta-table/demo_inventory'
    catalog = ok('POST', '/admin/meta-table', {'currentPage': 1, 'pageSize': 50}, token)
    assert [item['tableCode'] for item in catalog['list']] == ['demo_inventory']
    definition = ok('GET', table, token=token)
    assert {column['columnCode'] for column in definition['columns']} == {'sku', 'name', 'quantity', 'description'}
    row_id = None
    try:
        row_id = ok('POST', table + '/data/create',
                    {'sku': 'CHECK-' + uuid.uuid4().hex[:12], 'name': '库存验证', 'quantity': 3}, token)
        assert ok('PUT', f'{table}/data/{row_id}', {'quantity': 9}, token) is True
        page = ok('POST', table + '/data', {'filters': {}, 'currentPage': 1, 'pageSize': 50}, token)
        assert any(row['id'] == row_id and row['quantity'] == 9 for row in page['list'])
        assert ok('POST', f'{table}/data/{row_id}/delete', token=token) is True
        page = ok('POST', table + '/data', {'filters': {}, 'currentPage': 1, 'pageSize': 50}, token)
        assert all(row['id'] != row_id for row in page['list'])
        row_id = None
        for method, path in [('GET', '/admin/meta-table/cms_category'),
                             ('POST', '/admin/meta-table/cms_category/data/create'),
                             ('POST', '/admin/meta-table/designer/list'),
                             ('PUT', table), ('GET', table + '/definition'),
                             ('POST', table + '/schema-preview'), ('POST', table + '/import'),
                             ('GET', table + '/export')]:
            status, _ = request(method, path, {} if method in ('POST', 'PUT') else None, token)
            assert status == 403, f'{method} {path} was not blocked: {status}'
        print('metadata: catalog, definition, create/read/update/delete and 8 closed routes passed')
        for method, path, body in [('POST', '/admin/user/totp/setup', {}),
                                   ('POST', '/admin/user/totp/confirm', {}),
                                   ('POST', '/admin/user/totp/disable', {}),
                                   ('POST', '/admin/user/totp/recovery-codes', {}),
                                   ('POST', '/admin/user/change-password', {})]:
            status, _ = request(method, path, body, token)
            assert status == 403, f'{method} {path} was not blocked at the gateway: {status}'
        print('security: shared-account TOTP and password writes refused at gateway (5 routes)')
    finally:
        if row_id is not None:
            ok('POST', f'{table}/data/{row_id}/delete', token=token)
        ok('POST', '/admin/auth/logout', token=token)

    # Private owner admin must not be left locked into password-change-only state by V31 (gateway blocks it).
    admin_identity = sign_in('admin', env_value('ADMIN_PASSWORD'), config)
    admin_token = admin_identity['accessToken']
    try:
        assert not admin_identity.get('passwordChangeRequired'), 'Private admin login has passwordChangeRequired'
        profile = ok('GET', '/admin/auth/getLoginUserInfo', token=admin_token)
        assert profile.get('passwordChangeRequired') is False, 'Private admin profile has passwordChangeRequired'
        totp_status = ok('GET', '/admin/user/totp', token=admin_token)
        print(f'private admin: passwordChangeRequired=false on login/profile; GET /admin/user/totp returned '
              f'HTTP 200 code=0 (totpEnabled={totp_status.get("enabled")})')
    finally:
        ok('POST', '/admin/auth/logout', token=admin_token)


if __name__ == '__main__':
    main()
