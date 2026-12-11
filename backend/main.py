import hashlib
import os
import secrets
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from psycopg.errors import UniqueViolation, ForeignKeyViolation
from starlette.middleware.trustedhost import TrustedHostMiddleware

from db import ROOT, connect, password_hash
from engine import readiness

app = FastAPI(title="Walgit access console")
public_host = os.getenv("WALGIT_PUBLIC_HOST")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"] +
                   ([public_host] if public_host else []))


@app.middleware("http")
async def prevent_cross_site_writes(request: Request, call_next):
    if request.method not in {"GET","HEAD","OPTIONS"} and request.headers.get("x-walgit-client") != "console":
        return JSONResponse({"detail":"Missing console request header"}, status_code=403)
    return await call_next(request)


@app.exception_handler(UniqueViolation)
async def duplicate(request, exc):
    return JSONResponse({"detail":"This record already exists."}, status_code=409)


@app.exception_handler(ForeignKeyViolation)
async def invalid_reference(request, exc):
    return JSONResponse({"detail":"Choose a member, repository and role from this organization."}, status_code=422)


class Login(BaseModel):
    email: str
    password: str = Field(max_length=256)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(db, request):
    user = db.execute("""SELECT u.id,u.name,u.email FROM users u JOIN sessions s ON u.id=s.user_id
        WHERE s.digest=%s AND s.expires_at>now()""",(token_hash(request.cookies.get("session","")),)).fetchone()
    if not user:
        raise HTTPException(401,"Sign in to continue.")
    return user


@app.get("/api/hello")
def hello():
    return {"message":"Hello from FastAPI!","detail":"The React frontend is connected to the Python backend."}


@app.get("/api/health")
def health():
    with connect() as db:
        db.execute("SELECT 1 FROM roles LIMIT 1")
    return {"status":"healthy"}


@app.get("/api/engine/status")
def engine_status(request: Request):
    with connect() as db:
        current_user(db, request)
    return readiness()


