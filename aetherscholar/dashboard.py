"""Read-only loopback dashboard; all untrusted text is HTML-escaped."""
from __future__ import annotations
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, parse_qs
from .store import Store

STYLE="""body{font:16px system-ui;margin:0;background:#f4f3ef;color:#202b36}main{max-width:1000px;margin:auto;padding:28px}h1{font-size:2rem;color:#18324b}h2{border-bottom:1px solid #c8cbd0;padding-bottom:8px}article,form{background:white;padding:16px;margin:12px 0;border-radius:10px;border:1px solid #d5d9de}input,button{font:inherit;padding:9px}a{color:#16578c}small{color:#4b5964}blockquote{white-space:pre-wrap;border-left:3px solid #527b91;padding-left:12px}code{overflow-wrap:anywhere}"""
def e(value):
    return escape(str(value if value is not None else ""),quote=True)

def page(store,query="",project=None):
    body=["<h1>AetherScholar</h1><p>Local research library &middot; read-only dashboard</p>"]
    body.append('<form action="/" method="get"><input name="q" value="'+e(query)+'" placeholder="Search title, author, abstract"><button>Search library</button></form>')
    if project is not None:
        report=store.report(project)
        p=report["project"]
        body.append("<h2>"+e(p["name"])+"</h2><p>"+e(p["question"])+"</p><p>"+e(report["counts"])+"</p>")
        for claim in report["claims"]:
            body.append("<article><h3>"+e(claim["statement"])+"</h3><small>"+e(claim["assessment"])+"</small>")
            for ev in claim["evidence"]:
                body.append("<blockquote>"+e(ev["quote"])+"</blockquote><small>"+e(ev["stance"])+" / "+e(ev["screening_status"])+" / "+e(ev["locator"])+"</small>")
            body.append("</article>")
        body.append('<a href="/">Back to library</a>')
    else:
        body.append("<h2>Projects</h2>")
        for p in store.rows("SELECT * FROM projects ORDER BY id"):
            body.append('<article><a href="/?project='+str(p["id"])+'">'+e(p["name"])+'</a><p>'+e(p["question"])+'</p></article>')
        body.append("<h2>Library (up to 100 results)</h2>")
        for w in store.search(query,100):
            body.append("<article><h3>"+e(w["title"])+"</h3><small>"+e(w["year"])+" &middot; "+e(w["venue"])+"</small><p>"+e(w["abstract"][:800])+"</p><code>"+e(w["id"])+"</code><p>DOI: "+e(w["doi"])+"</p></article>")
    return "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>AetherScholar</title><style>"+STYLE+"</style><main>"+"".join(body)+"</main></html>"

def serve(path,port=8765):
    # No write endpoints, no CORS, no remote binding, no external scripts.
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in {f"127.0.0.1:{port}",f"localhost:{port}"}:
                self.send_error(403)
                return
            url=urlsplit(self.path)
            if url.path!="/":
                self.send_error(404)
                return
            try:
                params=parse_qs(url.query)
                project=int(params["project"][0]) if "project" in params else None
                with Store(path) as store:
                    content=page(store,params.get("q",[""])[0],project).encode("utf-8")
            except ValueError:
                self.send_error(400,"Invalid request")
                return
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(content)))
            self.end_headers()
            self.wfile.write(content)
    if not 1024<=port<=65535:
        raise ValueError("Port must be between 1024 and 65535")
    with HTTPServer(("127.0.0.1",port),Handler) as server:
        print(f"AetherScholar dashboard: http://127.0.0.1:{port}",flush=True)
        server.serve_forever()
