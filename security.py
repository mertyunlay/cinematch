"""Bounded per-process admission and conservative browser security defaults."""
import math
import secrets
import threading
import time
from collections import OrderedDict, deque
from starlette.responses import JSONResponse

CSP = (
    "default-src 'self'; script-src 'self'; connect-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
    "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
    "img-src 'self' data: https://m.media-amazon.com https://images-na.ssl-images-amazon.com "
    "https://ia.media-imdb.com https://images.unsplash.com; "
    "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
)
SECURITY_HEADERS = {
    'content-security-policy': CSP,
    'x-content-type-options': 'nosniff',
    'x-frame-options': 'DENY',
    'referrer-policy': 'no-referrer',
    'permissions-policy': 'camera=(), microphone=(), geolocation=()',
}

class SecurityMiddleware:
    """Limits apply to one worker; proxy addresses are never trusted implicitly."""
    def __init__(self, app, *, rate_limit=120, window=60, max_inflight=16, max_clients=1024, clock=time.monotonic):
        self.app = app
        self.rate_limit = rate_limit
        self.window = window
        self.max_clients = max_clients
        self.clock = clock
        self.clients = OrderedDict()
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(max_inflight)

    def _rate(self, client):
        now = self.clock()
        with self.lock:
            stamps = self.clients.pop(client, deque())
            while stamps and now - stamps[0] >= self.window:
                stamps.popleft()
            if len(stamps) >= self.rate_limit:
                self.clients[client] = stamps
                return max(1, math.ceil(self.window - (now - stamps[0])))
            stamps.append(now)
            self.clients[client] = stamps
            while len(self.clients) > self.max_clients:
                self.clients.popitem(last=False)
        return 0

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        policy = CSP
        if scope['path'] in ('/docs', '/redoc'):
            nonce = secrets.token_urlsafe(24)
            scope.setdefault('state', {})['csp_nonce'] = nonce
            policy = CSP.replace("script-src 'self'", "script-src 'self' https://cdn.jsdelivr.net 'nonce-" + nonce + "'")
            policy = policy.replace("style-src 'self'", "style-src 'self' https://cdn.jsdelivr.net")
            policy = policy.replace("img-src 'self'", "img-src 'self' https://fastapi.tiangolo.com")
        async def secured_send(message):
            if message['type'] == 'http.response.start':
                headers = [(k, v) for k, v in message.get('headers', []) if k.decode().lower() not in SECURITY_HEADERS]
                headers.extend((k.encode(), (policy if k == 'content-security-policy' else v).encode()) for k, v in SECURITY_HEADERS.items())
                message = {**message, 'headers': headers}
            await send(message)
        if len(scope.get('query_string', b'')) > 4096:
            return await JSONResponse({'detail': 'Query is too long.'}, status_code=414)(scope, receive, secured_send)
        expensive = scope['path'].startswith('/api/') and scope['path'] != '/api/health'
        acquired = False
        if expensive:
            client = (scope.get('client') or ('unknown', 0))[0]
            retry = self._rate(client)
            if retry:
                return await JSONResponse({'detail': 'Too many requests.'}, status_code=429,
                        headers={'Retry-After': str(retry)})(scope, receive, secured_send)
            acquired = self.slots.acquire(blocking=False)
            if not acquired:
                return await JSONResponse({'detail': 'Server is busy. Retry shortly.'}, status_code=503,
                        headers={'Retry-After': '1'})(scope, receive, secured_send)
        try:
            await self.app(scope, receive, secured_send)
        finally:
            if acquired:
                self.slots.release()
