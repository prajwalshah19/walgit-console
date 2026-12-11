"""Exercise the local API and verify its committed PostgreSQL effects."""
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from db import connect

URL = os.getenv("WALGIT_VERIFY_URL", "http://127.0.0.1:8348")
password = Path(os.getenv("WALGIT_DEMO_PASSWORD_FILE", ROOT / ".walgit/demo-password")).read_text().strip()


def client():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(opener, path, method="GET", body=None, expected=200, header=True):
    req = urllib.request.Request(URL+path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type":"application/json", **({"X-Walgit-Client":"console"} if header else {})})
    try:
        response = opener.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    result = json.loads(response.read())
    assert response.status == expected, (path, response.status, result)
    return result


owner, member, anonymous = client(), client(), client()
request(anonymous, "/api/me", expected=401)
for user, email in ((owner,"prajwal"),(member,"ada")):
    request(user,"/api/login","POST",{"email":email+"@walgit.local","password":password})
orgs = request(owner,"/api/me")["orgs"]
org = next(o["id"] for o in orgs if o["name"]=="Walgit Labs")
other = next(o["id"] for o in orgs if o["name"]=="Sandbox")
base = f"/api/org/{org}"
options = request(owner,base+"/options")
ada = next(m["id"] for m in options["members"] if m["email"]=="ada@walgit.local")
uid = next(m["id"] for m in options["members"] if m["owner"])
slug = "acceptance-"+uuid4().hex[:8]
body = {"slug":slug,"description":"Verification fixture","internal":False}
repo = request(owner,base+"/repos","POST",body,201)["id"]
version = 1
try:
    grant = {"repo_id":repo,"user_id":ada,"role":"writer"}
    report = lambda: request(owner,base+f"/review?repo={repo}&member={ada}")
    assert report()["permissions"] == 0
    request(owner,base+"/grants","POST",grant,201)
    assert report()["rows"][0]["role"] == "writer"
    request(owner,base+"/grants","POST",grant,409)
    request(owner,base+f"/grants/{repo}/{ada}?version=1","PATCH",{"role":"reader"})
    assert report()["rows"][0]["role"] == "reader"
    request(owner,base+f"/grants/{repo}/{ada}?version=1","PATCH",{"role":"admin"},409)
    request(member,base+"/grants","POST",grant,403)
    request(member,base+f"/repos/{repo}?version=1","DELETE",expected=403)
    request(member,f"/api/org/{other}/options",expected=404)
    request(owner,base+"/grants","POST",grant,403,header=False)
    invalid = {"repo_id":repo,"user_id":uid,"role":"reader"}
    request(owner,f"/api/org/{other}/grants","POST",invalid,422)
    request(owner,base+f"/grants/{repo}/{ada}?version=2","DELETE")
    assert report()["permissions"] == 0
    request(owner,base+"/grants","POST",{"repo_id":repo,"user_id":uid,"role":"reader"},201)
    inherited = request(owner,base+f"/review?repo={repo}&member={uid}")
    assert inherited["permissions"] == 1 and inherited["rows"][0]["role"] == "admin"
    assert inherited["rows"][0]["source"] == "Organization owner"
    body["description"] = "O'Reilly's repository notes"
    request(owner,base+f"/repos/{repo}?version=1","PATCH",body)
    version = 2
    request(owner,base+f"/repos/{repo}?version=1","PATCH",body,409)
    with connect() as db:
        saved = db.execute("SELECT description FROM repositories WHERE id=%s",(repo,)).fetchone()
        assert saved["description"] == body["description"]
        assert db.execute("SELECT count(*) AS n FROM audit WHERE target=%s",(slug,)).fetchone()["n"]==2
    print("PASS: login, PostgreSQL persistence, grant CRUD, before/after filters, role precedence, stale-write conflicts, duplicate rejection, tenant FK, member write denial, CSRF header, bound SQL values.")
finally:
    request(owner,base+f"/repos/{repo}?version={version}","DELETE")
with connect() as db:
    assert not db.execute("SELECT 1 FROM grants WHERE repo_id=%s",(repo,)).fetchone()
    assert db.execute("SELECT 1 FROM audit WHERE target=%s AND action='Deleted repository'",(slug,)).fetchone()
print("PASS: repository deletion cascades grants and preserves audit.")
request(owner,"/api/logout","POST")
request(owner,"/api/me",expected=401)
request(member,"/api/logout","POST")
