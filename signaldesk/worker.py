"""Separate durable worker. Restarting resumes accepted events."""
import argparse
import logging
import time
from .config import Settings
from .service import Service

def drain_once(service, start=0):
    work=False
    tenants=tuple(service.settings.tokens)
    start %= max(1, len(tenants))
    for tenant in tenants[start:] + tenants[:start]:
        work=service.process_one(tenant) or work
        work=service.deliver_one(tenant) or work
        work=bool(service.expire(tenant)) or work
    return work

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--once",action="store_true",help="Process currently ready work and exit")
    args=p.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    svc=Service(Settings.from_env());svc.init()
    logging.info("SignalDesk worker ready; no live outbound delivery")
    start=0
    while True:
        try:
            work=drain_once(svc, start)
            if args.once and not work: return
            if not work: time.sleep(.5)
        except Exception as exc:
            logging.error("Worker cycle error: %s",type(exc).__name__)
            if args.once: raise
            time.sleep(2)
        finally:
            # Rotate even after a failed cycle so a failing first tenant cannot
            # indefinitely prevent later tenants from getting a turn.
            start=(start+1) % max(1, len(svc.settings.tokens))

if __name__=="__main__": main()
