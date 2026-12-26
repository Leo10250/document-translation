"""Read a project's prose guidance and check term spellings and punctuation."""

import json
import re

from source_files import digest


NAME_SEPARATOR = re.compile(r"(?<=[ァ-ヺー])[=＝](?=[ァ-ヺー])")


def register_note(profile):
    note = profile.get("register", "")
    if not isinstance(note, str):
        raise ValueError("The editorial register note must be text")
    return note.strip()


def profile_hints(profile, passages, *, include_glossary=True):
    """Select guidance for one draft. Join columns before looking up split names."""
    hints = {}
    note = register_note(profile)
    if note:
        hints["register"] = note
    if include_glossary and "glossary" in profile:
        entries, matcher = glossary_matcher(profile["glossary"])
        if matcher:
            terms = {}
            source = "".join(passages)
            for match in matcher.finditer(source):
                form = match.group()
                _, target, accepted, _, verified, _ = entries[form]
                status = "verified" if verified else "provisional"
                terms.setdefault(status, {})[form] = target if len(accepted) == 1 else accepted
            # OCR can alternate widths within katakana names. Offer the spelling as a hint
            # without changing source text, explicit aliases or blocking glossary checks.
            alternate = NAME_SEPARATOR.sub(lambda m: "＝" if m[0] == "=" else "=", source)
            if alternate != source:
                for match in matcher.finditer(alternate):
                    original = source[match.start():match.end()]
                    if original in entries or not NAME_SEPARATOR.search(original):
                        continue
                    _, target, accepted, _, _, _ = entries[match.group()]
                    terms.setdefault("provisional", {})[original] = target if len(accepted) == 1 else accepted
            if terms:
                hints["glossary"] = terms
    return hints


def inline_json(value):
    """Keep project context on a single physical line, including Unicode line breaks."""
    quoted = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    for char in "\x85\u2028\u2029":
        quoted = quoted.replace(char, f"\\u{ord(char):04x}")
    return quoted


def hint_lines(hints):
    """Keep examples and terms separate from the numbered source and draft."""
    for key in ("register", "glossary"):
        if hints.get(key):
            yield f"{key} {inline_json(hints[key])}"


def words(values, name):
    if not isinstance(values, list) or any(not isinstance(s, str) or not s.strip() for s in values):
        raise ValueError(f"{name} must be a list of nonempty strings")
    return values


def string(value, name):
    return words([value], name)[0]


def pair(value, name):
    if len(words(value, name)) != 2 or any(len(c) != 1 for c in value):
        raise ValueError(f"{name} must contain two single-character marks")
    return tuple(value)


def glossary_matcher(glossary):
    """Use the same spelling, alias and longest-match rules for hints and checks."""
    if not isinstance(glossary, dict) or not isinstance(glossary.get("entries"), list):
        raise ValueError("Glossary entries must be an array")
    entries = {}
    for entry in glossary["entries"]:
        if not isinstance(entry, dict) or entry.get("status") not in ("verified", "provisional"):
            raise ValueError("Each glossary entry needs a verified or provisional status")
        source = string(entry.get("source"), "Glossary source")
        target = string(entry.get("target"), f"Target for {source}")
        forms = [source, *words(entry.get("source_aliases", []), f"Source aliases for {source}")]
        accepted = [target, *words(entry.get("allowed", []), f"Allowed targets for {source}")]
        forbidden = words(entry.get("forbidden", []), f"Forbidden targets for {source}")
        needs_target = entry.get("require_target", True)
        if type(needs_target) is not bool or set(accepted).intersection(forbidden):
            raise ValueError(f"Conflicting target policy for {source}")
        for form in forms:
            if form in entries:
                raise ValueError(f"Duplicate glossary source form {form}")
            entries[form] = source, target, accepted, forbidden, entry["status"] == "verified", needs_target
    ordered = sorted(entries, key=lambda s: (-len(s), s))
    matcher = re.compile("|".join(map(re.escape, ordered))) if entries else None
    return entries, matcher


