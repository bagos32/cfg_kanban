"""Custody-only identity parsing. No lookups, permissions, or operational writes."""
import re
import uuid
from urllib.parse import parse_qs, unquote, urlparse

PREFIX = 'CFG:CUSTODY:ITEM:'


def text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise ValueError('Scan one valid item or saved home Location Card')
    # Optional AIM symbology identifier emitted by keyboard-wedge scanners.
    return re.sub(r'^\][A-Za-z][0-9]', '', value.strip(), count=1).strip()


def item_token(value):
    value = text(value)
    match = re.fullmatch(re.escape(PREFIX) + r'([0-9a-f]{32})', value, re.I)
    return PREFIX + match.group(1).lower() if match else None


def card_identity(value):
    value = text(value)
    try:
        parsed = urlparse(value)
        if parsed.scheme and parsed.netloc or parsed.path.startswith('/'):
            query, fragment = parse_qs(parsed.query), parse_qs(parsed.fragment)
            for key in ('action_card', 'card', 'card_number', 'qr', 'uuid'):
                candidate = (query.get(key) or fragment.get(key) or [None])[0]
                if candidate:
                    return unquote(candidate).strip()
            match = re.search(r'/cfg-kanban-card/([^/?#]+)/?$', parsed.path, re.I)
            if match:
                return unquote(match.group(1)).strip()
    except (TypeError, ValueError):
        pass
    return value


def _uuid(value):
    try:
        return uuid.UUID(value.lower()).hex
    except (ValueError, TypeError, AttributeError):
        return None


def matches_card(card, value):
    raw = text(value)
    aliases = [card.get(field) for field in ('name', 'card_number', 'qr_code', 'uuid') if card.get(field)]
    if raw in aliases:
        return True
    candidate = card_identity(raw)
    if candidate in aliases:
        return True
    canonical = _uuid(candidate)
    return bool(canonical and any(_uuid(alias) == canonical for alias in aliases))
