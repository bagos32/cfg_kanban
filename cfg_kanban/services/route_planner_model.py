"""Pure, bounded single-day planning contract. The mock never calls a routing service."""
from contextvars import ContextVar
import datetime as dt
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import hashlib
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

PROVIDER = 'Mock (test only)'
_GOOGLE_APPLICATION_WRITE = ContextVar('cfg_google_application_write', default=False)
MYT = dt.timezone(dt.timedelta(hours=8))
DEFAULT_TIMEZONE = 'Asia/Kuala_Lumpur'
MAX_STOPS = 50
MOCK_NOTICE = 'Mock fixture only: reversed flexible order and ten-minute legs; no road, traffic or savings estimate.'
_WINDOW_FIELDS = ('planner_window_start', 'planner_window_end')
_MICROSECONDS_PER_SECOND = 1_000_000


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), default=str, allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def number(value, label, *, integer=False, maximum=1_000_000_000):
    try:
        if isinstance(value, bool):
            raise ValueError()
        result = Decimal(str(value))
        if not result.is_finite() or result <= 0 or result > maximum:
            raise ValueError()
        if integer and result != result.to_integral_value():
            raise ValueError()
        return result
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f'{label} must be a positive finite {"whole number" if integer else "number"}') from None


def planning_zone(value=None):
    name = DEFAULT_TIMEZONE if value in (None, '') else value
    try:
        if not isinstance(name, str) or len(name) > 100:
            raise ValueError()
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError('Select a valid IANA planning timezone, such as Asia/Kuala_Lumpur or Europe/Berlin') from None


def clock(value, date, timezone=None):
    text = str(value or '')
    if text.count(':') in (1, 2) and len(text.split(':')[0]) == 1:
        text = '0' + text
    if len(text) == 5:
        text += ':00'
    try:
        time = dt.time.fromisoformat(text)
        if time.tzinfo or time.microsecond:
            raise ValueError()
        naive = dt.datetime.combine(date, time)
    except (ValueError, TypeError):
        raise ValueError('Enter a valid local time (HH:MM or HH:MM:SS)') from None
    zone = planning_zone(timezone)
    candidates = [naive.replace(tzinfo=zone, fold=fold) for fold in (0, 1)]
    valid = [value for value in candidates
        if value.astimezone(dt.timezone.utc).astimezone(zone).replace(tzinfo=None) == naive]
    if not valid:
        raise ValueError('This local planning time does not exist during the daylight-saving transition')
    if len({value.utcoffset() for value in valid}) != 1:
        raise ValueError('This local planning time is ambiguous during the daylight-saving transition; choose another time')
    # Fixed offsets make arithmetic absolute across a shift containing a DST transition.
    return dt.datetime.fromisoformat(valid[0].isoformat())


def point(value, label):
    if not isinstance(value, dict) or set(value) != {'latitude', 'longitude'}:
        raise ValueError(f'{label}: save one verified entrance pin')
    for key, bound in [('latitude', 90), ('longitude', 180)]:
        try:
            n = Decimal(str(value[key]))
            if isinstance(value[key], bool) or not n.is_finite() or abs(n) > bound:
                raise ValueError()
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError(f'{label}: invalid {key}') from None
    return {key: float(value[key]) for key in ('latitude', 'longitude')}


