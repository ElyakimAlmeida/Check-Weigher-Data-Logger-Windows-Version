#!/usr/bin/env python3
import os
from http.server import HTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        if self.path.lower().endswith(('.html', '.json', '.csv', '.png')):
            self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
            self.send_header('Pragma', 'no-cache')
        super().end_headers()

print(f'Serving {ROOT} at http://127.0.0.1:8080')
HTTPServer(('127.0.0.1', 8080), NoCacheHandler).serve_forever()