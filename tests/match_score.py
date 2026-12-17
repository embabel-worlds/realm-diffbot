#!/usr/bin/env python3
"""How sure a website match must be is said in the query, and reaches Diffbot: checked against a stand-in.

No request leaves this machine and no credit is spent. The script serves a stand-in for Diffbot's
/kg/v3/enhance on PORT and asks an appliance, on which a COPY of this realm is installed with:
the server URL in apis/diffbot-kg.json pointed at http://<this host>:PORT, its token taken from a variable
holding any text, and tests/probe-types.yml copied into types/ (a door that asks about one website).

  APPLIANCE=http://127.0.0.1:8060 AUTH=user:pass PORT=3297 python3 tests/match_score.py

What the stand-in assumes about Diffbot, none of it checked against Diffbot here: enhance answers
{"data": [{"score": s, "entity": {...}}]}; it returns the match when its score is AT LEAST `threshold`; and
`threshold=0` returns the best match whatever its score.
"""
import base64, http.server, json, os, sys, threading, urllib.parse, urllib.request

PORT = int(os.environ.get("PORT", "3297"))
APP = os.environ.get("APPLIANCE", "http://127.0.0.1:8060") + "/api/v1"
AUTH = "Basic " + base64.b64encode(os.environ["AUTH"].encode()).decode()
SCORE = {"sure": 0.96, "edge": 0.7, "weak": 0.55}     # "nobody" is unknown to it
KNOWN = lambda url: SCORE.get((url or "").split("-")[0])
asked = []


class Diffbot(http.server.BaseHTTPRequestHandler):
    log_message = lambda *_: None

    def do_GET(self):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
        asked.append(q)
        score = KNOWN(q.get("url"))
        hit = score is not None and score >= float(q.get("threshold", 0)) and q.get("type") == "Organization"
        data = [{"score": score, "entity": {"id": "E-" + q["url"], "name": q["url"].split(".")[0].title() + " Ltd", "homepageUri": q["url"], "nbEmployees": 40}}] if hit else []
        raw = json.dumps({"version": 3, "hits": len(data), "data": data}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw)))
        self.end_headers(); self.wfile.write(raw)


threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Diffbot).serve_forever, daemon=True).start()
failures = 0


def match(site, where=""):
    cypher = f"MATCH (:DiffbotProbeSite {{url: '{site}'}})-[:PROBES]->(d:DiffbotOrganization) {where} RETURN d.name AS name, d.matchScore AS score, d.nbEmployees AS staff"
    req = urllib.request.Request(f"{APP}/admin/kg/execute", data=json.dumps({"cypher": cypher}).encode(), method="POST", headers={"Authorization": AUTH, "Content-Type": "application/json"})
    got = json.load(urllib.request.urlopen(req))
    return got["error"][:300] if got.get("error") else [[r["name"], r["score"], r["staff"]] for r in got.get("rows") or []]


def check(what, want, got):
    global failures
    ok = want == got
    failures += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {what}" + ("" if ok else f"\n         want {want}\n         got  {got}"))


# A website per question: an answer already read is kept for a month and serves a narrower question too,
# so the same website asked twice would show nothing of what the second question sent.
for site, floor in [(f"{s}-{n}.example", f) for n, f in enumerate((None, 0.7, 0.5)) for s in ("sure", "edge", "weak", "nobody")]:
    before, score = len(asked), KNOWN(site)
    rows = match(site, f"WHERE d.matchScore >= {floor}" if floor else "")
    want = [[site.split(".")[0].title() + " Ltd", score, 40]] if score is not None and score >= (floor or 0) else []
    check(f"{site}, {'any score' if floor is None else 'matchScore >= ' + str(floor)}: {'the match, with its score' if want else 'no match'}", want, rows)
    sent = [(a.get("type"), float(a.get("threshold", -1))) for a in asked[before:] if a.get("url") == site]
    check("  ...and Diffbot was asked for an Organization at that threshold", [("Organization", float(floor or 0))], sent)
print("FAILED" if failures else "ALL OK")
sys.exit(1 if failures else 0)
