#!/usr/bin/env python3
"""The gatekeeper for docs/data/ideas.json. Nothing reaches the site except through here.

  python3 scripts/ideas.py add new.json          check one idea (or a list) and add it
  python3 scripts/ideas.py reject no.json        log ideas turned down: [{"name", "why", "url"}]
  python3 scripts/ideas.py ran COUNT "note"      record that today's check happened
  python3 scripts/ideas.py check                 check the whole file
  python3 scripts/ideas.py known                 list names already published or turned down
"""
import datetime, html, ipaddress, json, math, os, re, socket, sys, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "docs", "data", "ideas.json")
try:
    from zoneinfo import ZoneInfo
    TODAY = datetime.datetime.now(ZoneInfo("America/Detroit")).date().isoformat()
except Exception:
    TODAY = datetime.date.today().isoformat()

MAX_PER_DAY = 2
KINDS = ["Course", "Data", "Documents", "Service", "Software", "Website"]
RATED = ["feasible", "virtual", "automated", "scalable"]
WEIGHTS = {"feasible": .30, "revenue": .20, "automated": .20, "scalable": .15, "virtual": .15}
MONEY_PROOF = {"verified", "reported", "price"}
PROOF = MONEY_PROOF | {"official", "context"}
TEXT = {"name": 70, "line": 170, "buyer": 320, "ai": 420, "you": 420, "price": 200,
        "startCost": 120, "firstSale": 140, "risk": 480}
# Ideas everybody already lists. An idea whose name or line matches is refused.
TIRED = [r"\bai (automation )?agency\b", r"\bchatbots?\b", r"\breceptionist\b", r"\bdropship", r"\bprint[- ]on[- ]demand\b",
         r"\bfaceless\b", r"\broblox\b", r"\bprompt (pack|library|market)", r"\bnotion templates?\b", r"\bheadshots?\b",
         r"\b(build|sell|make|design)\w* (ai )?(websites|landing pages)\b", r"\bai influencer\b", r"\bsocial media manage",
         r"\bblog writing\b", r"\bseo (agency|content)\b", r"\bresume (writer|builder)\b", r"\bcrypto\b", r"\btrading bot\b",
         r"\baffiliate (site|blog)", r"\bai (e-?books?|art)\b", r"\bkdp\b"]
STOP = set("a an and for of one the to with that by from in on your it big".split())


def load():
    with open(FILE) as f:
        return json.load(f)


def save(d):
    tmp = FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, FILE)


def words(s):
    return {w.rstrip("s") for w in re.findall(r"[a-z]+", s.lower())} - STOP


def alike(a, b):
    a, b = words(a), words(b)
    return len(a & b) / max(1, min(len(a), len(b)))


def finish(i):
    """Work out the numbers here so nobody can get the sums wrong."""
    m = i["money"]
    m["low"], m["high"] = round(m["lowQty"] * m["each"]), round(m["highQty"] * m["each"])
    mid = (m["low"] + m["high"]) / 2
    i["scores"]["revenue"] = max(1, min(10, round(1.7 * math.log2(max(mid, 1) / 150))))
    i["overall"] = round(sum(i["scores"][k] * w for k, w in WEIGHTS.items()), 1)
    return i


