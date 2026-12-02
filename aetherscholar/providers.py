"""Bounded scholarly metadata discovery. No document text is uploaded."""
from __future__ import annotations
import json
import os
import time
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from .model import Work

MAX_BYTES = 8_000_000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def fetch(url, headers=None):
    request = urllib.request.Request(url, headers={"User-Agent":"AetherScholar/1.0 (scholarly metadata client)",**(headers or {})})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=25) as response:
        data = response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:
            raise ValueError("Provider response exceeds size limit")
        return data

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)

def plain(text):
    p=TextExtractor()
    p.feed(text or "")
    p.close()
    return " ".join(" ".join(p.parts).split())

def first(values):
    return values[0] if values else ""

def year_from(item):
    for key in ("published","published-print","published-online","issued"):
        dates=item.get(key,{}).get("date-parts",[])
        if dates and dates[0] and isinstance(dates[0][0],int):
            return dates[0][0]
    return None

def crossref(query, limit, transport=fetch):
    params={"query.bibliographic":query,"rows":limit}
    mail=os.environ.get("CROSSREF_MAILTO")
    if mail:
        params["mailto"]=mail
    data=json.loads(transport("https://api.crossref.org/works?"+urllib.parse.urlencode(params),{}))
    items=data["message"]["items"]
    results=[]
    for i in items:
        authors=[" ".join(filter(None,[a.get("given"),a.get("family")])) or a.get("name","") for a in i.get("author",[])]
        results.append((Work("crossref",i["DOI"],first(i.get("title")) or i["DOI"],authors,year_from(i),
            doi=i["DOI"],abstract=plain(i.get("abstract")),venue=first(i.get("container-title")),url=i.get("URL","")),i))
    return results

ATOM="{http://www.w3.org/2005/Atom}"
ARX="{http://arxiv.org/schemas/atom}"
def arxiv(query,limit,transport=fetch):
    params={"search_query":"all:"+query,"start":0,"max_results":limit}
    data=transport("https://export.arxiv.org/api/query?"+urllib.parse.urlencode(params),{})
    text=data.decode("utf-8-sig")
    if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Unexpected XML declarations")
    root=ET.fromstring(text)
    if root.tag != ATOM+"feed":
        raise ValueError("Unexpected arXiv response")
    results=[]
    for e in root.findall(ATOM+"entry"):
        identifier=e.findtext(ATOM+"id","")
        if not identifier.startswith(("https://arxiv.org/abs/","http://arxiv.org/abs/")):
            raise ValueError("arXiv returned a non-paper entry")
        title=" ".join(e.findtext(ATOM+"title","").split())
        authors=[a.findtext(ATOM+"name","") for a in e.findall(ATOM+"author")]
        published=e.findtext(ATOM+"published","")
        results.append((Work("arxiv",identifier,title,authors,int(published[:4]) if published else None,
            doi=e.findtext(ARX+"doi",""),arxiv=identifier,abstract=e.findtext(ATOM+"summary","").strip(),url=identifier),
            {"atom_xml":ET.tostring(e,encoding="unicode")}))
    return results

def reconstruct(index):
    positions={}
    for word,offsets in (index or {}).items():
        for offset in offsets:
            if type(offset) is not int or not 0<=offset<100_000 or offset in positions:
                raise ValueError("Invalid OpenAlex abstract index")
            positions[offset]=word
    if not positions:
        return ""
    return " ".join(positions.get(i,"[gap]") for i in range(max(positions)+1))

def openalex(query,limit,transport=fetch):
    headers={}
    if key:=os.environ.get("OPENALEX_API_KEY"):
        headers["Authorization"]="Bearer "+key
    params={"search":query,"per_page":limit}
    data=json.loads(transport("https://api.openalex.org/works?"+urllib.parse.urlencode(params),headers))
    results=[]
    for i in data["results"]:
        loc=i.get("primary_location") or {}
        source=loc.get("source") or {}
        authors=[(a.get("author") or {}).get("display_name","") for a in i.get("authorships",[])]
        results.append((Work("openalex",i["id"],i.get("display_name") or i["id"],authors,i.get("publication_year"),
            doi=i.get("doi") or "",abstract=reconstruct(i.get("abstract_inverted_index")),
            venue=source.get("display_name") or "",url=loc.get("landing_page_url") or i["id"]),i))
    return results

PROVIDERS={"crossref":crossref,"arxiv":arxiv,"openalex":openalex}

def discover(store, query, providers, limit=20, project=None, transport=fetch):
    if not query.strip() or len(query)>2000 or not 1<=limit<=100:
        raise ValueError("Query must be 1–2000 characters; limit must be 1–100 per provider")
    if project is not None:
        store.one("SELECT id FROM projects WHERE id=?",(project,))
    if not providers or any(p not in PROVIDERS for p in providers):
        raise ValueError("Unknown discovery provider")
    outcomes=[]
    for name in dict.fromkeys(providers):
        try:
            records=PROVIDERS[name](query,limit,transport)
            if len(records)>limit:
                raise ValueError("Provider exceeded requested result limit")
            run=store.record_search(project,name,query,limit,results=records)
            outcomes.append({"provider":name,"status":"ok","count":len(records),"search_id":run})
        except (OSError,ValueError,TypeError,KeyError,AttributeError,ET.ParseError) as exc:
            # Do not log request URLs or API credentials.
            detail=type(exc).__name__ + (": HTTP "+str(exc.code) if isinstance(exc,urllib.error.HTTPError) else "")
            run=store.record_search(project,name,query,limit,error=detail)
            outcomes.append({"provider":name,"status":"failed","error":detail,"search_id":run})
    return outcomes