def readiness(snapshot):
    """Return every modelling blocker; do not change the input or any operational record."""
    errors = list(snapshot.get('errors') or [])
    warnings = [MOCK_NOTICE]
    trip, setup = snapshot['trip'], snapshot.get('settings') or {}
    timezone = setup.get('planning_timezone') or DEFAULT_TIMEZONE
    if not setup.get('enabled'):
        errors.append('Enable the company Mock Route Planner Settings for this test pilot')
    if setup.get('provider') != PROVIDER:
        errors.append('Only the mock provider is supported in this package')
    if not trip.get('planner_enabled'):
        errors.append('Enable Mock Route Planner on this Draft Trip')
    if not trip.get('planner_load_verified'):
        errors.append('Confirm packed-weight conversions, vehicle/site access and volume/segregation fit on the Trip')
    model = {'vehicle_label': 'V0001', 'shipments': [], 'preserve_order': trip.get('sequence_policy') == 'Planned Order'}
    if model['preserve_order']:
        warnings.append('Planned Order is preserved. Change the manual Draft order first if another order is required.')
    try:
        date = dt.date.fromisoformat(str(trip['trip_date']))
        if trip.get('expected_return_date') and str(trip['expected_return_date']) != str(date):
            raise ValueError('This pilot supports one day; Expected Return Date must equal Trip Date or be blank')
        start, end = clock(setup.get('shift_start'), date, timezone), clock(setup.get('shift_end'), date, timezone)
        if end <= start:
            raise ValueError('The single-day return deadline must be after the departure time')
        model.update(start_time=start.isoformat(), end_time=end.isoformat(),
                     start_location=point(setup.get('start_pin'), 'Depot start gate'),
                     end_location=point(setup.get('end_pin'), 'Depot return gate'),
                     capacity_grams=int(number(setup.get('capacity_grams'), 'Usable payload (grams)', integer=True)))
    except (KeyError, ValueError) as exc:
        errors.append(str(exc))
        date = None
    if not setup.get('gates_verified'):
        errors.append('Verify both depot gates in Mock Route Planner Settings')
    stops = snapshot.get('stops') or []
    try:
        stop_limit = int(number(setup.get('max_stops'), 'Maximum visits', integer=True, maximum=MAX_STOPS))
    except ValueError as exc:
        errors.append(str(exc)); stop_limit = MAX_STOPS
    if not 1 <= len(stops) <= stop_limit:
        errors.append('The stop count exceeds the configured pilot limit, or there are no stops')
    keys = [s.get('stop_key') for s in stops]
    if len(set(keys)) != len(keys) or any(not key for key in keys):
        errors.append('Every visit must retain a distinct stable stop identity')
    demand = {}; total = 0
    identities = set()
    for row in snapshot.get('lines') or []:
        identity = (row.get('sales_order'), row.get('sales_order_item'))
        if identity in identities:
            errors.append(f'Duplicate Sales Order Item assignment: {identity[0]} / {identity[1]}')
        identities.add(identity)
        if row.get('stop_key') not in keys:
            errors.append(f'Order {identity[0]} / {identity[1]} has no matching delivery visit')
        if not row.get('is_stock_item'):
            continue
        try:
            qty = number(row.get('planned_qty'), 'Assigned stock quantity')
            grams = number(row.get('planner_grams_per_stock_uom'), 'Packed grams per Stock UOM')
            load = int((qty * grams).to_integral_value(rounding=ROUND_CEILING))
            demand[row.get('stop_key')] = demand.get(row.get('stop_key'), 0) + load
            total += load
        except ValueError as exc:
            errors.append(f'{identity[0]} / {row.get("item_code")}: {exc}')
    if total > model.get('capacity_grams', 0):
        errors.append(f'Packed load {total} g exceeds usable payload {model.get("capacity_grams", 0)} g')
    for index, stop in enumerate(stops):
        label = f'S{index + 1:04d}'
        prefix = f'Stop {index + 1} ({stop.get("site_name") or stop.get("stop_key")})'
        try:
            if stop.get('stop_purpose') != 'Delivery' or stop.get('cancelled'):
                raise ValueError('Only uncancelled confirmed Delivery stops are supported in this pilot')
            if not stop.get('pin_verified'):
                raise ValueError('Verify the Customer Site entrance pin')
            pin = point(stop.get('pin'), prefix)
            seconds = number(stop.get('planner_service_minutes'), 'Service minutes', maximum=480) * 60
            if seconds != seconds.to_integral_value():
                raise ValueError('Service duration must resolve to whole seconds')
            if not demand.get(stop.get('stop_key')):
                raise ValueError('Assign at least one submitted stock Sales Order Item to this visit')
            if date is None:
                continue
            opening = clock(stop.get('planner_window_start'), date, timezone)
            closing = clock(stop.get('planner_window_end'), date, timezone)
            latest = closing - dt.timedelta(seconds=int(seconds)) if stop.get('planner_finish_by_close') else closing
            if latest < opening or closing <= opening or opening < start or closing > end:
                raise ValueError('Receiving window/service duration must fit the same-day departure and return window')
            model['shipments'].append(dict(label=label, arrival_location=pin, service_seconds=int(seconds),
                earliest_start=opening.isoformat(), latest_start=latest.isoformat(), load_grams=demand[stop['stop_key']]))
        except ValueError as exc:
            errors.append(f'{prefix}: {exc}')
    return dict(ready=not errors, errors=errors, warnings=warnings, planning_timezone=timezone,
                model=model if not errors else None, total_load_grams=total)


