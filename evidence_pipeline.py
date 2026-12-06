"""Publication search -> merge -> deduplicate -> validate, for Intuitive's Ion robotic bronchoscopy system.
Sources: PubMed (NCBI E-utilities) and Europe PMC REST API. Public data only.
Run: python evidence_pipeline.py   (writes outputs/)"""
import json, re, time, csv, os, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from difflib import SequenceMatcher

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs"); os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "evidence-pipeline-demo/0.1 (student project)"}
def get(url):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        except Exception:
            time.sleep(3 * (i + 1))
    raise RuntimeError(url)

# ---------- 1. search ----------
PUBMED_Q = '(("Ion"[tiab] OR "shape-sensing"[tiab]) AND (robot*[tiab]) AND (bronchoscop*[tiab] OR "lung nodule"[tiab] OR "pulmonary nodule"[tiab])) AND 2018:2026[dp]'
EPMC_Q = '(TITLE_ABS:"robotic bronchoscopy" OR TITLE_ABS:"shape-sensing robotic" OR (TITLE_ABS:"Ion" AND TITLE_ABS:"robotic")) AND PUB_YEAR:[2018 TO 2026]'

def pubmed():
    ids = json.loads(get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "term": PUBMED_Q, "retmax": 5000, "retmode": "json"})))["esearchresult"]["idlist"]
    recs = []
    for i in range(0, len(ids), 200):
        x = ET.fromstring(get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids[i:i + 200]), "retmode": "xml"})))
        for a in x.findall(".//PubmedArticle"):
            doi = next((e.text for e in a.findall(".//ArticleId") if e.get("IdType") == "doi"), None)
            recs.append({"source": "pubmed", "pmid": a.findtext(".//PMID"), "doi": (doi or "").lower() or None,
                         "title": "".join(a.find(".//ArticleTitle").itertext()) if a.find(".//ArticleTitle") is not None else "",
                         "abstract": " ".join("".join(t.itertext()) for t in a.findall(".//AbstractText")),
                         "year": a.findtext(".//PubDate/Year") or (a.findtext(".//PubDate/MedlineDate") or "")[:4],
                         "journal": a.findtext(".//Journal/ISOAbbreviation") or ""})
        time.sleep(0.4)
    return recs

def europepmc():
    recs, cursor = [], "*"
    while True:
        r = json.loads(get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode({"query": EPMC_Q, "format": "json", "pageSize": 1000, "resultType": "core", "cursorMark": cursor})))
        for a in r.get("resultList", {}).get("result", []):
            recs.append({"source": "europepmc:" + a.get("source", ""), "pmid": a.get("pmid"), "doi": (a.get("doi") or "").lower() or None,
                         "title": a.get("title", ""), "abstract": a.get("abstractText", "") or "", "year": a.get("pubYear", ""),
                         "journal": (a.get("journalInfo") or {}).get("journal", {}).get("isoabbreviation", "") or a.get("bookOrReportDetails", {}).get("publisher", "") if isinstance(a.get("bookOrReportDetails"), dict) else (a.get("journalInfo") or {}).get("journal", {}).get("isoabbreviation", "")})
        nxt = r.get("nextCursorMark")
        if not nxt or nxt == cursor or not r.get("resultList", {}).get("result"): break
        cursor = nxt; time.sleep(0.3)
    return recs

# ---------- 2. deduplicate ----------
def norm_title(t): return re.sub(r"[^a-z0-9 ]", "", re.sub(r"<[^>]+>", "", (t or "").lower())).strip()

