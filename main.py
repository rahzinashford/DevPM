import os
from dotenv import load_dotenv

load_dotenv()

from app import create_app


class SameSiteMiddleware:
    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        def patched_start_response(status, headers, exc_info=None):
            new_headers = []
            for name, value in headers:
                if name.lower() == 'set-cookie' and 'samesite' not in value.lower():
                    value = value + '; SameSite=None; Secure'
                new_headers.append((name, value))
            return start_response(status, new_headers, exc_info)
        return self.app(environ, patched_start_response)


app = create_app()
app.wsgi_app = SameSiteMiddleware(app.wsgi_app)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