def timestamp(value):
    try:
        result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.tzinfo is None:
            raise ValueError()
        return result
    except (ValueError, TypeError, AttributeError):
        raise ValueError('Proposal contains an invalid or undated service time') from None


def mock_solve(model):
    """A deterministic contract fixture, deliberately not a route optimizer."""
    shipments = list(model['shipments'])
    if not model['preserve_order']:
        shipments.reverse()
    current = timestamp(model['start_time'])
    visits = []
    for shipment in shipments:
        current = max(current + dt.timedelta(minutes=10), timestamp(shipment['earliest_start']))
        visits.append(dict(shipment_label=shipment['label'], start_time=current.isoformat()))
        current += dt.timedelta(seconds=shipment['service_seconds'])
    return dict(vehicle_label=model['vehicle_label'], visits=visits, skipped_shipments=[],
                end_time=(current + dt.timedelta(minutes=10)).isoformat())


def validate_proposal(model, response):
    """Never accept an omitted, unknown, duplicated, late or wrong-vehicle mandatory visit."""
    if not isinstance(response, dict) or response.get('vehicle_label') != model['vehicle_label']:
        raise ValueError('Proposal contains the wrong vehicle')
    if set(response) != {'vehicle_label', 'visits', 'skipped_shipments', 'end_time'}:
        raise ValueError('Mock response contains unsupported or missing fields')
    if response.get('skipped_shipments') != []:
        raise ValueError('Proposal skipped a mandatory delivery; keep the manual Trip')
    visits = response.get('visits')
    if not isinstance(visits, list) or len(visits) != len(model['shipments']) or len(visits) > MAX_STOPS:
        raise ValueError('Proposal must contain every mandatory visit exactly once')
    expected = {row['label']: row for row in model['shipments']}
    if any(not isinstance(row, dict) or set(row) != {'shipment_label', 'start_time'} for row in visits):
        raise ValueError('Mock visits contain unsupported or missing fields')
    labels = [row.get('shipment_label') if isinstance(row, dict) else None for row in visits]
    if any(not isinstance(label, str) for label in labels) or len(set(labels)) != len(labels) or set(labels) != set(expected):
        raise ValueError('Proposal contains duplicate, unknown or missing visits')
    if model['preserve_order'] and labels != list(expected):
        raise ValueError('Proposal changed the required Planned Order')
    current = timestamp(model['start_time'])
    for row in visits:
        shipment = expected[row['shipment_label']]
        service = timestamp(row.get('start_time'))
        if service < current or not timestamp(shipment['earliest_start']) <= service <= timestamp(shipment['latest_start']):
            raise ValueError(f'{shipment["label"]}: proposed service is out of sequence or outside its receiving window')
        current = service + dt.timedelta(seconds=shipment['service_seconds'])
    end = timestamp(response.get('end_time'))
    if end < current or end > timestamp(model['end_time']):
        raise ValueError('Proposal cannot return within the single-day shift')
    return labels


