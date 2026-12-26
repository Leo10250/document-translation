"""Validate a portable translation checkpoint and, optionally, its EPUB."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from editorial import check_editorial
from review_checks import read_packet, text_blocks, verify_coverage, verify_reviewed_sources
from source_files import digest, file_digest
from source_text import reference_issue, reference_path, source_document


ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
LANGUAGE = re.compile(r"[A-Za-z]{1,8}(?:-[A-Za-z0-9]{1,8})*")
IMAGE_TYPES = {
    ".gif": ("image/gif", (b"GIF87a", b"GIF89a"), b";"),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",), b"\xff\xd9"),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",), b"\xff\xd9"),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",), b"\x00\x00\x00\x00IEND\xaeB\x60\x82"),
}
OPF = "{http://www.idpf.org/2007/opf}"
DC = "{http://purl.org/dc/elements/1.1/}"
HTML = "{http://www.w3.org/1999/xhtml}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"


class InvalidProject(ValueError):
    """Report an invalid checkpoint or export."""


def require(condition, message):
    if not condition:
        raise InvalidProject(message)


def read_object(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise InvalidProject(f"{path}: {exc}") from exc
    require(isinstance(value, dict), f"Expected a JSON object in {path}")
    return value


def array(obj, key, name, *, default=None):
    value = obj.get(key, default)
    require(isinstance(value, list), f"{name}.{key} must be an array")
    return value


def label(obj, key, name, *, default=None):
    value = obj.get(key, default)
    require(isinstance(value, str) and bool(value.strip()), f"{name}.{key} must be nonempty text")
    return value


def ident(obj, key, name):
    value = label(obj, key, name)
    require(ID.fullmatch(value), f"{name}.{key} must be an ASCII identifier")
    return value


def project_path(root, value):
    require(
        not any(char in value for char in '\\:<>"|?*')
        and all(part not in {"", ".", ".."} for part in value.split("/")),
        f"Use a relative project path with forward slashes: {value}",
    )
    path = (root / value).resolve()
    require(path.is_relative_to(root), f"Path leaves the project: {value}")
    return path


def unique(seen, value, name):
    require(value.casefold() not in seen, f"Duplicate {name}: {value}")
    seen.add(value.casefold())


def paragraphs(obj, key, name, *, optional=False):
    values = array(obj, key, name, default=[] if optional else None)
    require(optional or bool(values), f"{name}.{key} must contain at least one paragraph")
    require(
        all(isinstance(value, str) and value.strip() for value in values),
        f"{name}.{key} contains an empty or invalid paragraph",
    )
    return values


@dataclass(frozen=True)
class Unit:
    id: str
    kind: str
    locator: str


@dataclass(frozen=True)
class Figure:
    id: str
    unit: str
    path: Path
    media_type: str
    signatures: tuple[bytes, ...]
    trailer: bytes
    alt: str
    caption: list[str]
    cover: bool

    @property
    def href(self):
        return f"media/{self.id}{self.path.suffix.lower()}"

    def read(self):
        data = self.path.read_bytes()
        require(data.startswith(self.signatures) and data.endswith(self.trailer),
                f"Unexpected image format or truncated image: {self.path}")
        return data


@dataclass
class Section:
    id: str
    title: str
    blocks: list[dict] = field(default_factory=list)
    show_heading: bool = True

    @property
    def href(self):
        return f"section-{self.id}.xhtml"


@dataclass
class Project:
    document: dict
    units: list[Unit]
    reviewed: int
    sections: list[Section]
    figures: dict[str, Figure]
    files: set[Path]
    source_issues: list[dict] = field(default_factory=list)
    scope_issues: list[dict] = field(default_factory=list)
    source_scope: str = 'legacy-unbound'
    fidelity_issues: list[str] = field(default_factory=list)
    editorial_issues: list[dict] = field(default_factory=list)

    @property
    def complete(self):
        return (self.document["inventory_complete"] and self.reviewed == len(self.units)
                and not (self.source_issues or self.scope_issues or self.fidelity_issues or self.editorial_blocked))

    @property
    def editorial_blocked(self):
        return any(issue['blocking'] for issue in self.editorial_issues)

    @property
    def last_locator(self):
        return self.units[self.reviewed - 1].locator if self.reviewed else None

    @property
    def title(self):
        title = self.document["title"]
        return title if self.complete else f'{title} · {self.document["partial_label"]}'

    @property
    def preview_note(self):
        return f'{self.document["partial_label"]} · {self.last_locator}'

    def checkpoint(self, *, summary=False):
        result = {
            "inventory_complete": self.document["inventory_complete"],
            "known_units": len(self.units),
            "reviewed_units": self.reviewed,
            "complete": self.complete,
            "last_reviewed": self.last_locator,
            "next_unit": vars(self.units[self.reviewed]) if self.reviewed < len(self.units) else None,
            "figures_in_reviewed_units": len(self.figures),
            'source_scope': self.source_scope,
        }
        findings = {
            "source_review_required": self.source_issues,
            'source_scope_issues': self.scope_issues,
            **({'fidelity_review_issues': self.fidelity_issues}
               if self.document.get('fidelity_review_required') else {}),
            'editorial_issues': self.editorial_issues,
        }
        if not summary:
            return result | findings
        # The next passage can be buried under unrelated artwork or layout issues.
        result['findings'] = {key: summarize(items) for key, items in findings.items()}
        result['first_uncovered_source'] = next(
            (issue['source'] for issue in self.scope_issues
             if issue['reason'] == 'Uncovered known source passage'), None)
        return result


def summarize(items):
    """Count every finding and surface the first blocker even when advice precedes it."""
    blocking = [item for item in items if not isinstance(item, dict) or item.get('blocking', True)]
    result = {'count': len(items), 'blocking': len(blocking)}
    if items:
        result['first'] = items[0]
    if blocking and blocking[0] != items[0]:
        result['first_blocking'] = blocking[0]
    return result


def parse_document(raw):
    document = raw.get("document")
    require(isinstance(document, dict), "Missing document object")
    ident(document, "id", "document")
    label(document, "title", "document")
    for key in ("source_language", "target_language"):
        value = label(document, key, "document")
        require(LANGUAGE.fullmatch(value), f"document.{key} must be a language tag")
    if "author" in document:
        label(document, "author", "document")
    document = {
        "direction": "ltr",
        "page_progression": "default",
        "toc_label": "Contents",
        "partial_label": "Partial translation",
        "inventory_complete": False,
        "fidelity_review_required": False,
        **document,
    }
    require(document["direction"] in ("ltr", "rtl"), "document.direction must be ltr or rtl")
    require(
        document["page_progression"] in ("default", "ltr", "rtl"),
        "document.page_progression must be default, ltr, or rtl",
    )
    for key in ("toc_label", "partial_label"):
        label(document, key, "document")
    require(type(document["inventory_complete"]) is bool, "inventory_complete must be a boolean")
    require(type(document["fidelity_review_required"]) is bool, "fidelity_review_required must be a boolean")
    return document


def parse_units(raw):
    units = []
    seen = set()
    for entry in array(raw, "units", "manifest"):
        require(isinstance(entry, dict), "Each inventory unit must be an object")
        key = ident(entry, "id", "unit")
        unique(seen, key, "unit")
        kind = entry.get("kind")
        require(kind in ("text", "illustration", "blank"), f"Invalid unit kind: {key}")
        units.append(Unit(key, kind, label(entry, "locator", key)))
    require(units, "The inventory must contain at least one source unit")
    return units


def parse_figures(raw, root, units):
    by_unit = {}
    unit_kind = {unit.id: unit.kind for unit in units}
    seen = set()
    cover = None
    for entry in array(raw, "figures", "manifest", default=[]):
        require(isinstance(entry, dict), "Each figure must be an object")
        key = ident(entry, "id", "figure")
        unique(seen, key, "figure")
        unit = ident(entry, "unit", key)
        require(unit_kind.get(unit) in ("text", "illustration"), f"Unknown or blank figure unit: {unit}")
        path = project_path(root, label(entry, "path", key))
        image_type = IMAGE_TYPES.get(path.suffix.lower())
        require(image_type, f"Convert unsupported image to JPEG, PNG, or GIF: {path}")
        is_cover = entry.get("cover", False)
        require(type(is_cover) is bool, f"{key}.cover must be a boolean")
        if is_cover:
            require(cover is None, f"More than one cover figure: {cover}, {key}")
            cover = key
        figure = Figure(
            key, unit, path, *image_type, label(entry, "alt", key),
            paragraphs(entry, "caption", key, optional=True), is_cover,
        )
        by_unit.setdefault(unit, {})[key] = figure
    return by_unit


def verify_blocks(reviewed, unit, expected_figures):
    blocks = array(reviewed, "blocks", unit.id)
    if unit.kind == "blank":
        require(not blocks, f"A blank unit must have empty blocks: {unit.id}")
        return blocks

    seen_figures = set()
    has_text = False
    for index, block in enumerate(blocks, start=1):
        name = f"{unit.id} block {index}"
        require(isinstance(block, dict), f"{name} must be an object")
        if set(block) == {"figure"}:
            key = ident(block, "figure", name)
            require(key in expected_figures, f"{name} has a missing or misplaced figure: {key}")
            unique(seen_figures, key, "figure marker")
            expected_figures[key].read()
        elif unit.kind == "text" and set(block) in ({"source", "target"}, {"source", "target", "source_refs"}):
            paragraphs(block, "source", name)
            paragraphs(block, "target", name)
            has_text = True
            if "source_refs" in block:
                require(isinstance(block["source_refs"], list) and len(block["source_refs"]) == len(block["source"]),
                        f"{name} must retain one source reference per source passage")
        else:
            require(unit.kind == "text" and set(block) == {"break"} and block["break"] is True,
                    f"{name} is not an aligned text, figure, or break block")
    require(seen_figures == {key.casefold() for key in expected_figures},
            f"Missing figure placement in unit: {unit.id}")
    require(has_text if unit.kind == "text" else bool(seen_figures),
            f"No reviewed {unit.kind} content for unit: {unit.id}")
    return blocks


def verify_review_receipt(root, entry, batch_data, receipt):
    batch = entry['id']
    require(isinstance(receipt, dict), f'{batch}: invalid published review receipt reference')
    path = project_path(root, label(receipt, 'file', batch))
    require(file_digest(path) == receipt.get('sha256'), f'{batch}: published review checkpoint changed')
    record = read_object(path)
    require(record.get('batch') == batch and record.get('result') == entry['path']
            and record.get('result_digest') == digest(batch_data),
            f'{batch}: published review checkpoint changed')
    packet_path = project_path(root, path.with_name('source.json').relative_to(root).as_posix())
    packet = read_packet(packet_path)
    base = packet.get('accepted')
    dependencies = packet.get('dependencies')
    require(packet['id'] == record.get('packet') and packet.get('batch') == batch
            and isinstance(base, str) and base == record.get('base')
            and isinstance(dependencies, dict) and base in dependencies
            and dependencies[base] == record.get('base_hash'),
            f'{batch}: review receipt does not match the prepared packet')
    verify_coverage(packet, record)
    verify_reviewed_sources(packet, batch_data)
    return path, packet_path, packet


def batch_source_issues(entry, batch_data, path, cache, *, files=None):
    """Find stale translated and skipped references using a shared source cache."""
    issues = []

    def check(reference, location):
        issue = reference_issue(reference, path.parent, cache)
        if issue:
            issues.append({**location, "status": "review_required", "source": reference, "reason": issue})

    for record in batch_data['units']:
        for number, block in enumerate(record['blocks'], 1):
            for reference in block.get('source_refs', []):
                require(isinstance(reference, dict) and isinstance(reference.get('file'), str),
                        f"Invalid source revision reference in {record['id']} block {number}")
                if files is not None:
                    files.add(reference_path(reference, path.parent, cache))
                check(reference, {"unit": record['id'], "block": number})
    for group in batch_data.get('coverage', {}).get('groups', []):
        if 'skip' in group:
            for reference in group.get('source_refs', []):
                check(reference, {"batch": entry['id'], "skipped": group['first']})
    return issues


def review_image_issue(root, packet, cache):
    """Check reviewed images, including those referenced only by a supplement."""
    for page in packet['pages']:
        try:
            image = project_path(root, page['image'])
            key = ('image', image)
            if key not in cache:
                cache[key] = file_digest(image)
            if cache[key] != page['sha256']:
                return f"{page['id']}: reviewed screenshot changed"
            map_path = project_path(root, page['map'])
            map_key = ('map', map_path)
            if map_key not in cache:
                cache[map_key] = source_document(map_path)
            doc = cache[map_key]
            source = doc['source']
            if (doc['page_id'] != page['id'] or Path(source['image']) != image
                    or source['image_sha256'] != page['sha256'] or source['crop_box'] != page['crop_box']):
                return f"{page['id']}: reviewed logical page changed"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return f"{page['id']}: reviewed screenshot unavailable: {exc}"
    return None


def read_project(manifest, *, strict_receipts=False):
    manifest = manifest.resolve()
    raw = read_object(manifest)
    require(type(raw.get("schema_version")) is int and raw["schema_version"] == 1,
            "Expected a version 1 translation manifest")
    document = parse_document(raw)
    units = parse_units(raw)
    by_unit = parse_figures(raw, manifest.parent, units)
    files = {manifest}
    batches = set()
    section_ids = set()
    sections = []
    used_figures = {}
    reviewed_count = 0
    source_issues, source_cache = [], {}
    accepted_batches = []
    fidelity_issues = []
    receipts = raw.get('fidelity_review', {})
    review_entries = []
    screenshot_backed = bool(receipts)
    binding = raw.get('source_inventory')
    if isinstance(binding, dict) and binding.get('maps'):
        screenshot_backed = True
    require(isinstance(receipts, dict), 'fidelity_review must be an object')
    for entry in array(raw, "batches", "manifest"):
        require(isinstance(entry, dict), "Each batch must be an object")
        key = ident(entry, "id", "batch")
        unique(batches, key, "batch")
        section_id = ident(entry, "section", key)
        title = label(entry, "title", key)
        show_heading = entry.get('show_heading', True)
        require(type(show_heading) is bool, 'show_heading must be a boolean')
        if not sections or sections[-1].id != section_id:
            unique(section_ids, section_id, "noncontiguous section")
            sections.append(Section(section_id, title, show_heading=show_heading))
        section = sections[-1]
        require(section.title == title, f"Inconsistent title for section: {section_id}")
        require(section.show_heading == show_heading, f'Inconsistent heading setting for section: {section_id}')
        path = project_path(manifest.parent, label(entry, "path", key))
        require(path not in files, f"Duplicate reviewed file: {path}")
        files.add(path)
        batch_data = read_object(path)
        accepted_batches.append((path, batch_data))
        records = array(batch_data, "units", str(path))
        require(records, f"A reviewed batch must contain at least one unit: {key}")
        for record in records:
            require(isinstance(record, dict), f"Invalid unit in batch: {key}")
            actual = ident(record, "id", key)
            require(reviewed_count < len(units), f"Unit exceeds expected source inventory: {actual}")
            expected = units[reviewed_count]
            require(actual == expected.id,
                    f"Coverage gap, duplicate, or out-of-order unit: expected {expected.id}, found {actual}")
            figures = by_unit.get(expected.id, {})
            section.blocks.extend(verify_blocks(record, expected, figures))
            used_figures.update(figures)
            reviewed_count += 1
        source_issues.extend(batch_source_issues(entry, batch_data, path, source_cache, files=files))
        groups = list(text_blocks(batch_data).values())
        groups.extend(group for group in batch_data.get('coverage', {}).get('groups', []) if 'skip' in group)
        if any('passage' in ref for group in groups for ref in group.get('source_refs', [])):
            screenshot_backed = True
        if text_blocks(batch_data):
            review_entries.append((entry, batch_data))
    review_required = document['fidelity_review_required'] or screenshot_backed
    if screenshot_backed and raw['document'].get('fidelity_review_required') is False:
        fidelity_issues.append('Screenshot-backed projects require fidelity review. Set fidelity_review_required to true in the working manifest.')
    document['fidelity_review_required'] = review_required
    unknown_receipts = set(receipts) - {entry['id'] for entry, _ in review_entries}
    if unknown_receipts:
        message = f'Review receipt references unknown or non-text batches: {sorted(unknown_receipts)}'
        if strict_receipts:
            raise InvalidProject(message)
        fidelity_issues.append(message)
    for entry, batch_data in review_entries:
        key = entry['id']
        if key in receipts:
            try:
                receipt_path, packet_path, packet = verify_review_receipt(manifest.parent, entry, batch_data,
                                                                        receipts[key])
                files.update((receipt_path, packet_path))
                image_issue = review_image_issue(manifest.parent, packet, source_cache)
                if image_issue:
                    source_issues.append({"batch": key, "status": "review_required", "reason": image_issue})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                if strict_receipts:
                    raise ValueError(f'{key}: invalid published review: {exc}') from exc
                fidelity_issues.append(f'{key}: {exc}')
        elif review_required:
            fidelity_issues.append(f'{key}: published fidelity review missing')
    files.update(figure.path for figures in by_unit.values() for figure in figures.values())
    for section in sections:
        if not section.show_heading:
            require(len(section.blocks) == 1 and 'figure' in section.blocks[0],
                    'Only a section containing solely one figure may omit its synthetic heading')
    scope_issues, source_scope = [], 'legacy-unbound'
    if 'source_inventory' in raw:
        from source_inventory import audit
        try:
            scope_issues = audit(raw['source_inventory'], manifest.parent, accepted_batches, raw.get('figures', []),
                                 source_cache=source_cache)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            scope_issues = [{'reason': f'Source inventory unavailable: {exc}', 'blocking': True}]
        source_scope = 'incomplete' if scope_issues else 'complete'
    if 'editorial_profile' in raw:
        profile = project_path(manifest.parent, label(raw, 'editorial_profile', 'manifest'))
        files.add(profile)
        editorial_issues = check_editorial(read_object(profile), ((s.id, s.blocks) for s in sections))
    else:
        editorial_issues = [{'code': 'missing_editorial_profile', 'blocking': True,
                             'reason': 'Add an editorial_profile path to the project manifest.'}]
    return Project(document, units, reviewed_count, [section for section in sections if section.blocks],
                   used_figures, files, source_issues, scope_issues, source_scope, fidelity_issues,
                   editorial_issues)


def verify_section(node, section, project, *, preview_last):
    bodies = node.findall(f"{HTML}body")
    require(len(bodies) == 1 and len(bodies[0]) == 1 and bodies[0][0].tag == f"{HTML}section",
            f"Expected exactly one body section in {section.id}")
    body = bodies[0]
    require(not (body.text or "").strip(), f"Unexpected text outside the section in {section.id}")
    for element in body.iter():
        require(not (element.tail or "").strip(), f"Unexpected text after an element in {section.id}")
    container = body[0]
    require(not (container.text or "").strip(), f"Unexpected text inside section {section.id}")
    children = list(container)
    if section.show_heading:
        require(children and children[0].tag == f'{HTML}h1' and len(children[0]) == 0 and children[0].text == section.title,
                f'Invalid heading for {section.id}')
    position = int(section.show_heading)
    for block in section.blocks:
        name = f"{section.id} at element {position}"
        if "target" in block:
            for paragraph in block["target"]:
                require(position < len(children) and children[position].tag == f"{HTML}p"
                        and not len(children[position]) and children[position].text == paragraph,
                        f"Missing or changed translation in {name}")
                position += 1
        elif "figure" in block:
            figure = project.figures[block["figure"]]
            require(position < len(children) and children[position].tag == f"{HTML}figure",
                    f"Missing figure in {name}: {figure.id}")
            element = children[position]
            figure_tags = [f"{HTML}img"] + ([f"{HTML}figcaption"] if figure.caption else [])
            require([child.tag for child in element] == figure_tags and not (element.text or "").strip(),
                    f"Unexpected figure content in {name}: {figure.id}")
            image = element[0]
            require(len(image) == 0 and not (image.text or "").strip(), f"Unexpected image content in {name}")
            captions = list(element[1]) if figure.caption else []
            if figure.caption:
                require(not (element[1].text or "").strip() and all(p.tag == f"{HTML}p" and len(p) == 0 for p in captions),
                        f"Unexpected caption content in {name}")
            require(
                element.get("id") == f"figure-{figure.id}"
                and image is not None and image.get("src") == figure.href
                and image.get("alt") == figure.alt and [caption.text for caption in captions] == figure.caption,
                f"Incorrect figure placement or caption in {name}: {figure.id}",
            )
            position += 1
        else:
            require(position < len(children) and children[position].tag == f"{HTML}hr"
                    and len(children[position]) == 0 and not (children[position].text or "").strip(),
                    f"Missing scene break in {name}")
            position += 1
    if preview_last:
        require(position < len(children) and children[position].tag == f"{HTML}p"
                and len(children[position]) == 0 and children[position].text == project.preview_note, "Missing partial export endpoint")
        position += 1
    require(position == len(children), f"Unexpected content in {section.id}")


def verify_editorial(project):
    blocking = [issue for issue in project.editorial_issues if issue['blocking']]
    require(not blocking, f"Resolve blocking glossary or punctuation findings: {summarize(blocking)}")


def verify_export_ready(project):
    require(not project.source_issues, f"Source review required before export: {summarize(project.source_issues)}")
    if any(issue["blocking"] for issue in project.scope_issues):
        raise InvalidProject(f"Source inventory integrity review required before export: {summarize(project.scope_issues)}")
    require(not project.fidelity_issues, f"Fidelity review required before export: {summarize(project.fidelity_issues)}")
    verify_editorial(project)


def verify_epub(path, project):
    verify_export_ready(project)
    require(project.sections, "The checkpoint has no reviewed content")
    with ZipFile(path) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        require(len(names) == len(entries) and archive.testzip() is None, "Invalid or duplicate archive members")
        require(entries and entries[0].filename == "mimetype" and entries[0].compress_type == ZIP_STORED
                and archive.read("mimetype") == b"application/epub+zip", "Invalid EPUB mimetype entry")
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        roots = container.findall(".//{*}rootfile")
        require(len(roots) == 1 and roots[0].get("full-path") == "EPUB/package.opf", "Invalid EPUB rootfile")
        package = ET.fromstring(archive.read("EPUB/package.opf"))
        document = project.document
        require(package.tag == f"{OPF}package" and package.get("version") == "3.0", "Invalid EPUB package")
        require(package.findtext(f"{OPF}metadata/{DC}title") == project.title
                and package.findtext(f"{OPF}metadata/{DC}language") == document["target_language"],
                "Exported title or language differs from the reviewed checkpoint")

        manifest = package.findall(f"{OPF}manifest/{OPF}item")
        expected = {"nav": ("nav.xhtml", "application/xhtml+xml", "nav"),
                    "css": ("book.css", "text/css", None)}
        expected.update({f"section-{section.id}": (section.href, "application/xhtml+xml", None)
                         for section in project.sections})
        expected.update({f"art-{figure.id}": (figure.href, figure.media_type, "cover-image" if figure.cover else None)
                         for figure in project.figures.values()})
        actual = {item.get("id"): (item.get("href"), item.get("media-type"), item.get("properties"))
                  for item in manifest}
        require(len(manifest) == len(actual) and actual == expected, "Incorrect EPUB resource manifest")
        require({f"EPUB/{item[0]}" for item in expected.values()} <= names, "Missing packaged resource")
        spine = package.find(f"{OPF}spine")
        expected_spine = [f"section-{section.id}" for section in project.sections]
        require(spine is not None and [item.get("idref") for item in spine] == expected_spine
                and spine.get("page-progression-direction") == document["page_progression"],
                "Incorrect EPUB reading order or direction")
        nav = ET.fromstring(archive.read("EPUB/nav.xhtml")).find(f".//{HTML}nav")
        require(nav is not None and nav.get(EPUB_TYPE) == "toc", "Missing EPUB table of contents")
        links = [(link.get("href"), link.text) for link in nav.findall(f".//{HTML}a")]
        require(links == [(section.href, section.title) for section in project.sections],
                "Incorrect EPUB table of contents links or titles")
        for index, section in enumerate(project.sections):
            node = ET.fromstring(archive.read(f"EPUB/{section.href}"))
            require(node.get(XML_LANG) == document["target_language"] and node.get("dir") == document["direction"],
                    f"Incorrect language or direction in section: {section.id}")
            verify_section(node, section, project,
                           preview_last=not project.complete and index + 1 == len(project.sections))
        for figure in project.figures.values():
            require(archive.read(f"EPUB/{figure.href}") == figure.read(),
                    f"Packaged figure differs from the reviewed asset: {figure.id}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--epub", type=Path)
    parser.add_argument("--summary", action="store_true", help="Show progress, counts and first findings after full validation")
    args = parser.parse_args()
    try:
        project = read_project(args.manifest)
        checkpoint = project.checkpoint(summary=args.summary)
        if args.require_complete and not project.complete:
            raise InvalidProject(f"Incomplete checkpoint: {json.dumps(checkpoint, ensure_ascii=True)}")
        if args.epub:
            verify_epub(args.epub, project)
            checkpoint["epub_verified"] = True
        print(json.dumps(checkpoint, ensure_ascii=True, indent=2))
        require(not project.source_issues, "Source review required; accepted translations were retained")
        verify_editorial(project)
        require(not any(i.get('blocking') for i in project.scope_issues), 'Source inventory integrity review required')
    except (BadZipFile, ET.ParseError, KeyError, OSError, ValueError) as exc:
        parser.exit(1, f"Validation failed: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
