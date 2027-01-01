const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../signaldesk/static/app.js"), "utf8");

class Element {
  constructor() {
    this.children = [];
    this.textContent = "";
    this.value = "";
    this.disabled = true;
    this.handlers = {};
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(event, handler) { this.handlers[event] = handler; }
}

function setup() {
  const elements = new Map();
  const get = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  get("lead-status-filter").value = "all";
  let leads = [];
  let detail = {};
  const context = vm.createContext({
    document: {getElementById: get, createElement: () => new Element()},
    fetch: async url => ({
      ok: true,
      json: async () => url.endsWith("/summary")
        ? {leads: {}, events: {}, tenant: "test", mode: "rules"}
        : url.includes("/leads/") ? detail : leads
    })
  });
  vm.runInContext(source, context);
  vm.runInContext('token = "test-operator"', context);
  return {
    get,
    setLeads: value => { leads = value; },
    setDetail: value => { detail = value; },
    show: id => vm.runInContext("show("+JSON.stringify(id)+")",context),
    refresh: () => vm.runInContext("refresh()", context),
    filter(status) {
      const filter = get("lead-status-filter");
      filter.value = status;
      filter.handlers.change();
    }
  };
}

const reviewedLead = {id: "review-001", status: "review", label: "warm", score: 50};
const parkedLead = {id: "parked-001", status: "parked", label: "cold", score: 5};

test("status filter displays matching rows and persists on refresh", async () => {
  const ui = setup();
  ui.setLeads([reviewedLead, parkedLead]);
  await ui.refresh();
  assert.equal(ui.get("queue-count").textContent, "Showing 2 of 2 leads");
  assert.equal(ui.get("lead-status-filter").disabled, false);
  ui.filter("review");
  assert.equal(ui.get("rows").children.length, 1);
  assert.equal(ui.get("rows").children[0].children[0].textContent, "review-0");
  assert.equal(ui.get("queue-count").textContent, "Showing 1 of 2 leads");
  ui.setLeads([reviewedLead, parkedLead, {...parkedLead, id: "parked-002"}]);
  await ui.refresh();
  assert.equal(ui.get("lead-status-filter").value, "review");
  assert.equal(ui.get("queue-count").textContent, "Showing 1 of 3 leads");
});

test("unmatched status and empty queue display different guidance", async () => {
  const ui = setup();
  ui.setLeads([reviewedLead]);
  await ui.refresh();
  ui.filter("booked");
  assert.match(ui.get("rows").children[0].children[0].textContent, /No leads match/);
  ui.setLeads([]);
  await ui.refresh();
  assert.match(ui.get("rows").children[0].children[0].textContent, /No leads yet/);
  assert.equal(ui.get("queue-count").textContent, "Showing 0 of 0 leads");
});

test("qualification details show missing signals and contact presence only", async () => {
  const ui = setup();
  ui.setDetail({status:"awaiting_reply",consent:true,score:65,
    facts:{service:"web",budget:"$6000",urgency:"unknown",authority:"unknown",intent:"purchase"},
    reasons:{service:25,budget:20,urgency:0,authority:0,intent:20},
    contact:{email:false,handle:false,phone:true},outbox:[],booking:null});
  await ui.show("lead-123");
  const nodes=ui.get("detail").children;
  assert.ok(nodes.some(n=>n.textContent==="Contact identifiers: phone (masked)"));
  assert.ok(nodes.some(n=>n.textContent==="Next clarification: urgency, authority"));
  const signals=nodes.find(n=>n.className==="qualification-signals");
  assert.equal(signals.children[0].textContent,"Qualification · 65/100");
  assert.equal(signals.children.length,6);
  ui.get("phone").value="+12025550100";
  ui.get("handle").value="prior_handle";
  ui.get("sample").onclick();
  assert.equal(ui.get("phone").value,"");
  assert.equal(ui.get("handle").value,"");
});
