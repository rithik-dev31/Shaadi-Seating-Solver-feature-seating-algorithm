"""Build the static Amplify site from templates/ (they are plain HTML, no Django tags).

    API_BASE_URL=https://api.example.com python scripts/build_frontend.py

Writes dist/index.html (booking), dist/admin-panel/, dist/3d/ and dist/view3d/. A small shim makes every
fetch('/api/...') in the pages go to API_BASE_URL, so the templates need no changes.
"""
import os, pathlib, sys

root = pathlib.Path(__file__).resolve().parent.parent
base = os.environ.get('API_BASE_URL', '').rstrip('/')
if not base:
    sys.exit('Set API_BASE_URL to the public HTTPS URL of the Django server (Amplify env var).')
shim = ('<script>window.API_BASE=%r;(function(){var f=window.fetch;window.fetch=function(u,o){'
        "if(typeof u==='string'&&u.indexOf('/api/')===0)u=window.API_BASE+u;return f.call(this,u,o)}})()</script>" % base)
pages = {'booking.html': ['index.html'], 'admin.html': ['admin-panel/index.html'], 'view3d.html': ['3d/index.html', 'view3d/index.html']}
dist = root / 'dist'
for src, outs in pages.items():
    html = (root / 'templates' / src).read_text(encoding='utf-8')
    assert '<head>' in html, src
    html = html.replace('<head>', '<head>' + shim, 1)
    for out in outs:
        (dist / out).parent.mkdir(parents=True, exist_ok=True)
        (dist / out).write_text(html, encoding='utf-8')
print('built', sorted(str(p.relative_to(dist)) for p in dist.rglob('*.html')))
