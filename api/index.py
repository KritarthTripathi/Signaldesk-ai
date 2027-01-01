"""Vercel ASGI entry point. Requires managed PostgreSQL and external worker."""
import os
from signaldesk.api import create_app
if not os.environ.get("SIGNALDESK_DB","").startswith(("postgres://","postgresql://")):
    raise RuntimeError("Serverless deployment requires PostgreSQL")
app=create_app()
