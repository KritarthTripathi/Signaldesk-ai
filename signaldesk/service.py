"""Durable intake, leased processing, policy decisions and a sandbox outbox."""
import json
import time
import uuid
from .config import Settings
from .domain import LeadEvent, Facts, guard, decide, merge_qualification
from .extraction import extract
from .store import DB, canonical, checksum

SLOTS = ("demo-morning", "demo-afternoon")
QUALIFICATION_WINDOW_HOURS = 24
class Conflict(Exception): pass
class Missing(Exception): pass

class Service:
    def __init__(self, settings: Settings, transport=None):
        self.settings = settings
        self.db = DB(settings.db)
        self.transport = transport

    def init(self):
        self.db.init(self.settings.tokens)

    def submit(self, tenant, event: LeadEvent):
        payload = event.model_dump(exclude={"phone"} if event.phone is None else set())  # preserve legacy replay digests
        digest = checksum(payload)
        with self.db.tx(tenant, write=True) as c:
            row = self.db.one(c, "SELECT digest,status,result FROM events WHERE tenant=? AND channel=? AND event_id=?",
                              (tenant,event.channel,event.event_id))
            if row:
                if row["digest"] != digest: raise Conflict("Event key already used with a different payload")
                return {"status": row["status"], "replay": True, "result": json.loads(row["result"]) if row["result"] else None}
            now = time.time()
            self.db.execute(c, """INSERT INTO events(tenant,channel,event_id,digest,payload,status,created,available)
                                 VALUES(?,?,?,?,?,?,?,?)""",
                            (tenant,event.channel,event.event_id,digest,canonical(payload),"queued",now,now))
            self.db.audit(c,tenant,"event.accepted",{"channel":event.channel,"event_ref":checksum([event.channel,event.event_id])})
        return {"status":"queued","replay":False,"result":None}

    def event(self, tenant, channel, event_id):
        with self.db.tx(tenant) as c:
            row = self.db.one(c, """SELECT status,attempts,result FROM events WHERE tenant=? AND channel=? AND event_id=?""",
                              (tenant,channel,event_id))
        if not row: raise Missing("Event not found")
        row["result"] = json.loads(row["result"]) if row["result"] else None
        return row

    def claim(self, tenant):
        now = time.time()
        with self.db.tx(tenant, write=True) as c:
            # One in-flight event per tenant maintains deterministic identity/consent order.
            row = self.db.one(c, """SELECT * FROM events WHERE tenant=? AND status IN ('queued','processing')
                                   ORDER BY created,channel,event_id LIMIT 1""", (tenant,))
            if not row: return None
            if row["status"] == "processing" and row["lease_until"] > now: return None
            if row["available"] > now: return None
            key = (tenant,row["channel"],row["event_id"])
            if row["attempts"] >= self.settings.max_attempts:
                self.db.execute(c, """UPDATE events SET status='dead',lease_token=NULL,lease_until=NULL,result=?
                                      WHERE tenant=? AND channel=? AND event_id=?""",
                                (canonical({"reason":"attempts_exhausted"}),*key))
                self.db.audit(c,tenant,"event.dead",{"event_ref":row["digest"]})
                return None
            token = uuid.uuid4().hex
            self.db.execute(c, """UPDATE events SET status='processing',attempts=attempts+1,lease_token=?,lease_until=?
                                  WHERE tenant=? AND channel=? AND event_id=?""",
                            (token,now+self.settings.lease_seconds,*key))
            return {**row,"lease_token":token,"attempts":row["attempts"]+1}

    def fail(self, tenant, row, reason):
        with self.db.tx(tenant,write=True) as c:
            state = "dead" if row["attempts"] >= self.settings.max_attempts else "queued"
            changed = self.db.execute(c, """UPDATE events SET status=?,available=?,lease_token=NULL,lease_until=NULL,result=?
                WHERE tenant=? AND channel=? AND event_id=? AND status='processing' AND lease_token=?""",
                (state,time.time()+2**row["attempts"],canonical({"reason":reason}),tenant,row["channel"],row["event_id"],row["lease_token"])).rowcount
            if changed:
                self.db.audit(c,tenant,"event."+state,{"event_ref":row["digest"],"reason":reason})

    def process_one(self, tenant):
        row = self.claim(tenant)
        if not row: return False
        try:
            event = LeadEvent.model_validate_json(row["payload"])
            issue = guard(event.message)
            with self.db.tx(tenant) as c:
                matched = {r["lead_id"] for identity in event.identities()
                           if (r := self.db.one(c,"SELECT lead_id FROM identities WHERE tenant=? AND identity=?",(tenant,identity)))}
                if issue != "opt_out":
                    if len(matched)>1:
                        issue="identity_collision"
                    elif matched:
                        prior=self.db.one(c,"SELECT status FROM leads WHERE tenant=? AND id=?",(tenant,next(iter(matched))))
                        if prior["status"]=="opted_out": issue="opt_out"
            # Safety/consent checks precede any remote provider call.
            if issue or not event.consent:
                from .domain import rule_extract, redact
                facts, meta = rule_extract(redact(event.message)), {"mode":"rules","status":"guarded","attempts":0}
            else:
                facts, meta = extract(event.message,self.settings,transport=self.transport)
            if meta["status"] == "failed": issue = "provider_failure"
            self.finish(tenant,row,event,facts,meta,issue)
        except Exception as exc:
            self.fail(tenant,row,type(exc).__name__)
        return True

    def finish(self, tenant, row, event, facts, meta, issue):
        with self.db.tx(tenant,write=True) as c:
            current = self.db.one(c, """SELECT status,lease_token,lease_until FROM events
                WHERE tenant=? AND channel=? AND event_id=?""",(tenant,event.channel,event.event_id))
            if (not current or current["status"] != "processing" or current["lease_token"] != row["lease_token"]
                    or current["lease_until"] <= time.time()):
                return False
            matched = {r["lead_id"] for identity in event.identities()
                       if (r := self.db.one(c,"SELECT lead_id FROM identities WHERE tenant=? AND identity=?",(tenant,identity)))}
            if len(matched)>1:
                if issue=="opt_out":
                    for lid in matched: self.suppress(c,tenant,lid)
                # Never merge conflicting owners; no message or model-selected action.
                result = {"route":"review","reason":"identity_collision","lead_id":None}
            else:
                lid = next(iter(matched),uuid.uuid4().hex)
                lead = self.db.one(c,"SELECT * FROM leads WHERE tenant=? AND id=?",(tenant,lid))
                consent = event.consent
                qualification = {"mode": "fresh", "carried": [], "updated": []}
                if (lead and lead["status"] == "awaiting_reply" and lead["consent"] and consent and not issue
                        and lead["updated"] > time.time() - QUALIFICATION_WINDOW_HOURS * 3600):
                    previous = Facts.model_validate({**json.loads(lead["facts"]), "evidence": []})
                    facts, qualification = merge_qualification(previous, facts, event.message)
                label,score,status,weights = decide(facts,consent,issue)
                if lead and lead["status"]=="opted_out":
                    status,consent="opted_out",False
                if status=="opted_out": consent=False
                # A confirmed simulated booking is terminal until an opt-out.
                if lead and lead["status"]=="booked" and consent and not issue:
                    status="booked"
                email = (lead["email"] if lead else None) or event.email
                handle = (lead["handle"] if lead else None) or event.handle
                self.db.execute(c, """INSERT INTO leads VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(tenant,id) DO UPDATE SET email=excluded.email,handle=excluded.handle,
                   consent=excluded.consent,status=excluded.status,label=excluded.label,
                   score=excluded.score,facts=excluded.facts,reasons=excluded.reasons,updated=excluded.updated""",
                   (tenant,lid,email,handle,int(consent),status,label,score,canonical(facts.model_dump(exclude={"evidence"})),canonical(weights),time.time()))
                for identity in event.identities():
                    self.db.execute(c,"INSERT INTO identities VALUES(?,?,?) ON CONFLICT(tenant,identity) DO NOTHING",(tenant,identity,lid))
                # A new state supersedes unsent work. The per-lead cap includes every
                # simulated delivery, so replays or requalification cannot spam.
                self.cancel_pending(c,tenant,lid)
                if status in {"booking_offered","awaiting_reply"}:
                    self.enqueue(c,tenant,lid,"booking_offer" if status=="booking_offered" else "clarification",row["digest"])
                if status=="opted_out": self.suppress(c,tenant,lid)
                result={"route":status,"lead_id":lid,"label":label,"score":score,"extraction":meta,"qualification":qualification}
            self.db.execute(c,"""UPDATE events SET status='done',result=?,lease_token=NULL,lease_until=NULL
                WHERE tenant=? AND channel=? AND event_id=?""",(canonical(result),tenant,event.channel,event.event_id))
            self.db.audit(c,tenant,"event.processed",{"event_ref":row["digest"],"route":result["route"],"lead_id":result["lead_id"],"qualification":result.get("qualification",{"mode":"guarded"})})
        return True

    def cancel_pending(self,c,tenant,lid):
        self.db.execute(c,"UPDATE outbox SET status='cancelled' WHERE tenant=? AND lead_id=? AND status='pending'",(tenant,lid))

    def suppress(self,c,tenant,lid):
        self.cancel_pending(c,tenant,lid)
        self.db.execute(c,"UPDATE leads SET consent=0,status='opted_out',updated=? WHERE tenant=? AND id=?",(time.time(),tenant,lid))
        self.db.audit(c,tenant,"lead.suppressed",{"lead_id":lid})

    def enqueue(self,c,tenant,lid,kind,ref):
        count=self.db.one(c,"SELECT COUNT(*) AS n FROM outbox WHERE tenant=? AND lead_id=? AND status IN ('pending','simulated')",(tenant,lid))["n"]
        if count>=2: return False
        if self.db.one(c,"SELECT id FROM outbox WHERE tenant=? AND lead_id=? AND kind=? AND status='simulated'",(tenant,lid,kind)): return False
        oid=checksum([lid,kind,ref])
        self.db.execute(c,"INSERT INTO outbox(tenant,id,lead_id,kind,status,available) VALUES(?,?,?,?,?,?) ON CONFLICT(tenant,id) DO NOTHING",
                        (tenant,oid,lid,kind,"pending",time.time()))
        return True

    def deliver_one(self,tenant):
        # Simulation is a database-only side effect and atomic with delivery state.
        # A real adapter must be a separate lease/idempotency/reconciliation workflow.
        with self.db.tx(tenant,write=True) as c:
            row=self.db.one(c,"SELECT * FROM outbox WHERE tenant=? AND status='pending' AND available<=? ORDER BY available,id LIMIT 1",(tenant,time.time()))
            if not row: return False
            lead=self.db.one(c,"SELECT consent,status FROM leads WHERE tenant=? AND id=?",(tenant,row["lead_id"]))
            status="simulated" if lead["consent"] and lead["status"] not in {"opted_out","review","parked"} else "cancelled"
            # Do not dispatch while an earlier queued input could withdraw consent.
            pending=self.db.one(c,"SELECT event_id FROM events WHERE tenant=? AND status IN ('queued','processing') LIMIT 1",(tenant,))
            if pending and status=="simulated": return False
            self.db.execute(c,"UPDATE outbox SET status=?,attempts=attempts+1 WHERE tenant=? AND id=?",(status,tenant,row["id"]))
            self.db.audit(c,tenant,"outbox."+status,{"lead_id":row["lead_id"],"kind":row["kind"]})
            return True

    def list_leads(self,tenant,limit=100):
        with self.db.tx(tenant) as c:
            return self.db.all(c,"SELECT id,status,label,score,consent,updated FROM leads WHERE tenant=? ORDER BY updated DESC LIMIT ?",(tenant,limit))

    def detail(self,tenant,lid):
        with self.db.tx(tenant) as c:
            lead=self.db.one(c,"SELECT * FROM leads WHERE tenant=? AND id=?",(tenant,lid))
            if not lead: raise Missing("Lead not found")
            for k in ("facts","reasons"): lead[k]=json.loads(lead[k])
            # No raw contacts returned from read APIs; only presence.
            lead["contact"]={"email":bool(lead.pop("email")),"handle":bool(lead.pop("handle")),
                             "phone":bool(self.db.one(c,"SELECT identity FROM identities WHERE tenant=? AND lead_id=? AND identity LIKE ? LIMIT 1",(tenant,lid,"phone:%")))}
            lead["outbox"]=self.db.all(c,"SELECT kind,status,attempts FROM outbox WHERE tenant=? AND lead_id=?",(tenant,lid))
            lead["booking"]=self.db.one(c,"SELECT slot FROM bookings WHERE tenant=? AND lead_id=?",(tenant,lid))
        return lead

    def book(self,tenant,lid,slot):
        if slot not in SLOTS: raise Conflict("Unknown demo slot")
        with self.db.tx(tenant,write=True) as c:
            lead=self.db.one(c,"SELECT * FROM leads WHERE tenant=? AND id=?",(tenant,lid))
            if not lead: raise Missing("Lead not found")
            if not lead["consent"] or lead["status"] not in {"booking_offered","booked"}: raise Conflict("Lead is not eligible")
            if self.db.one(c,"SELECT event_id FROM events WHERE tenant=? AND status IN ('queued','processing') LIMIT 1",(tenant,)):
                raise Conflict("Wait for pending intake before booking")
            prior=self.db.one(c,"SELECT slot FROM bookings WHERE tenant=? AND lead_id=?",(tenant,lid))
            if prior:
                if prior["slot"]!=slot: raise Conflict("Lead already booked")
                return {"slot":slot,"simulated":True,"replay":True}
            if self.db.one(c,"SELECT lead_id FROM bookings WHERE tenant=? AND slot=?",(tenant,slot)):
                raise Conflict("Demo slot unavailable")
            self.db.execute(c,"INSERT INTO bookings VALUES(?,?,?)",(tenant,lid,slot))
            self.db.execute(c,"UPDATE leads SET status='booked',updated=? WHERE tenant=? AND id=?",(time.time(),tenant,lid))
            self.cancel_pending(c,tenant,lid)
            self.enqueue(c,tenant,lid,"booking_confirmation",slot)
            self.db.audit(c,tenant,"booking.recorded",{"lead_id":lid,"slot":slot})
            return {"slot":slot,"simulated":True,"replay":False}

    def park(self,tenant,lid):
        with self.db.tx(tenant,write=True) as c:
            lead=self.db.one(c,"SELECT status FROM leads WHERE tenant=? AND id=?",(tenant,lid))
            if not lead: raise Missing("Lead not found")
            if lead["status"] not in {"review","awaiting_reply","parked"}: raise Conflict("Cannot park current state")
            self.cancel_pending(c,tenant,lid)
            self.db.execute(c,"UPDATE leads SET status='parked',updated=? WHERE tenant=? AND id=?",(time.time(),tenant,lid))
            self.db.audit(c,tenant,"review.parked",{"lead_id":lid})
            return {"status":"parked"}

    def expire(self,tenant,hours=QUALIFICATION_WINDOW_HOURS):
        with self.db.tx(tenant,write=True) as c:
            rows=self.db.all(c,"SELECT id FROM leads WHERE tenant=? AND status='awaiting_reply' AND updated<=?",(tenant,time.time()-hours*3600))
            for row in rows:
                self.cancel_pending(c,tenant,row["id"])
                self.db.execute(c,"UPDATE leads SET status='parked',updated=? WHERE tenant=? AND id=?",(time.time(),tenant,row["id"]))
                self.db.audit(c,tenant,"lead.expired",{"lead_id":row["id"]})
        return len(rows)

    def summary(self,tenant):
        with self.db.tx(tenant) as c:
            def counts(table):
                return {r["status"]:r["n"] for r in self.db.all(c,f"SELECT status,COUNT(*) AS n FROM {table} WHERE tenant=? GROUP BY status",(tenant,))}
            return {"leads":counts("leads"),"events":counts("events"),"outbox":counts("outbox"),"mode":self.settings.mode,"delivery":"simulated"}

    def audit(self,tenant):
        rows=self.db.audit_rows(tenant)
        chain=self.db.verify_rows(tenant,rows)
        # Return the most recent 100 entries from the same snapshot. Keep
        # the original serialized data intact until hashing is complete.
        recent=[{**r,"data":json.loads(r["data"])} for r in reversed(rows[-100:])]
        return {"chain":chain,"entries":recent}
