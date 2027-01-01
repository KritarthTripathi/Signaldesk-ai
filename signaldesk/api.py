"""Authenticated FastAPI edge; background work is intentionally a separate process."""
import hmac
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .config import Settings
from .domain import LeadEvent
from .service import Service, Conflict, Missing, SLOTS

class Booking(BaseModel):
    slot: Literal["demo-morning","demo-afternoon"]

def create_app(settings=None):
    settings=settings or Settings.from_env()
    svc=Service(settings)
    @asynccontextmanager
    async def lifespan(app):
        svc.init()
        yield
    app=FastAPI(title="SignalDesk AI",version="0.1.0",lifespan=lifespan)
    app.state.service=svc
    @app.middleware("http")
    async def security(request:Request,call_next):
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Frame-Options"]="DENY"
        if not request.url.path.startswith(("/docs","/redoc")):
            response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        return response
    @app.exception_handler(Conflict)
    async def conflict(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=409)
    @app.exception_handler(Missing)
    async def missing(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=404)
    def auth(authorization: Annotated[str | None,Header()]=None):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401,"Bearer token required",headers={"WWW-Authenticate":"Bearer"})
        key=authorization[7:].encode()
        match=None
        for tenant,roles in settings.tokens.items():
            for role,expected in roles.items():
                if hmac.compare_digest(key,expected.encode()): match=(tenant,role)
        if not match: raise HTTPException(401,"Invalid token")
        return match
    def operator(principal=Depends(auth)):
        if principal[1]!="operator": raise HTTPException(403,"Operator permission required")
        return principal[0]
    def intake(principal=Depends(auth)):
        return principal[0]
    static=Path(__file__).with_name("static")
    app.mount("/assets",StaticFiles(directory=static),name="assets")
    @app.get("/",include_in_schema=False)
    def index(): return FileResponse(static/"index.html")
    @app.get("/health")
    def health(): return {"status":"ok","delivery":"simulation-only"}
    @app.get("/ready")
    def ready():
        try:
            with svc.db.tx() as c: svc.db.one(c,"SELECT COUNT(*) AS n FROM tenants")
            return {"database":"ready"}
        except Exception:
            raise HTTPException(503,"Database unavailable")
    @app.post("/v1/events",status_code=202)
    def submit(event:LeadEvent,tenant=Depends(intake)): return svc.submit(tenant,event)
    @app.get("/v1/events/{channel}/{event_id}")
    def event(channel:Literal["website","instagram"],event_id:str,tenant=Depends(operator)): return svc.event(tenant,channel,event_id)
    @app.get("/v1/leads")
    def leads(limit:int=Query(100,ge=1,le=200),tenant=Depends(operator)): return svc.list_leads(tenant,limit)
    @app.get("/v1/leads/{lid}")
    def detail(lid:str,tenant=Depends(operator)): return svc.detail(tenant,lid)
    @app.post("/v1/leads/{lid}/book")
    def book(lid:str,booking:Booking,tenant=Depends(operator)): return svc.book(tenant,lid,booking.slot)
    @app.post("/v1/leads/{lid}/park")
    def park(lid:str,tenant=Depends(operator)): return svc.park(tenant,lid)
    @app.get("/v1/summary")
    def summary(tenant=Depends(operator)): return {**svc.summary(tenant),"slots":SLOTS,"tenant":tenant}
    @app.get("/v1/audit")
    def audit(tenant=Depends(operator)): return svc.audit(tenant)
    return app