def planning_metadata(doc):
    return dict(enabled=bool(doc.get('planner_enabled')), verified=bool(doc.get('planner_load_verified')),
        stops=sorted((row.stop_key, str(row.get('planner_service_minutes') or ''),
            str(row.get('planner_assisted_service_minutes') or ''), str(row.get('planner_window_start') or ''), str(row.get('planner_window_end') or ''),
            bool(row.get('planner_finish_by_close'))) for row in doc.stops
            if any(row.get(f) for f in ('planner_service_minutes', 'planner_assisted_service_minutes', 'planner_window_start', 'planner_window_end', 'planner_finish_by_close'))),
        lines=sorted((row.sales_order, row.sales_order_item, str(row.get('planner_grams_per_stock_uom') or ''))
                     for row in doc.orders if row.get('planner_grams_per_stock_uom')))


def _planning_value(value, kind):
    """Compare native DB and Desk field values without rounding or changing them."""
    empty = value is None or value == ''
    if kind in ('number', 'check'):
        if empty:
            return False if kind == 'check' else Decimal(0)
        if kind == 'check' and isinstance(value, bool):
            return value
        if not isinstance(value, bool):
            try:
                number_value = Decimal(str(value))
                if number_value.is_finite():
                    if kind == 'number':
                        return number_value
                    if number_value in (0, 1):
                        return bool(number_value)
            except (InvalidOperation, ValueError, TypeError):
                pass
    elif kind == 'time':
        if empty:
            return None
        if isinstance(value, dt.timedelta):
            micros = (value.days * 86400 + value.seconds) * 1000000 + value.microseconds
            if 0 <= micros < 86400 * 1000000:
                return ('time', micros)
        else:
            try:
                time_value = value
                if isinstance(value, str):
                    parts = value.split(':')
                    if (len(parts) not in (2, 3) or len(parts[0]) not in (1, 2)
                            or not parts[0].isdigit() or len(parts[1]) != 2 or not parts[1].isdigit()):
                        raise ValueError()
                    if len(parts) == 3:
                        seconds = parts[2].split('.')
                        if (len(seconds) > 2 or len(seconds[0]) != 2 or not seconds[0].isdigit()
                                or len(seconds) == 2 and (not 1 <= len(seconds[1]) <= 6 or not seconds[1].isdigit())):
                            raise ValueError()
                    text = value if len(parts[0]) == 2 else '0' + value
                    time_value = dt.time.fromisoformat(text)
                if isinstance(time_value, dt.time) and time_value.tzinfo is None:
                    return ('time', (time_value.hour * 3600 + time_value.minute * 60 + time_value.second) * 1000000 + time_value.microsecond)
            except (ValueError, TypeError):
                pass
    # Invalid, timezone-bearing or over-precision inputs never equal a valid field.
    return ('invalid', type(value).__name__, str(value))


def _comparable_planning_metadata(doc):
    """Guard-only view: keep planning_metadata's existing hashes and saved approvals intact."""
    stops = []
    for row in doc.stops:
        values = tuple(_planning_value(row.get(f), kind) for f, kind in (
            ('planner_service_minutes', 'number'), ('planner_assisted_service_minutes', 'number'),
            ('planner_window_start', 'time'), ('planner_window_end', 'time'), ('planner_finish_by_close', 'check')))
        if any(values):
            stops.append((row.stop_key, *values))
    lines = []
    for row in doc.orders:
        weight = _planning_value(row.get('planner_grams_per_stock_uom'), 'number')
        if weight:
            lines.append((row.sales_order, row.sales_order_item, weight))
    return dict(enabled=_planning_value(doc.get('planner_enabled'), 'check'),
        verified=_planning_value(doc.get('planner_load_verified'), 'check'),
        stops=sorted(stops, key=lambda row: str(row[0] or '')),
        lines=sorted(lines, key=lambda row: tuple(str(value or '') for value in row[:2])))