def dedup(recs):
    parent = list(range(len(recs)))
    def find(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    def union(i, j, why):
        a, b = find(i), find(j)
        if a != b: parent[b] = a; reasons[why] += 1
    reasons = {"pmid": 0, "doi": 0, "exact_title": 0, "fuzzy_title": 0}
    for key in ("pmid", "doi"):
        seen = {}
        for i, r in enumerate(recs):
            k = r.get(key)
            if k: (union(seen[k], i, key) if k in seen else seen.__setitem__(k, i))
    seen = {}
    for i, r in enumerate(recs):
        k = norm_title(r["title"])
        if len(k) > 20: (union(seen[k], i, "exact_title") if k in seen else seen.__setitem__(k, i))
    # fuzzy: block on first 3 title words + year to avoid O(n^2)
    blocks = {}
    for i, r in enumerate(recs):
        w = norm_title(r["title"]).split()
        blocks.setdefault((" ".join(w[:3]), str(r["year"])), []).append(i)
    fuzzy_pairs = []
    for idx in blocks.values():
        for a in range(len(idx)):
            for b in range(a + 1, len(idx)):
                i, j = idx[a], idx[b]
                if find(i) == find(j): continue
                s = SequenceMatcher(None, norm_title(recs[i]["title"]), norm_title(recs[j]["title"])).ratio()
                if s >= 0.92: union(i, j, "fuzzy_title"); fuzzy_pairs.append((recs[i]["title"], recs[j]["title"], round(s, 3)))
    clusters = {}
    for i in range(len(recs)): clusters.setdefault(find(i), []).append(i)
    return clusters, reasons, fuzzy_pairs

# ---------- 3. validate ----------
ION_DEVICE = re.compile(r"\bIon\b(?!\s*(channel|exchange|mobility|chromatograph|beam|implant|trap|transport|concentration|torrent))|shape[- ]sens|Intuitive Surgical", re.I)
BRONCH = re.compile(r"bronchoscop|nodule|lung|pulmonary|biopsy", re.I)
COMPETITOR_ONLY = re.compile(r"Monarch|Galaxy", re.I)

def validate(r):
    text = (r["title"] or "") + " " + (r["abstract"] or "")
    if not r["abstract"]: return "needs_review", "no abstract"
    ion = bool(ION_DEVICE.search(text)); br = bool(BRONCH.search(text))
    if ion and br: return "include", "mentions Ion/shape-sensing + bronchoscopy context"
    if COMPETITOR_ONLY.search(text) and not ion: return "exclude", "other robotic platform only (Monarch/Galaxy)"
    if not br: return "exclude", "no bronchoscopy/lung context"
    return "needs_review", "robotic bronchoscopy, platform not named"

if __name__ == "__main__":
    pm, ep = pubmed(), europepmc()
    recs = pm + ep
    clusters, reasons, fuzzy = dedup(recs)
    rows = []
    for members in clusters.values():
        best = max(members, key=lambda i: (bool(recs[i]["abstract"]), recs[i]["source"] == "pubmed"))
        r = recs[best]; status, why = validate(r)
        srcs = sorted({recs[i]["source"].split(":")[0] for i in members})
        rows.append({"title": re.sub(r"<[^>]+>", "", r["title"]), "year": r["year"], "journal": r["journal"], "pmid": next((recs[i]["pmid"] for i in members if recs[i]["pmid"]), ""),
                     "doi": next((recs[i]["doi"] for i in members if recs[i]["doi"]), ""), "n_records": len(members), "sources": "+".join(srcs), "status": status, "reason": why})
    rows.sort(key=lambda x: (x["status"], str(x["year"])), reverse=True)
    with open(os.path.join(OUT, "evidence_table.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    from collections import Counter
    summ = {"pubmed_records": len(pm), "europepmc_records": len(ep), "raw_total": len(recs), "unique_publications": len(clusters),
            "duplicates_removed": len(recs) - len(clusters), "merge_reasons": reasons, "fuzzy_title_merges": len(fuzzy),
            "only_in_pubmed": sum(r["sources"] == "pubmed" for r in rows), "only_in_europepmc": sum(r["sources"] == "europepmc" for r in rows), "in_both": sum(r["sources"] == "europepmc+pubmed" for r in rows),
            "validation": dict(Counter(r["status"] for r in rows)), "exclude_reasons": dict(Counter(r["reason"] for r in rows if r["status"] == "exclude")),
            "included_by_year": dict(sorted(Counter(str(r["year"]) for r in rows if r["status"] == "include").items()))}
    json.dump({"summary": summ, "fuzzy_examples": fuzzy[:15], "queries": {"pubmed": PUBMED_Q, "europepmc": EPMC_Q}}, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1)); print("fuzzy examples:"); [print(" ", f) for f in fuzzy[:6]]
