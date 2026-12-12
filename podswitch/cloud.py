"""Supabase client (REST only, no extra SDK). Only the PUBLISHABLE key lives here."""
import base64, hashlib, secrets, time, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
import requests

URL = "https://wvxkvrcsneafqgvmrkiw.supabase.co"
KEY = "sb_publishable_oGT3N1sxIx1Zl98DZjfbQA_WLBtHztK"
BUCKET, QUOTA, MAX_FILE = "user-files", 500 * 1024 * 1024, 50 * 1024 * 1024
REDIRECT = "http://127.0.0.1:54321/callback"
S = {"token": None, "refresh": None, "uid": None, "email": None}


def _check(r):
    if r.ok:
        return r
    try:
        j = r.json()
        msg = j.get("msg") or j.get("error_description") or j.get("message") or j.get("error") or r.text
    except ValueError:
        msg = r.text
    raise RuntimeError(str(msg)[:300])


def _set(d):
    S.update(token=d["access_token"], refresh=d["refresh_token"], uid=d["user"]["id"], email=d["user"].get("email"))


def _req(method, path, retry=True, **kw):
    h = {"apikey": KEY, "Authorization": "Bearer " + (S["token"] or "")}
    h.update(kw.pop("headers", {}))
    r = requests.request(method, URL + path, headers=h, timeout=kw.pop("timeout", 60), **kw)
    if r.status_code == 401 and retry and S["refresh"]:
        refresh(S["refresh"])
        return _req(method, path, False, headers=h, **kw)
    return _check(r)


def sign_in(email, pw):
    r = requests.post(f"{URL}/auth/v1/token?grant_type=password", headers={"apikey": KEY},
                      json={"email": email, "password": pw}, timeout=30)
    _set(_check(r).json())


def sign_up(email, pw):
    r = _check(requests.post(f"{URL}/auth/v1/signup", headers={"apikey": KEY},
                             json={"email": email, "password": pw}, timeout=30)).json()
    if "access_token" in r:
        _set(r)
        return "ok"
    return "Account created. Check your email to confirm it, then sign in."


def refresh(rt):
    r = requests.post(f"{URL}/auth/v1/token?grant_type=refresh_token", headers={"apikey": KEY},
                      json={"refresh_token": rt}, timeout=30)
    _set(_check(r).json())


def sign_in_github():
    """OAuth (PKCE) through the system browser and a one-shot local listener."""
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    got = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            if "code" in q or "error" in q:
                got.update(q)
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(b"<h2 style='font-family:sans-serif'>Signed in. You can close this tab and return to PodSwitch.</h2>")
        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 54321), H); srv.timeout = 3
    webbrowser.open(f"{URL}/auth/v1/authorize?provider=github&redirect_to={quote(REDIRECT)}"
                    f"&code_challenge={challenge}&code_challenge_method=s256")
    end = time.time() + 180
    while not got and time.time() < end:
        srv.handle_request()
    srv.server_close()
    if "code" not in got:
        raise RuntimeError(got.get("error_description") or "GitHub sign-in cancelled or timed out")
    r = requests.post(f"{URL}/auth/v1/token?grant_type=pkce", headers={"apikey": KEY},
                      json={"auth_code": got["code"], "code_verifier": verifier}, timeout=30)
    _set(_check(r).json())


def sign_out():
    S.update(token=None, refresh=None, uid=None, email=None)


# ---- storage ----
def used():
    return int(_req("POST", "/rest/v1/rpc/storage_used", json={}).json() or 0)


def list_files():
    r = _req("POST", f"/storage/v1/object/list/{BUCKET}",
             json={"prefix": S["uid"], "limit": 200, "sortBy": {"column": "created_at", "order": "desc"}})
    return [{"name": o["name"], "size": (o.get("metadata") or {}).get("size", 0)} for o in r.json() if o.get("name")]


def upload(path):
    p = Path(path)
    size = p.stat().st_size
    if size > MAX_FILE:
        raise RuntimeError(f"{p.name} is over the 50 MB per-file limit")
    if used() + size > QUOTA:
        raise RuntimeError("Not enough cloud space (500 MB limit). Delete some files first.")
    name = quote(f"{int(time.time())}_{p.name}")
    with open(p, "rb") as f:
        _req("POST", f"/storage/v1/object/{BUCKET}/{S['uid']}/{name}", data=f,
             headers={"Content-Type": "application/octet-stream"}, timeout=600)
    return p.name


def download(name, dest):
    r = _req("GET", f"/storage/v1/object/authenticated/{BUCKET}/{S['uid']}/{quote(name)}", timeout=600)
    Path(dest).write_bytes(r.content)


def delete(name):
    _req("DELETE", f"/storage/v1/object/{BUCKET}/{S['uid']}/{quote(name)}")


# ---- workflows ----
def workflows():
    return _req("GET", "/rest/v1/workflows?select=*&order=created_at.asc").json()


def save_workflow(name, steps):
    _req("POST", "/rest/v1/workflows", json={"name": name, "steps": steps}, headers={"Prefer": "return=minimal"})


def delete_workflow(wid):
    _req("DELETE", f"/rest/v1/workflows?id=eq.{wid}")


# ---- AI (Supabase Edge Function; the AI key never leaves the server) ----
def ai(task, text, option):
    return _req("POST", "/functions/v1/ai", json={"task": task, "text": text, "option": option},
                timeout=180).json()["result"]