def check_editorial(profile, sections):
    """Return blocking issues and advice while retaining exact target locations."""
    if not isinstance(profile, dict) or type(profile.get("schema_version")) is not int or profile["schema_version"] != 1:
        raise ValueError("Expected an editorial profile with schema_version 1")
    register_note(profile)
    glossary = profile.get("glossary")
    entries, matcher = glossary_matcher(glossary)

    exceptions = {}
    if not isinstance(glossary.get("exceptions", []), list):
        raise ValueError("Glossary exceptions must be an array")
    for entry in glossary.get("exceptions", []):
        if not isinstance(entry, dict):
            raise ValueError("Each glossary exception must be an object")
        term = string(entry.get("source"), "Glossary exception source")
        fingerprint = string(entry.get("block_digest"), "Glossary exception block digest")
        if term not in entries or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError("A glossary exception must identify a source term and an exact block digest")
        exceptions[term, fingerprint] = string(entry.get("reason"), "Glossary exception reason")

    punctuation = profile.get("punctuation", {})
    if not isinstance(punctuation, dict):
        raise ValueError("Punctuation profile must be an object")
    quotes = [pair(punctuation[key],key) for key in ("ordinary_dialogue","special_dialogue") if key in punctuation]
    additional = punctuation.get("paired_marks", [])
    if not isinstance(additional, list):
        raise ValueError("paired_marks must be an array")
    pairs = quotes + [pair(value,"Paired marks") for value in additional]
    pair_marks = [c for p in pairs for c in p]
    prohibited = set(words(punctuation.get("forbidden_marks",[]),"Forbidden marks"))
    terminal = set(words(punctuation.get("terminal_before_close",[]),"Terminal marks"))
    paragraph_spans = punctuation.get("allow_quotes_across_paragraphs",False)
    if (len(set(pair_marks))!=len(pair_marks) or set(pair_marks)&prohibited
            or any(len(c)!=1 for c in prohibited|terminal) or type(paragraph_spans) is not bool):
        raise ValueError("Conflicting punctuation marks or invalid paragraph-spanning option")
    if not (pairs or prohibited):
        raise ValueError("Configure punctuation checks with paired marks or forbidden marks")
    openers, closers = dict(pairs), set(b for _,b in pairs)
    dialogue_closers = {b for _,b in quotes}
    abnormalities = []
    longest = max(map(len, entries), default=0)
    for section, blocks in sections:
        stack = []
        previous = None
        for number, block in enumerate(blocks,1):
            targets = block.get("target",[])
            if not targets:
                previous = None
                continue
            source, target = "".join(block["source"]), "\n".join(targets)
            if matcher and previous and longest > 1:
                prev_number, prev = previous
                left = "".join(prev["source"])[1-longest:]
                right = source[:longest-1]
                joined = left + right
                forms = set()
                for start in range(len(left)):
                    match = matcher.match(joined, start)
                    if match and match.end() > len(left):
                        forms.add(entries[match.group()][0])
                for key in sorted(forms):
                    _, target_form, allowed, forbidden, _, needs_target = entries[key]
                    combined = "".join(prev["target"] + targets)
                    wrong = [variant for variant in forbidden if variant in combined]
                    missing = needs_target and not any(variant in combined for variant in allowed)
                    fingerprints = [digest({"source": part["source"], "target": part["target"]}) for part in (prev, block)]
                    if (missing or wrong) and not any((key, fingerprint) in exceptions for fingerprint in fingerprints):
                        abnormalities.append({"section": section, "block": number, "previous_block": prev_number,
                                              "code": "glossary_boundary", "source": key, "expected": target_form,
                                              "forbidden_present": wrong, "missing": missing, "blocking": False,
                                              "source_refs": prev.get("source_refs", []) + block.get("source_refs", [])})
            previous = (number, block)
            if matcher:
                forms = dict.fromkeys(entries[match.group()][0] for match in matcher.finditer(source))
                for form in forms:
                    key, target_form, allowed, forbidden, verified, needs_target = entries[form]
                    wrong = [variant for variant in forbidden if variant in target]
                    missing = needs_target and not any(variant in target for variant in allowed)
                    if (missing or wrong) and (key,digest({"source":block["source"],"target":targets})) not in exceptions:
                        abnormalities.append({"section":section,"block":number,"code":"glossary",
                                              "source":key,"expected":target_form,"forbidden_present":wrong,
                                              "missing":missing,"blocking":verified,
                                              "block_digest":digest({"source":block["source"],"target":targets}),
                                              "source_refs":block.get("source_refs",[])})
            for paragraph, text in enumerate(targets,1):
                location={"section":section,"block":number,"paragraph":paragraph}
                for offset, char in enumerate(text):
                    problem=None
                    if char in prohibited:
                        problem="forbidden_mark"
                    elif char in openers:
                        if stack and char in {a for a,_ in quotes} and stack[-1][0]==openers[char]:
                            problem="repeated_dialogue_level"
                        stack.append((openers[char],location|{"offset":offset+1}))
                    elif char in closers:
                        if not stack or stack[-1][0]!=char:
                            problem="unexpected_closing_mark"
                        else:
                            stack.pop()
                            if char in dialogue_closers and text[:offset].rstrip()[-1:] in terminal:
                                problem="terminal_mark_in_dialogue"
                    if problem:
                        abnormalities.append(location|{"offset":offset+1,"code":problem,"mark":char,"blocking":True})
                if not paragraph_spans and stack:
                    abnormalities.extend(origin|{"code":"unclosed_mark","expected":close,"blocking":True}
                                         for close,origin in stack)
                    stack.clear()
        abnormalities.extend(origin|{"code":"unclosed_mark","expected":close,"blocking":True}
                             for close,origin in stack)
    return abnormalities
