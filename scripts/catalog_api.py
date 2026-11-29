"""Read-only client for the external Mac app's loopback API."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class APIError(RuntimeError):
    def __init__(self, category):
        self.category = category
        super().__init__(category)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise APIError('redirect_rejected')


class LocalAPI:
    def __init__(self, base, timeout=35):
        u = urlsplit(base)
        if (u.scheme != 'http' or u.hostname not in ('127.0.0.1', '::1') or
                u.username or u.password or u.query or u.fragment or u.path not in ('', '/') or not u.port):
            raise ValueError('服务地址必须为带端口的本机回环 HTTP 地址，例如 http://127.0.0.1:2132')
        self.base = base.rstrip('/')
        self.timeout = timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def get(self, path, **params):
        if not path.startswith('/') or path.startswith('//') or '?' in path:
            raise ValueError('invalid_api_path')
        token = os.environ.get('WECHAT_CATALOG_TOKEN', '')
        if token: params['token'] = token
        request = Request(self.base + path + ('?' + urlencode(params) if params else ''),
                          headers={'Accept': 'application/json'})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                payload = response.read(20_000_001)
            if len(payload) > 20_000_000: raise APIError('response_too_large')
            body = json.loads(payload)
        except HTTPError as exc:
            category = {401:'auth_required', 403:'auth_required', 429:'rate_limited',
                        404:'unsupported_endpoint'}.get(exc.code, 'http_error')
            raise APIError(category) from None
        except (URLError, TimeoutError, ConnectionError, OSError):
            raise APIError('service_unavailable') from None
        except (ValueError, UnicodeError):
            raise APIError('response_error') from None
        if not isinstance(body, dict) or 'code' not in body:
            raise APIError('response_error')
        if body['code'] not in (0, '0'):
            message = str(body.get('msg', '')).lower()
            if any(s in message for s in ('频', 'rate', '封禁', 'banned')):
                category = 'rate_limited'
            elif any(s in message for s in ('验证', 'captcha', 'verify')):
                category = 'verification_required'
            elif any(s in message for s in ('token', 'expired', '过期', '凭证', '登录')):
                category = 'auth_required'
            else: category = 'backend_error'
            raise APIError(category)
        if not isinstance(body.get('data'), dict): raise APIError('response_error')
        return body['data']

    def accounts(self):
        output, seen = [], set()
        total = None
        for page in range(1, 1001):
            data = self.get('/api/mp/list', page=page, page_size=200)
            if not isinstance(data.get('list'), list) or type(data.get('total')) is not int:
                raise APIError('response_error')
            if total is None: total = data['total']
            if data['total'] != total or total < 0: raise APIError('account_list_changed')
            for row in data['list']:
                if not isinstance(row, dict) or not row.get('biz') or not row.get('nickname'):
                    raise APIError('response_error')
                if row['biz'] in seen: raise APIError('account_list_changed')
                seen.add(row['biz'])
                output.append({'name': str(row['nickname']).strip(), 'biz': str(row['biz']),
                               'is_effective': row.get('is_effective', False)})
            if len(output) == total: return output
            if not data['list'] or len(output) > total: raise APIError('account_list_changed')
        raise APIError('account_page_limit')


def connect(base=None):
    if base:
        api = LocalAPI(base); api.get('/api/status'); return api
    for port in (2132, 2122):
        api = LocalAPI(f'http://127.0.0.1:{port}')
        try:
            api.get('/api/status'); return api
        except APIError: pass
    raise APIError('service_unavailable')
