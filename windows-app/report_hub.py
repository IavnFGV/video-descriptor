"""Send a problem report zip to the author's Report Hub, only when the user asks.

The release build writes `report-hub.json` ({"url", "token"}) next to this module
from the REPORT_HUB_UPLOAD_TOKEN repository secret. Without that file (source
checkout, local or fork build) sending is unavailable and the dialog only saves
the archive. The token is an upload-only credential; it never enters messages,
logs, events or the archive. Errors carry a short Russian message and a `kind`.
"""
from __future__ import annotations

import email.utils
import http.client
import io
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

SETTINGS = 'report-hub.json'
URL_OVERRIDE = 'VIDEO_DESCRIPTOR_REPORT_HUB_URL'
MAX_BODY = 20 * 1024 * 1024
CONNECT_TIMEOUT = 15
TOTAL_TIMEOUT = 120
CHUNK = 64 * 1024
LOOPBACK = {'localhost', '127.0.0.1', '::1'}

MESSAGES = {
    'too_large': 'Архив слишком большой для отправки (больше 20 МБ).',
    'unauthorized': 'Сервер отклонил ключ приложения. Обновите приложение или пришлите архив вручную.',
    'rejected': 'Сервер не принял архив.',
    'rate_limited': 'Слишком часто, попробуйте позже.',
    'unavailable': 'Сервер отчётов временно недоступен.',
    'timeout': 'Сервер не ответил вовремя.',
    'offline': 'Нет подключения к интернету или сервер отчётов не найден.',
    'tls': 'Не удалось установить защищённое соединение. Проверьте дату и время на компьютере, '
           'антивирус или прокси.',
    'proxy': 'Прокси-сервер не пропустил запрос.',
    'network': 'Соединение с сервером прервалось.',
    'bad_response': 'Сервер ответил непонятно.',
}


class UploadError(Exception):
    def __init__(self, kind, status=None, retry_after=None):
        self.kind, self.status, self.retry_after = kind, status, retry_after
        message = MESSAGES[kind]
        if kind == 'rate_limited' and retry_after:
            minutes = max(1, round(retry_after / 60))
            message = f'Слишком часто, попробуйте через {minutes} мин.'
        elif status and kind in {'rejected', 'unavailable', 'proxy'}:
            message = f'{message[:-1]} (код {status}).'
        super().__init__(message)


def settings(here):
    """{'url', 'token'} of a release build, or None when sending is unavailable."""
    try:
        value = json.loads((Path(here) / SETTINGS).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(value, dict):
        return None
    token, url = value.get('token'), os.environ.get(URL_OVERRIDE) or value.get('url')
    if not isinstance(token, str) or not token.strip() or any(c in token for c in '\r\n'):
        return None
    if not isinstance(url, str) or not valid_url(url):
        return None
    return {'url': url, 'token': token.strip()}


def valid_url(url):
    """HTTPS only; plain HTTP is allowed for loopback test servers."""
    parts = urlsplit(url)
    return bool(parts.hostname) and not parts.username and not parts.password and (
        parts.scheme == 'https' or (parts.scheme == 'http' and parts.hostname in LOOPBACK))


def retry_seconds(value, clock=time.time):
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return int(value)
    try:
        moment = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0, int(moment.timestamp() - clock())) if moment else None


class _Body(io.RawIOBase):
    """Multipart body read in chunks: each socket write has its own timeout,
    and the whole upload stops at the deadline."""

    def __init__(self, data, deadline, clock):
        self._data, self._position, self._deadline, self._clock = data, 0, deadline, clock

    def readable(self):
        return True

    def read(self, size=-1):
        if self._clock() > self._deadline:
            raise TimeoutError('upload deadline')
        size = CHUNK if size is None or size < 0 else min(size, CHUNK)
        chunk = self._data[self._position:self._position + size]
        self._position += len(chunk)
        return chunk


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would forward the Authorization header to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


def multipart(path):
    boundary = 'vd-' + uuid.uuid4().hex
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="attachment"; '
            f'filename="{Path(path).name}"\r\nContent-Type: application/zip\r\n\r\n').encode('ascii')
    tail = f'\r\n--{boundary}--\r\n'.encode('ascii')
    return boundary, head + Path(path).read_bytes() + tail


def classify(error):
    """Map a transport exception to an UploadError kind without its text."""
    reason = getattr(error, 'reason', error) if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return 'timeout'
    if isinstance(reason, ssl.SSLError):  # includes certificate verification failures
        return 'tls'
    if isinstance(reason, socket.gaierror):
        return 'offline'
    if isinstance(reason, ConnectionRefusedError):
        return 'unavailable'
    if isinstance(reason, OSError) and getattr(reason, 'errno', None) in {10051, 10065, 101, 113}:
        return 'offline'  # network/host unreachable
    return 'network'


def upload(path, hub, *, connect_timeout=CONNECT_TIMEOUT, total_timeout=TOTAL_TIMEOUT, clock=time.monotonic,
           wall_clock=time.time):
    """POST the archive once; return {'id', 'duplicate'} or raise UploadError."""
    path = Path(path)
    if path.stat().st_size > MAX_BODY:
        raise UploadError('too_large')
    boundary, data = multipart(path)
    request = urllib.request.Request(
        hub['url'], method='POST', data=_Body(data, clock() + total_timeout, clock),
        headers={'Authorization': 'Bearer ' + hub['token'], 'Content-Length': str(len(data)),
                 'Content-Type': f'multipart/form-data; boundary={boundary}', 'Accept': 'application/json',
                 'User-Agent': 'VideoDescriptor-report'})
    context = ssl.create_default_context()
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=context))
    try:
        with opener.open(request, timeout=connect_timeout) as response:
            status, payload = response.status, response.read(64 * 1024)
    except urllib.error.HTTPError as error:
        status = error.code
        retry_after = retry_seconds(error.headers.get('Retry-After') if error.headers else None, wall_clock)
        error.close()
        if status in (401, 403):
            raise UploadError('unauthorized', status) from None
        if status == 413:
            raise UploadError('too_large', status) from None
        if status == 429:
            raise UploadError('rate_limited', status, retry_after) from None
        if status == 407:
            raise UploadError('proxy', status) from None
        if status >= 500:
            raise UploadError('unavailable', status) from None
        if 300 <= status < 400:
            raise UploadError('bad_response', status) from None
        raise UploadError('rejected', status) from None
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as error:
        raise UploadError(classify(error)) from None
    if status not in (200, 201):
        raise UploadError('bad_response', status)
    try:
        result = json.loads(payload)
    except ValueError:
        raise UploadError('bad_response', status) from None
    if not isinstance(result, dict) or not isinstance(result.get('id'), str) or not result['id']:
        raise UploadError('bad_response', status)
    return {'id': result['id'], 'duplicate': bool(result.get('duplicate', status == 200))}