def problems(i):
    """Everything wrong with an idea that can be told without the internet."""
    out = []
    if not isinstance(i, dict):
        return ["an idea must be an object"]
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(i.get("id", ""))):
        out.append("id must be lowercase-words-with-hyphens")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(i.get("added", TODAY))):
        out.append("added must be YYYY-MM-DD")
    for k, n in TEXT.items():
        v = i.get(k)
        if not isinstance(v, str) or not v.strip():
            out.append(f"{k} is missing")
        elif len(v) > n:
            out.append(f"{k} is {len(v)} characters, the limit is {n}")
    if i.get("kind") not in KINDS:
        out.append("kind must be one of " + ", ".join(KINDS))
    if i.get("strength") not in ("strong", "some", "thin"):
        out.append("strength must be strong, some or thin")
    steps = i.get("steps")
    if not (isinstance(steps, list) and len(steps) == 3 and all(isinstance(s, str) and s.strip() for s in steps)):
        out.append("steps must be exactly 3 sentences")
    for k in RATED:
        s = (i.get("scores") or {}).get(k)
        if not (isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 10):
            out.append(f"scores.{k} must be a whole number from 1 to 10")
        if not str((i.get("why") or {}).get(k, "")).strip():
            out.append(f"why.{k} is missing")
    m = i.get("money") or {}
    nums = [m.get(k) for k in ("lowQty", "highQty", "each")]
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0 for n in nums):
        out.append("money needs lowQty, highQty and each, all above 0")
    elif not nums[0] < nums[1]:
        out.append("money.lowQty must be smaller than money.highQty")
    elif nums[1] * nums[2] > 15000:
        out.append("money: over $15,000 a month is not believable for one person in the first year")
    if not str(m.get("unit", "")).strip():
        out.append("money.unit is missing, for example 'course sales'")
    proof = i.get("proof")
    if not isinstance(proof, list) or len(proof) < 2:
        out.append("at least 2 pieces of proof are needed")
    else:
        for n, p in enumerate(proof, 1):
            if not isinstance(p, dict) or not all(str(p.get(k, "")).strip() for k in ("claim", "url", "source", "type")):
                out.append(f"proof {n} needs claim, url, source and type")
                continue
            if p["type"] not in PROOF:
                out.append(f"proof {n}: type must be one of " + ", ".join(sorted(PROOF)))
            if urlparse(p["url"]).scheme != "https" or not urlparse(p["url"]).netloc:
                out.append(f"proof {n}: url must start with https://")
        good = [p for p in proof if isinstance(p, dict)]
        if len({urlparse(str(p.get("url", ""))).netloc.removeprefix("www.") for p in good}) < 2:
            out.append("proof must come from at least 2 different sites")
        if not any(p.get("type") in MONEY_PROOF for p in good):
            out.append("no proof that anyone pays: needs one of type verified, reported or price")
        if i.get("strength") == "strong" and not any(p.get("type") in ("verified", "reported") for p in good):
            out.append("strength 'strong' needs a business with verified or reported revenue")
    blurb = f"{i.get('name', '')} {i.get('line', '')}"
    out += [f"too common: matches {t}" for t in TIRED if re.search(t, blurb, re.I)]
    return out


def clashes(i, d):
    out = []
    for o in d["ideas"]:
        if o["id"] == i["id"] or alike(o["name"], i["name"]) >= .6:
            out.append(f"already published as '{o['name']}'")
    for o in d["rejected"]:
        if alike(o["name"], i["name"]) >= .75:
            out.append(f"already turned down: '{o['name']}' ({o['why']})")
    return out


def public(url):
    """Refuse anything but https to a public address, so a link cannot reach a private machine."""
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname or u.port not in (None, 443):
        raise ValueError("only ordinary https links are allowed")
    for a in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(a[4][0].split("%")[0]).is_global:
            raise ValueError("the link points to a private address")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def page(url):
    public(url)
    q = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; idea-radar/1.0)"})
    with urllib.request.build_opener(SafeRedirect).open(q, timeout=20) as r:
        raw = r.read(4_000_000)
    if raw[:5] == b"%PDF-":
        return None
    s = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", raw.decode("utf-8", "ignore"))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))


def open_proof(p):
    """(problem, warning). The page must open and contain the words in `find`."""
    try:
        s = page(p["url"])
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            return None, f"{p['url']} refuses scripts ({e.code}); make sure you read it another way"
        return f"{p['url']} does not open ({e.code})", None
    except Exception as e:
        return f"{p['url']} does not open ({e})", None
    if s is None:
        return None, f"{p['url']} is a PDF; its words were not checked"
    want = re.sub(r"\s+", " ", str(p.get("find", ""))).strip()
    if not want:
        return f"{p['url']}: add `find`, a few words copied from the page that back up the claim", None
    if want.lower() not in s.lower():
        return f"{p['url']}: the page does not contain '{want}'", None
    return None, None


