import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

VALID_MODES = {'normal', 'lento', 'indisponivel'}


class DemoState:
    def __init__(self, initial_mode: str = 'normal', slow_delay: float = 1.2):
        self._lock = threading.Lock()
        self.mode = initial_mode if initial_mode in VALID_MODES else 'normal'
        self.slow_delay = slow_delay

    def get_mode(self) -> str:
        with self._lock:
            return self.mode

    def set_mode(self, mode: str) -> bool:
        if mode not in VALID_MODES:
            return False
        with self._lock:
            self.mode = mode
        return True


def make_handler(state: DemoState):
    class DemoHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # Mantém saída limpa no terminal
            return

        def _send_json(self, status_code: int, payload: dict):
            body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            self.send_response(status_code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, status_code: int, html: str):
            body = html.encode('utf-8')
            self.send_response(status_code)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip('/') or '/'

            if path == '/control':
                current = state.get_mode()
                html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <title>Green Signal - Serviço de Demo Local</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 560px; margin: 40px auto; padding: 0 16px; background: #0f172a; color: #e2e8f0; }}
    .card {{ background: #1e293b; border-radius: 12px; padding: 24px; border: 1px solid #334155; }}
    .badge {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-weight: 600; background: #0ea5e9; color: #0f172a; }}
    .actions {{ display: flex; gap: 10px; flex-wrap: wrap; margin-top: 20px; }}
    button {{ border: none; padding: 10px 16px; border-radius: 8px; font-weight: 600; cursor: pointer; }}
    .normal {{ background: #22c55e; color: #052e16; }}
    .lento {{ background: #f59e0b; color: #451a03; }}
    .indisponivel {{ background: #ef4444; color: #fef2f2; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>Serviço de Teste Local (Demo)</h1>
    <p>Modo atual: <span class="badge">{current}</span></p>
    <p>Endpoint monitorado: <code>/health</code></p>
    <div class="actions">
      <form method="post" action="/mode/normal"><button class="normal" type="submit">Normal (200 OK)</button></form>
      <form method="post" action="/mode/lento"><button class="lento" type="submit">Lento (~{int(state.slow_delay * 1000)}ms)</button></form>
      <form method="post" action="/mode/indisponivel"><button class="indisponivel" type="submit">Indisponível (HTTP 503)</button></form>
    </div>
  </div>
</body>
</html>"""
                self._send_html(200, html)
                return

            if path == '/set-mode':
                qs = parse_qs(parsed.query)
                mode = (qs.get('mode') or [''])[0]
                if state.set_mode(mode):
                    self._send_json(200, {'ok': True, 'mode': mode})
                else:
                    self._send_json(400, {'ok': False, 'error': 'Modo inválido'})
                return

            # Endpoint principal monitorado (/ ou /health)
            mode = state.get_mode()
            if mode == 'lento':
                time.sleep(state.slow_delay)
                self._send_json(
                    200,
                    {
                        'status': 'ok',
                        'mode': 'lento',
                        'service': 'Green Signal Demo API',
                    },
                )
            elif mode == 'indisponivel':
                self._send_json(
                    503,
                    {
                        'status': 'error',
                        'mode': 'indisponivel',
                        'detail': 'Serviço temporariamente indisponível (modo demo 503)',
                    },
                )
            else:
                self._send_json(
                    200,
                    {
                        'status': 'ok',
                        'mode': 'normal',
                        'service': 'Green Signal Demo API',
                    },
                )

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip('/')
            if path.startswith('/mode/'):
                mode = path.split('/mode/', 1)[1]
                if state.set_mode(mode):
                    accept = self.headers.get('Accept', '')
                    if 'application/json' in accept:
                        self._send_json(200, {'ok': True, 'mode': mode})
                    else:
                        self.send_response(303)
                        self.send_header('Location', '/control')
                        self.end_headers()
                    return
            self._send_json(400, {'ok': False, 'error': 'Modo inválido'})

    return DemoHandler


def create_demo_server(host: str = '127.0.0.1', port: int = 8001, initial_mode: str = 'normal', slow_delay: float = 1.2):
    state = DemoState(initial_mode=initial_mode, slow_delay=slow_delay)
    server = ThreadingHTTPServer((host, port), make_handler(state))
    return server, state


if __name__ == '__main__':
    srv, _ = create_demo_server()
    print('Serviço de Demo rodando em http://127.0.0.1:8001/health (controle em /control)')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nServiço de Demo encerrado.')
