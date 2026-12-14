"""Build and verify a reflowable EPUB from accepted translation batches."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import NAMESPACE_URL, uuid5
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from validate import read_project, require, verify_editorial, verify_epub


CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
  <rootfiles>
    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""

STYLES = """
body { font-family: serif; line-height: 1.6; margin: 0 5%; }
p { margin: 0.6em 0; orphans: 2; widows: 2; }
figure { margin: 1em 0; text-align: center; break-inside: avoid; }
img { max-width: 100%; max-height: 86vh; width: auto; height: auto; }
figcaption, .partial-note { font-size: 0.9em; }
hr { margin: 1.6em auto; width: 25%; }
nav li { margin: 0.5em 0; }
"""


def xml_text(value):
    return escape(value).replace("\r", "&#13;")


def xml_attr(value):
    return xml_text(value).replace("\n", "&#10;").replace("\t", "&#9;")


def paragraphs(values):
    return "".join(f"<p>{xml_text(value)}</p>" for value in values)


def xhtml(document, title, content):
    language = document["target_language"]
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"
      lang="{language}" xml:lang="{language}" dir="{document["direction"]}">
  <head>
    <title>{xml_text(title)}</title>
    <link rel="stylesheet" type="text/css" href="book.css"/>
  </head>
  <body>{content}</body>
</html>"""


def render_section(section, project, *, preview_last):
    content = [f"<h1>{xml_text(section.title)}</h1>"] if section.show_heading else []
    for block in section.blocks:
        if "target" in block:
            content.append(paragraphs(block["target"]))
        elif "figure" in block:
            figure = project.figures[block["figure"]]
            caption = f"<figcaption>{paragraphs(figure.caption)}</figcaption>" if figure.caption else ""
            content.append(
                f'<figure id="figure-{figure.id}">'
                f'<img src="{figure.href}" alt="{xml_attr(figure.alt)}"/>{caption}</figure>'
            )
        else:
            content.append("<hr/>")
    if preview_last:
        content.append(f'<p class="partial-note">{xml_text(project.preview_note)}</p>')
    return xhtml(project.document, section.title, f'<section>{"".join(content)}</section>')


def render_package(project):
    document = project.document
    language = document["target_language"]
    edition = "full" if project.complete else f"partial-{project.units[project.reviewed - 1].id}"
    identifier = uuid5(NAMESPACE_URL, f'{document["id"]}/{language}/{edition}')
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    creator = f'<dc:creator>{xml_text(document["author"])}</dc:creator>' if "author" in document else ""
    manifest = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="css" href="book.css" media-type="text/css"/>',
    ]
    spine = []
    for section in project.sections:
        key = f"section-{section.id}"
        manifest.append(f'<item id="{key}" href="{section.href}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="{key}"/>')
    for figure in project.figures.values():
        cover = ' properties="cover-image"' if figure.cover else ""
        manifest.append(f'<item id="art-{figure.id}" href="{figure.href}" media-type="{figure.media_type}"{cover}/>')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id" xml:lang="{language}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="book-id">urn:uuid:{identifier}</dc:identifier>
    <dc:title>{xml_text(project.title)}</dc:title>
    <dc:language>{language}</dc:language>
    {creator}
    <meta property="dcterms:modified">{modified}</meta>
  </metadata>
  <manifest>{"".join(manifest)}</manifest>
  <spine page-progression-direction="{document["page_progression"]}">{"".join(spine)}</spine>
</package>"""


def write_epub(path, project):
    toc_title = project.document["toc_label"]
    links = "".join(
        f'<li><a href="{section.href}">{xml_text(section.title)}</a></li>'
        for section in project.sections
    )
    nav = xhtml(project.document, toc_title, f'<nav epub:type="toc"><h1>{xml_text(toc_title)}</h1><ol>{links}</ol></nav>')
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", b"application/epub+zip", compress_type=ZIP_STORED)
        archive.writestr("META-INF/container.xml", CONTAINER)
        archive.writestr("EPUB/package.opf", render_package(project))
        archive.writestr("EPUB/nav.xhtml", nav)
        archive.writestr("EPUB/book.css", STYLES)
        for index, section in enumerate(project.sections):
            preview_last = not project.complete and index + 1 == len(project.sections)
            archive.writestr(f"EPUB/{section.href}", render_section(section, project, preview_last=preview_last))
        for figure in project.figures.values():
            archive.writestr(f"EPUB/{figure.href}", figure.read())


def build(manifest, output, *, allow_partial):
    project = read_project(manifest)
    require(not project.source_issues, "Source review required before export: " + str(project.source_issues))
    require(not any(i.get('blocking') for i in project.scope_issues),
            'Source inventory integrity review required before export: ' + str(project.scope_issues))
    require(not project.fidelity_issues, "Fidelity review required before export: " + "; ".join(project.fidelity_issues))
    verify_editorial(project)
    require(project.sections, "No reviewed sections to export")
    require(project.complete or allow_partial, "Checkpoint incomplete. Use --allow-partial for a preview.")
    output = output.resolve()
    require(output.suffix.lower() == ".epub", "The output filename must end in .epub")
    require(output not in project.files, "The output would overwrite a project input")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as handle:
        staged = Path(handle.name)
    try:
        write_epub(staged, project)
        verify_epub(staged, project)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    try:
        project = build(args.manifest, args.output, allow_partial=args.allow_partial)
        scope = "Full" if project.complete else "Partial"
        print(f"{scope} EPUB verified through {project.reviewed} source units.")
    except (BadZipFile, ET.ParseError, KeyError, OSError, ValueError) as exc:
        parser.exit(1, f"Build failed: {exc}\n")


if __name__ == "__main__":
    main()