def add(path, seed=False):
    d = load()
    with open(path) as f:
        new = json.load(f)
    new = new if isinstance(new, list) else [new]
    today = sum(1 for i in d["ideas"] if i["added"] == TODAY and not i.get("seed"))
    if not seed and today + len(new) > MAX_PER_DAY:
        print(f"refused: {today} added today already, the limit is {MAX_PER_DAY} a day")
        return 1
    bad = 0
    for i in new:
        errs = problems(i)
        if not errs:
            errs = clashes(i, d)
        warns = []
        if not errs:
            with ThreadPoolExecutor(6) as pool:
                for e, w in pool.map(open_proof, i["proof"]):
                    errs += [e] if e else []
                    warns += [w] if w else []
            if len(warns) == len(i["proof"]):
                errs.append("not one proof page could be checked; use at least one that opens")
        label = i.get("name", "?") if isinstance(i, dict) else "?"
        for w in warns:
            print(f"  note: {label}: {w}")
        if errs:
            bad += 1
            print(f"refused: {label}")
            for e in errs:
                print("  -", e)
            continue
        i.setdefault("added", TODAY)
        if seed:
            i["seed"] = True
        d["ideas"].append(finish(i))
        print(f"added: {label}  overall {i['overall']}  ${i['money']['low']:,} to ${i['money']['high']:,} a month")
    save(d)
    return 1 if bad else 0


def reject(path):
    d = load()
    with open(path) as f:
        new = json.load(f)
    for r in new if isinstance(new, list) else [new]:
        name, why, url = (str(r.get(k, "")).strip() for k in ("name", "why", "url"))
        if not name or not why or len(name) > 90 or len(why) > 300 or (url and not url.startswith("https://")):
            print(f"refused: {name or '?'}: needs a name, a reason under 300 characters, and an https url if any")
            return 1
        if any(alike(o["name"], name) >= .75 for o in d["rejected"]):
            print(f"already on the list: {name}")
            continue
        d["rejected"].insert(0, {"name": name, "why": why, "date": TODAY, **({"url": url} if url else {})})
        print(f"logged: {name}")
    save(d)
    return 0


def check():
    d = load()
    out, ids = [], set()
    for i in d["ideas"]:
        errs = problems(i)
        if i.get("id") in ids:
            errs.append("id used twice")
        ids.add(i.get("id"))
        if not errs and finish(json.loads(json.dumps(i))) != i:
            errs.append("saved sums or scores are out of date")
        out += [f"{i.get('name')}: {e}" for e in errs]
    for r in d["rejected"]:
        if not (r.get("name") and r.get("why") and r.get("date")):
            out.append(f"turned-down entry is incomplete: {r}")
    print("\n".join(out) or f"ok: {len(d['ideas'])} ideas, {len(d['rejected'])} turned down, last checked {d['lastRun']['date']}")
    return 1 if out else 0


def main(a):
    if a[:1] == ["add"] and len(a) in (2, 3):
        return add(a[1], seed="--seed" in a)
    if a[:1] == ["reject"] and len(a) == 2:
        return reject(a[1])
    if a[:1] == ["ran"] and len(a) == 3 and a[1].isdigit():
        d = load()
        d["lastRun"] = {"date": TODAY, "read": int(a[1]), "note": a[2][:200]}
        save(d)
        return 0
    if a == ["check"]:
        return check()
    if a == ["known"]:
        d = load()
        print("PUBLISHED\n" + "\n".join(f"- {i['name']}: {i['line']}" for i in d["ideas"]))
        print("TURNED DOWN\n" + "\n".join(f"- {r['name']}: {r['why']}" for r in d["rejected"]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
