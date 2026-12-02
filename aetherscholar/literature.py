"""Bounded pagination, biomedical discovery and auditable citation edges."""
from __future__ import annotations
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from .model import Work, doi
from .providers import PROVIDERS, fetch, plain

BASE="https://www.ebi.ac.uk/europepmc/webservices/rest"

def europe_page(query,size,cursor,transport=fetch):
    params={"query":query,"pageSize":size,"cursorMark":cursor,"format":"json","resultType":"core"}
    data=json.loads(transport(BASE+"/search?"+urllib.parse.urlencode(params),{}))
    result=[]
    for item in data["resultList"]["result"]:
        source=item["source"]
        identifier=str(item["id"])
        authors=[a.get("fullName") or " ".join(filter(None,[a.get("firstName"),a.get("lastName")])) for a in (item.get("authorList") or {}).get("author",[])]
        if not authors and item.get("authorString"):
            authors=[item["authorString"]]
        year=item.get("pubYear")
        result.append((Work("europepmc",source+":"+identifier,item.get("title") or source+":"+identifier,
            authors,int(year) if year else None,doi=item.get("doi") or "",abstract=plain(item.get("abstractText")),
            venue=(item.get("journalInfo") or {}).get("journal",{}).get("title") or item.get("journalTitle") or "",
            url="https://europepmc.org/article/"+urllib.parse.quote(source,safe="")+"/"+urllib.parse.quote(identifier,safe="")),item))
    return result,data.get("nextCursorMark")

def paged_discover(store,query,providers,page_size=20,pages=3,project=None,transport=fetch,sleep=time.sleep):
    if not query.strip() or len(query)>2000 or not 1<=page_size<=100 or not 1<=pages<=10:
        raise ValueError("Query 1–2000 characters, page size 1–100, pages 1–10 required")
    if not providers or any(p not in {*PROVIDERS,"europepmc"} for p in providers):
        raise ValueError("Unknown provider")
    if project is not None:
        store.one("SELECT id FROM projects WHERE id=?",(project,))
    outcomes=[]
    for name in dict.fromkeys(providers):
        seen=set()
        cursors={"*"}
        cursor="*"
        for page in range(pages):
            if page:
                sleep(3 if name=="arxiv" else 1)
            # Page identity lives in a separate table; search query remains exact.
            try:
                if name=="europepmc":
                    records,next_cursor=europe_page(query,page_size,cursor,transport)
                else:
                    def paged_transport(url,headers):
                        parsed=urllib.parse.urlsplit(url)
                        params=dict(urllib.parse.parse_qsl(parsed.query))
                        if name=="crossref": params["offset"]=str(page*page_size)
                        elif name=="arxiv": params["start"]=str(page*page_size)
                        elif name=="openalex": params["page"]=str(page+1)
                        return transport(urllib.parse.urlunsplit(parsed._replace(query=urllib.parse.urlencode(params))),headers)
                    records=PROVIDERS[name](query,page_size,paged_transport)
                    next_cursor=None
                if len(records)>page_size:
                    raise ValueError("Provider exceeded page size")
                keys=[w.normalized().external_id for w,_ in records]
                if len(set(keys))!=len(keys):
                    raise ValueError("Duplicate provider IDs on page")
                repeated=bool(keys) and all(k in seen for k in keys)
                if repeated:
                    raise ValueError("Repeated result page")
                if next_cursor is not None and (not isinstance(next_cursor,str) or len(next_cursor)>4096):
                    raise ValueError("Invalid next cursor")
                run=store.record_search(project,name,query,page_size,results=records,page=page+1,cursor=cursor if name=="europepmc" else "")
                outcomes.append({"provider":name,"page":page+1,"status":"ok","count":len(records),"search_id":run})
                seen.update(keys)
                if len(records)<page_size:
                    break
                if name=="europepmc":
                    if not next_cursor or next_cursor in cursors:
                        break
                    cursors.add(next_cursor)
                    cursor=next_cursor
            except (OSError,ValueError,TypeError,KeyError,AttributeError,ET.ParseError) as exc:
                detail=type(exc).__name__ + (": HTTP "+str(exc.code) if hasattr(exc,"code") else "")
                run=store.record_search(project,name,query,page_size,error=detail,page=page+1,cursor=cursor if name=="europepmc" else "")
                outcomes.append({"provider":name,"page":page+1,"status":"failed","error":detail,"search_id":run})
                break
    return outcomes

def citation_graph(store,project=None):
    if project is None:
        works=store.rows("SELECT id,title,doi FROM works ORDER BY id")
    else:
        store.one("SELECT id FROM projects WHERE id=?",(project,))
        works=store.rows("SELECT w.id,w.title,w.doi FROM works w JOIN candidates c ON c.work_id=w.id WHERE c.project_id=? ORDER BY w.id",(project,))
    allowed={w["id"] for w in works}
    aliases={a["alias"]:a["work_id"] for a in store.rows("SELECT * FROM aliases")}
    edges={}
    for s in store.rows("SELECT * FROM snapshots ORDER BY id"):
        if s["work_id"] not in allowed:
            continue
        raw=json.loads(s["payload"])["raw"]
        if not isinstance(raw,dict): continue
        targets=[]
        if s["provider"]=="crossref":
            for entry in raw.get("reference") or []:
                if isinstance(entry,dict) and isinstance(entry.get("DOI"),str):
                    try: targets.append("doi:"+doi(entry["DOI"]))
                    except ValueError: pass
        elif s["provider"]=="openalex":
            for target in raw.get("referenced_works") or []:
                if isinstance(target,str) and re.fullmatch(r"https://openalex.org/W[0-9]+",target):
                    targets.append("provider:openalex:"+target)
        for target in targets:
            resolved=aliases.get(target)
            key=(s["work_id"],target)
            edge=edges.setdefault(key,{"source":s["work_id"],"target_alias":target,"target_work_id":resolved,
                "target_in_scope":resolved in allowed,"snapshot_ids":[]})
            if s["id"] not in edge["snapshot_ids"]: edge["snapshot_ids"].append(s["id"])
    return {"nodes":works,"edges":[edges[k] for k in sorted(edges)],
        "note":"Provider-reported references only. Missing edges do not imply absence of citation. Aliases may resolve outside project scope."}
