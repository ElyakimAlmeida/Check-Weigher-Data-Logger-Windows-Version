from http.server import HTTPServer, SimpleHTTPRequestHandler
import webbrowser, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
port = 8080
url = f'http://127.0.0.1:{port}/ad4961_dashboard.html'
print(f'Serving {url}')
try:
    webbrowser.open(url)
except Exception:
    pass
HTTPServer(('127.0.0.1', port), SimpleHTTPRequestHandler).serve_forever()
