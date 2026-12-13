"""Shared checks for prepared fidelity packets and their declared coverage."""

from source_files import digest, read_json


PACKET_VERSION = 2


def text_blocks(data):
    return {f'{unit["id"]}:{i}': block for unit in data['units']
            for i, block in enumerate(unit['blocks'], 1) if 'target' in block}


def skipped_groups(data):
    return {f'skip:{i}': group for i, group in enumerate(data.get('coverage', {}).get('groups', []), 1)
            if 'skip' in group}


def review_groups(data):
    blocks, skips = text_blocks(data), skipped_groups(data)
    if blocks.keys() & skips.keys():
        raise ValueError('Text block and skipped group IDs collide. Rename the conflicting unit.')
    return blocks | skips


def payload(record):
    return {key: value for key, value in record.items() if key != 'id'}


def read_packet(path):
    packet = read_json(path)
    if type(packet.get('schema_version')) is not int or packet['schema_version'] != PACKET_VERSION:
        raise ValueError('Unsupported fidelity packet version. Prepare a fresh packet and review the batch again.')
    if packet.get('id') != digest(payload(packet)):
        raise ValueError('Prepared source packet changed. Prepare a fresh packet and review the batch again.')
    return packet


def verify_coverage(packet, record):
    try:
        order = packet['group_order']
        sources = packet['sources']
        pages = [page['id'] for page in packet['pages']]
        valid = (isinstance(order, list) and isinstance(sources, dict) and order
                 and len(order) == len(sources) and set(order) == sources.keys()
                 and pages and len(set(pages)) == len(pages)
                 and record.get('checked') == order and record.get('screenshots') == pages)
    except (KeyError, TypeError) as exc:
        raise ValueError('Invalid fidelity packet coverage') from exc
    if not valid:
        raise ValueError('Confirm every packet group and screenshot in reading order')


def verify_reviewed_sources(packet, result):
    """Check that the published source groups match the material reviewed."""
    groups = review_groups(result)
    skip_reasons = {key: group['skip'] for key, group in skipped_groups(result).items()}
    mismatch = 'Reviewed source groups differ from the prepared packet'
    try:
        sources = packet['sources']
        if groups.keys() != sources.keys() or skip_reasons != packet['skip_reasons']:
            raise ValueError(mismatch)
        for key, group in groups.items():
            rows = sources[key]
            if group['source_refs'] != [row['ref'] for row in rows]:
                raise ValueError(f'{key}: {mismatch}')
            if 'source' in group and group['source'] != [row['text'] for row in rows]:
                raise ValueError(f'{key}: {mismatch}')
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Invalid reviewed source groups') from exc
