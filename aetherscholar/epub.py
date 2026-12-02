"""Conservative EPUB spine extraction without expanding files onto disk."""
from __future__ import annotations
import posixpath
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlsplit,unquote

MAX_EXPANDED=64_000_000
MAX_ENTRY=8_000_000

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.hidden=[]
    def handle_starttag(self,tag,attrs):
        if tag in {"head","script","style","svg","math"}:
            self.hidden.append(tag)
        elif not self.hidden and tag in {"p","div","section","li","br","h1","h2","h3","h4","blockquote","tr"}:
            self.parts.append("\n")
    def handle_endtag(self,tag):
        if self.hidden and self.hidden[-1]==tag: self.hidden.pop()
        elif not self.hidden and tag in {"p","div","section","li","h1","h2","h3","h4","blockquote","tr"}: self.parts.append("\n")
    def handle_data(self,data):
        if not self.hidden: self.parts.append(data)
    def text(self):
        return "\n".join(line for line in (" ".join(x.split()) for x in "".join(self.parts).splitlines()) if line)

def local_name(tag):
    return tag.rsplit("}",1)[-1]

def xml(raw):
    text=raw.decode("utf-8-sig")
    if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Unsupported EPUB XML declarations")
    return ET.fromstring(text)

def safe_path(base,href):
    u=urlsplit(href)
    if u.scheme or u.netloc or u.query: raise ValueError("External EPUB resource")
    path=unquote(u.path)
    if not path or path.startswith("/") or "\\" in path or "\x00" in path: raise ValueError("Unsafe EPUB path")
    path=posixpath.normpath(posixpath.join(base,path))
    if path==".." or path.startswith("../"): raise ValueError("Unsafe EPUB path")
    return path

def read_epub(path):
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist()
            if len(infos)>10000 or len({i.filename for i in infos})!=len(infos):
                raise ValueError("Too many or duplicate EPUB members")
            if sum(i.file_size for i in infos)>MAX_EXPANDED or any(i.file_size>MAX_ENTRY for i in infos):
                raise ValueError("EPUB expansion exceeds bounds")
            if any(i.flag_bits & 1 for i in infos): raise ValueError("Encrypted EPUB unsupported")
            if "META-INF/encryption.xml" in z.namelist(): raise ValueError("Encrypted or obfuscated EPUB unsupported")
            if z.read("mimetype")!=b"application/epub+zip": raise ValueError("Not an EPUB publication")
            container=xml(z.read("META-INF/container.xml"))
            roots=[n.attrib["full-path"] for n in container.iter() if local_name(n.tag)=="rootfile"]
            if len(roots)!=1: raise ValueError("Exactly one EPUB rootfile required")
            package_path=safe_path("",roots[0])
            package=xml(z.read(package_path))
            manifest={}
            for n in package.iter():
                if local_name(n.tag)=="item":
                    if n.attrib["id"] in manifest: raise ValueError("Duplicate manifest identifier")
                    manifest[n.attrib["id"]]=(n.attrib["href"],n.attrib.get("media-type"))
            spine=[n.attrib["idref"] for n in package.iter() if local_name(n.tag)=="itemref"]
            if not 1<=len(spine)<=2000: raise ValueError("Invalid EPUB spine length")
            docs=[]
            total=0
            for index,identifier in enumerate(spine,1):
                href,kind=manifest[identifier]
                if kind not in {"application/xhtml+xml","text/html"}: continue
                entry=safe_path(posixpath.dirname(package_path),href)
                parser=Text()
                parser.feed(z.read(entry).decode("utf-8-sig"))
                parser.close()
                content=parser.text()
                total+=len(content.encode("utf-8"))
                if total>MAX_EXPANDED: raise ValueError("EPUB text exceeds bounds")
                if content: docs.append((f"spine={index}:{entry}",content))
            if not docs: raise ValueError("No extractable EPUB spine text")
            return docs
    except (zipfile.BadZipFile,KeyError,ET.ParseError,NotImplementedError) as exc:
        raise ValueError("Invalid or unsupported EPUB") from exc
