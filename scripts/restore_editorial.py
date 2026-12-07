"""Reapply an authenticated editorial overlay to exact archived HTML.
Outputs private review material only. Never invoke from the Pages build.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from dom_translation import packet, apply

MAX_MEMBER = 16 * 1024 * 1024
ID = re.compile(r"[0-9a-f]{24}")
def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read_member(z, name):
    matches = [i for i in z.infolist() if i.filename == name]
    if len(matches) != 1 or matches[0].file_size > MAX_MEMBER:
        raise ValueError("Missing, ambiguous or oversized member: " + name)
    return z.read(matches[0])

def restore(source_zip, overlay_zip, manifest_path, output):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("storage") != "authenticated-encrypted-editorial-packets" or manifest.get("version") != 1:
        raise ValueError("Unexpected manifest")
    if sha(overlay_zip.read_bytes()) != manifest["zipSha256"]:
        raise ValueError("Overlay archive hash mismatch")
    rows = {p["id"]: p for p in manifest["pages"]}
    if len(rows) != len(manifest["pages"]):
        raise ValueError("Duplicate manifest ID")
    if output.exists():
        raise ValueError("Use a new private output directory")
    with ZipFile(source_zip) as source, ZipFile(overlay_zip) as overlay, TemporaryDirectory() as tmp:
        if manifest.get("format") == "ordered-ru-nodes-v1":
            pages = []
            for pid in rows:
                if not ID.fullmatch(pid):
                    raise ValueError("Invalid page ID")
                page = json.loads(read_member(overlay, pid + ".json"))
                if page.get("version") != 1 or page.get("format") != "ordered-ru-nodes-v1" or page.get("id") != pid:
                    raise ValueError("Unexpected compact page packet")
                pages.append(page)
        else:
            doc = json.loads(read_member(overlay, "translations.json"))
            if doc.get("version") != 1:
                raise ValueError("Unsupported overlay version")
            pages = doc["pages"]
        if len(pages) != len(rows) or {p["id"] for p in pages} != set(rows):
            raise ValueError("Overlay and manifest page IDs differ")
        staged = {}
        for page in pages:
            pid = page["id"]
            if not ID.fullmatch(pid):
                raise ValueError("Invalid page ID")
            expected = rows[pid]
            if page["sourceRun"] != expected["sourceRun"] or page["sourceRun"] != manifest["sourceRun"]:
                raise ValueError("Source run mismatch")
            matches = [n for n in source.namelist() if n.startswith("raw_import/") and n.endswith("/clean/pages/" + pid + ".html")]
            if len(matches) != 1:
                raise ValueError("Missing or ambiguous source HTML")
            name = matches[0]
            raw = read_member(source, name)
            if sha(raw) != page["cleanSha256"] or sha(raw) != expected["cleanSha256"]:
                raise ValueError("Clean HTML mismatch")
            original = read_member(source, name.split("/clean/pages/")[0]+"/raw/"+pid+".bin")
            if sha(original) != expected["rawSha256"]:
                raise ValueError("Raw capture mismatch")
            src = Path(tmp) / (pid + ".source.html")
            dest = Path(tmp) / (pid + ".html")
            src.write_bytes(raw)
            pack = packet(src)
            ru = page["ru"]
            if not isinstance(ru,list) or len(ru) != len(pack["entries"]) or len(ru) != expected["nodes"]:
                raise ValueError("Translation node count mismatch")
            retained = page.get("retainJapanese", [])
            if (not isinstance(retained, list) or
                any(type(i) is not int or not 0 <= i < len(ru) for i in retained) or
                len(set(retained)) != len(retained)):
                raise ValueError("Invalid retained Japanese node IDs")
            if expected.get("retainedJapaneseNameNodes",len(retained)) != len(retained):
                raise ValueError("Retained Japanese count mismatch")
            retained = set(retained)
            for i,(entry, text) in enumerate(zip(pack["entries"],ru)):
                entry["ru"] = text
                if i in retained:
                    entry["retainJapanese"] = True
            additional = page.get("additionalText", [])
            count = expected.get("additionalTextNodes", 0)
            if (not isinstance(additional, list) or type(count) is not int or
                count < 0 or count != len(additional)):
                raise ValueError("Additional text node count mismatch")
            if "additionalText" in page:
                pack["additionalText"] = additional
            attributes = page.get("additionalAttributes", [])
            count = expected.get("additionalAttributeNodes", 0)
            if (not isinstance(attributes, list) or type(count) is not int or
                count < 0 or count != len(attributes)):
                raise ValueError("Additional attribute node count mismatch")
            if "additionalAttributes" in page:
                pack["additionalAttributes"] = attributes
            groups=page.get('joinedLabels',[])
            if not isinstance(groups,list) or len(groups)!=expected.get('joinedLabelGroups',0):
                raise ValueError('Joined label group count mismatch')
            if any(not isinstance(g,dict) or not isinstance(g.get('ids'),list) for g in groups) or sum(len(g['ids'])-1 for g in groups)!=expected.get('joinedLabelContinuationNodes',0):
                raise ValueError('Joined label continuation count mismatch')
            if 'joinedLabels' in page:pack['joinedLabels']=groups
            apply(src,pack,dest)
            rendered = dest.read_bytes()
            if sha(rendered) != expected["translatedSha256"]:
                raise ValueError("Rendered HTML hash mismatch: " + pid + " actual=" + sha(rendered) + " expected=" + expected["translatedSha256"])
            staged[pid+".html"] = rendered
        output.mkdir(parents=True)
        for name, rendered in staged.items():
            (output/name).write_bytes(rendered)
    return len(staged)

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("source_zip","overlay_zip","manifest","output"):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    print("Private review HTML restored:",restore(args.source_zip,args.overlay_zip,args.manifest,args.output))