@app.post("/api/login")
def login(body: Login, response: Response):
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email=%s",(body.email.strip().lower(),)).fetchone()
        stored = user and user["password_hash"]
        if not stored or not secrets.compare_digest(password_hash(body.password,stored.split(".")[0]), stored):
            raise HTTPException(401,"Incorrect email or password.")
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES (%s,%s,now()+interval '8 hours')",(token_hash(token),user["id"]))
    response.set_cookie("session",token,httponly=True,samesite="strict",max_age=28800,
                        secure=bool(public_host))
    return {"ok":True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE digest=%s",(token_hash(request.cookies.get("session","")),))
    response.delete_cookie("session")
    return {"ok":True}


@app.get("/api/me")
def me(request: Request):
    with connect() as db:
        user = current_user(db,request)
        orgs = db.execute("""SELECT o.id,o.name,m.owner FROM organizations o JOIN memberships m
            ON o.id=m.org_id WHERE m.user_id=%s ORDER BY o.id""",(user["id"],)).fetchall()
        return {"user":user,"orgs":orgs}


@contextmanager
def scope(request, org, *, write=False):
    with connect() as db:
        user = current_user(db,request)
        member = db.execute("SELECT owner FROM memberships WHERE org_id=%s AND user_id=%s",
                            (org,user["id"])).fetchone()
        if not member:
            raise HTTPException(404,"Organization unavailable.")
        if write and not member["owner"]:
            raise HTTPException(403,"Organization owner access required.")
        yield db,user["id"],member["owner"]


@app.get("/api/org/{org}/options")
def options(org: int, request: Request):
    with scope(request,org) as (db, uid, owner):
        repos = db.execute("""SELECT id,slug,description,internal,version FROM repositories r WHERE org_id=%s
            AND (%s OR EXISTS (SELECT 1 FROM effective_access e WHERE e.repo_id=r.id AND e.user_id=%s))
            ORDER BY slug""",(org,owner,uid)).fetchall()
        members = db.execute("""SELECT u.id,u.name,u.email,m.owner FROM memberships m JOIN users u ON u.id=m.user_id
            WHERE org_id=%s AND (%s OR u.id=%s) ORDER BY name""",(org,owner,uid)).fetchall()
        roles = db.execute("SELECT code,label FROM roles ORDER BY rank").fetchall()
        grants = db.execute("""SELECT g.*,r.slug,u.name FROM grants g JOIN repositories r ON r.id=g.repo_id
            JOIN users u ON u.id=g.user_id WHERE g.org_id=%s AND (%s OR u.id=%s) ORDER BY r.slug,u.name""",
            (org,owner,uid)).fetchall()
        return dict(repos=repos,members=members,roles=roles,grants=grants)


@app.get("/api/org/{org}/review")
def review(org: int, request: Request, repo: int|None=None, member: int|None=None, role: str|None=None):
    with scope(request,org) as (db,uid,owner):
        return db.execute((ROOT/"backend/review.sql").read_text(),dict(
            org=org,uid=uid,owner=owner,repo=repo,member=member,role=role)).fetchone()


def record(db,org,actor,action,target):
    db.execute("INSERT INTO audit(org_id,actor,action,target) VALUES (%s,%s,%s,%s)",(org,actor,action,target))


class Repo(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    description: str = Field(max_length=300)
    internal: bool


@app.post("/api/org/{org}/repos",status_code=201)
def create_repo(org: int, body: Repo, request: Request):
    with scope(request,org,write=True) as (db,uid,_):
        result = db.execute("""INSERT INTO repositories(org_id,slug,description,internal)
            VALUES (%s,%s,%s,%s) RETURNING id""",(org,body.slug,body.description,body.internal)).fetchone()
        record(db,org,uid,"Created repository",body.slug)
        return result


def changed(row):
    if not row:
        raise HTTPException(409,"This record changed. Refresh and try again.")
    return row


@app.patch("/api/org/{org}/repos/{repo}")
def update_repo(org: int, repo: int, version: int, body: Repo, request: Request):
    with scope(request,org,write=True) as (db,uid,_):
        row = changed(db.execute("""UPDATE repositories SET slug=%s,description=%s,internal=%s,version=version+1
            WHERE org_id=%s AND id=%s AND version=%s RETURNING id""",
            (body.slug,body.description,body.internal,org,repo,version)).fetchone())
        record(db,org,uid,"Updated repository",body.slug)
        return row


@app.delete("/api/org/{org}/repos/{repo}")
def delete_repo(org: int, repo: int, version: int, request: Request):
    with scope(request,org,write=True) as (db,uid,_):
        row = changed(db.execute("DELETE FROM repositories WHERE org_id=%s AND id=%s AND version=%s RETURNING slug",
                                 (org,repo,version)).fetchone())
        record(db,org,uid,"Deleted repository",row["slug"])
        return row


class Grant(BaseModel):
    repo_id: int
    user_id: int
    role: str


@app.post("/api/org/{org}/grants",status_code=201)
def grant(org: int, body: Grant, request: Request):
    with scope(request,org,write=True) as (db,uid,_):
        db.execute("INSERT INTO grants(org_id,repo_id,user_id,role) VALUES (%s,%s,%s,%s)",
                   (org,body.repo_id,body.user_id,body.role))
        record(db,org,uid,"Granted "+body.role,f"repo {body.repo_id} / user {body.user_id}")
        return {"ok":True}


class ChangeRole(BaseModel):
    role: str


@app.patch("/api/org/{org}/grants/{repo}/{member}")
def edit_grant(org: int, repo: int, member: int, version: int, body: ChangeRole, request: Request):
    with scope(request,org,write=True) as (db,uid,_):
        row = changed(db.execute("""UPDATE grants SET role=%s,version=version+1
            WHERE org_id=%s AND repo_id=%s AND user_id=%s AND version=%s RETURNING role""",
            (body.role,org,repo,member,version)).fetchone())
        record(db,org,uid,"Changed role to "+body.role,f"repo {repo} / user {member}")
        return row


@app.delete("/api/org/{org}/grants/{repo}/{member}")
def revoke(org: int, repo: int, member: int, version: int, request: Request):
    with scope(request,org,write=True) as (db,uid,_):
        row = changed(db.execute("""DELETE FROM grants WHERE org_id=%s AND repo_id=%s AND user_id=%s AND version=%s
            RETURNING role""",(org,repo,member,version)).fetchone())
        record(db,org,uid,"Revoked "+row["role"],f"repo {repo} / user {member}")
        return row


app.mount("/",StaticFiles(directory=ROOT/"frontend/dist",html=True),name="workspace")
