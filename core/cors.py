"""Tiny CORS middleware so the Amplify-hosted pages can call this Django API.
Set CORS_ALLOWED_ORIGINS to a comma-separated list, e.g. https://main.d1234.amplifyapp.com"""
import os
from django.http import HttpResponse


class SimpleCORS:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allowed = [o.strip() for o in os.environ.get('CORS_ALLOWED_ORIGINS', '').split(',') if o.strip()]
        origin = request.headers.get('Origin')
        ok = bool(origin) and ('*' in allowed or origin in allowed)
        resp = HttpResponse(status=204) if ok and request.method == 'OPTIONS' else self.get_response(request)
        if ok:
            resp['Access-Control-Allow-Origin'] = origin
            resp['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
            resp['Access-Control-Allow-Headers'] = 'Content-Type'
            resp['Vary'] = 'Origin'
        return resp
