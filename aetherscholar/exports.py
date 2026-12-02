"""Bibliographic and source-aware document import/export."""
from __future__ import annotations
import json
import re
from pathlib import Path
from .model import Work

def read_document(path):
    path=Path(path)
    if path.stat().st_size>64_000_000:
        raise ValueError("Input file exceeds 64 MB")
    if path.suffix.lower()==".epub":
        from .epub import read_epub
        return read_epub(path)
    if path.suffix.lower()==".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("Install the optional PDF extra: pip install '.[pdf]'") from exc
        from pypdf.errors import PyPdfError
        try:
            reader=PdfReader(path)
        except PyPdfError as exc:
            raise ValueError("Invalid or unsupported PDF") from exc
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF is not supported")
        if len(reader.pages)>2000:
            raise ValueError("PDF exceeds 2000-page limit")
        result=[]
        for number,page in enumerate(reader.pages,1):
            try:
                content=page.extract_text() or ""
            except PyPdfError as exc:
                raise ValueError("PDF text extraction failed") from exc
            if content.strip():
                result.append((f"{path.name}#page={number}",content))
        if not result:
            raise ValueError("No extractable text; OCR is not included")
        return result
    if path.suffix.lower() not in {".txt",".md",".text"}:
        raise ValueError("Supported documents: UTF-8 text, Markdown, EPUB and optional PDF")
    return [(path.name,path.read_text(encoding="utf-8"))]

def import_works(store,path,project=None):
    path=Path(path)
    if path.stat().st_size>32_000_000:
        raise ValueError("Import exceeds 32 MB")
    records=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records,list) or len(records)>10_000:
        raise ValueError("Expected a JSON array with at most 10,000 works")
    ids=[]
    # Atomic whole-file import, including candidate assignment.
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        for record in records:
            if not isinstance(record,dict):
                raise ValueError("Each record must be an object")
            try:
                work=Work(**record)
            except TypeError as exc:
                raise ValueError("Invalid work fields") from exc
            work_id,_=store._upsert(work,record)
            if project is not None:
                store._candidate(project,work_id)
            ids.append(work_id)
    return ids

def bib_escape(value):
    replacements={"\\":r"\textbackslash{}","{":r"\{","}":r"\}","%":r"\%","&":r"\&","#":r"\#","_":r"\_","$":r"\$","~":r"\textasciitilde{}","^":r"\textasciicircum{}"}
    return "".join(replacements.get(c,c) for c in " ".join(str(value).split()))

def bibtex(works):
    output=[]
    for w in works:
        fields={"title":w["title"],"author":" and ".join(json.loads(w["authors"])),"year":w["year"],
                "doi":w["doi"],"url":w["url"],"howpublished":w["venue"]}
        if w["arxiv"]:
            fields["eprint"]=w["arxiv"]
            fields["archivePrefix"]="arXiv"
        lines=[f"@misc{{as_{w['id']},"]
        for k,v in fields.items():
            if v:
                lines.append("  "+k+" = {"+bib_escape(v)+"},")
        output.append("\n".join(lines+["}"]))
    return "\n\n".join(output)+"\n" if output else ""

def ris(works):
    output=[]
    for w in works:
        fields=[("TY","GEN"),("ID",w["id"]),("TI",w["title"])]
        fields += [("AU",a) for a in json.loads(w["authors"])]
        fields += [("PY",w["year"]),("DO",w["doi"]),("UR",w["url"]),("T2",w["venue"]),("AB",w["abstract"])]
        lines=[k+"  - "+" ".join(str(v).split()) for k,v in fields if v]
        output.append("\n".join(lines+["ER  - "]))
    return "\n\n".join(output)+"\n" if output else ""