def canonical_planning_metadata(doc):
    """Stable JSON-ready values for new fingerprints; legacy metadata stays unchanged."""
    def encode_value(value):
        if isinstance(value, Decimal):
            if not value:
                return ('number', 0, (0,), 0)
            sign, digits, exponent = value.as_tuple()
            digits = list(digits)
            while digits[-1] == 0:
                digits.pop()
                exponent += 1
            return ('number', sign, tuple(digits), exponent)
        if isinstance(value, dict):
            return {key: encode_value(item) for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [encode_value(item) for item in value]
        return value
    return encode_value(_comparable_planning_metadata(doc))


def _acceptance_facts(doc):
    """Compare protected facts across native DB datetimes and Desk JSON transport.

    Link identities stay exact. Only the datetime representation is normalized;
    precision and timezone information are never discarded or guessed.
    """
    values = [(doc.get(field) or None) if doc else None for field in
              ('planner_accepted_run', 'planner_accepted_by', 'planner_accepted_on')]
    if isinstance(values[2], str):
        try:
            values[2] = dt.datetime.fromisoformat(values[2])
        except ValueError:
            pass  # An invalid supplied timestamp still differs from its saved value.
    return tuple(values)


def _stabilize_trip_windows(doc, before, editable):
    """Store new windows in whole seconds and preserve protected legacy precision."""
    old_stops = {row.stop_key: row for row in before.stops} if before else {}
    preserve_legacy = not editable or bool(before and any(
        before.get(field) or doc.get(field)
        for field in ('planner_accepted_run', 'google_route_application')
    ))
    for row in doc.stops:
        old_row = old_stops.get(row.stop_key) if preserve_legacy else None
        for field in _WINDOW_FIELDS:
            value = _planning_value(row.get(field), 'time')
            if not value or value[0] != 'time':
                continue
            seconds, fraction = divmod(value[1], _MICROSECONDS_PER_SECOND)
            old = _planning_value(old_row.get(field), 'time') if old_row else None
            if old and old[0] == 'time':
                old_seconds, old_fraction = divmod(old[1], _MICROSECONDS_PER_SECOND)
                if old_fraction and old_seconds == seconds and (not fraction or value == old):
                    # Desk can send just the visible seconds for a historical value.
                    if value != old:
                        row.set(field, old_row.get(field))
                    continue
            if editable and fraction:
                row.set(field, str(dt.timedelta(seconds=seconds)).zfill(8))


def protect_trip_metadata(doc, before):
    """Default-off fields do not change ordinary execution hashes or require a provider."""
    internal = bool((getattr(doc, 'flags', None) or {}).get('cfg_route_planner'))
    if not internal and _acceptance_facts(doc) != _acceptance_facts(before):
        raise ValueError('Route planner acceptance facts are controlled; use Accept Mock Proposal')
    fields = ('google_route_application', 'google_route_applied_by', 'google_route_applied_on')
    google = [(doc.get(f) or None) if doc else None for f in fields]
    previous = [(before.get(f) or None) if before else None for f in fields]
    for values in (google, previous):
        if isinstance(values[2], str):
            try:
                values[2] = dt.datetime.fromisoformat(values[2])
            except ValueError:
                pass
    if not _GOOGLE_APPLICATION_WRITE.get() and google != previous:
        raise ValueError('Google application facts are controlled; use Apply Google Proposal')
    editable = before is None or (
        before.state == doc.state == 'Draft'
        and not (before.dispatch_plans or before.get('open_route_plan') or before.get('dispatch_generated_on'))
        and before.get('driver_route_state') in (None, '', 'Not Started')
    )
    _stabilize_trip_windows(doc, before, editable)
    if not editable and _comparable_planning_metadata(doc) != _comparable_planning_metadata(before):
        raise ValueError('Change planner inputs only on an editable Draft before generating dispatch work')
