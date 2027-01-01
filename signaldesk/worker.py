"""Separate durable worker. Restarting resumes accepted events."""
import argparse
import logging
import time
from .config import Settings
from .service import Service

def drain_once(service):
    work=False
    for tenant in service.settings.tokens:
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
    while True:
        try:
            work=drain_once(svc)
            if args.once and not work: return
            if not work: time.sleep(.5)
        except Exception as exc:
            logging.error("Worker cycle error: %s",type(exc).__name__)
            if args.once: raise
            time.sleep(2)

if __name__=="__main__": main()
