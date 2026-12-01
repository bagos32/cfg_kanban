"""Bounded Google REST adapter; callers own permission checks and content retention.

No SDK import, credential discovery, HTTP request or persistence happens on import.
The current office Trip provider remains Mock; the queued probe uses VALIDATE_ONLY.
"""
import copy
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re
import time

from cfg_kanban.services import route_planner_model as model
from cfg_kanban.integrations import google_road_details as road

SCOPE = 'https://www.googleapis.com/auth/cloud-platform'
ENDPOINT = 'https://routeoptimization.googleapis.com/v1/projects/{project}:optimizeTours'
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CREDENTIAL_BYTES = 16384
DEADLINE_SECONDS = 60
SOLVE_SECONDS = 20
PROJECT = re.compile(r'[a-z][a-z0-9-]{4,28}[a-z0-9]\Z')
AUDIENCE = re.compile(r'//iam\.googleapis\.com/projects/[1-9][0-9]{5,}/locations/global/'
    r'workloadIdentityPools/[a-z0-9-]{4,32}/providers/[a-z0-9-]{4,32}\Z')
AWS_SOURCE = {
    'environment_id': 'aws1',
    'region_url': 'http://169.254.169.254/latest/meta-data/placement/availability-zone',
    'url': 'http://169.254.169.254/latest/meta-data/iam/security-credentials',
    'regional_cred_verification_url': 'https://sts.{region}.amazonaws.com?Action=GetCallerIdentity&Version=2011-06-15',
    'imdsv2_session_token_url': 'http://169.254.169.254/latest/api/token',
}
MESSAGES = {
    'DISABLED': 'Enable the site Google route connection probe explicitly.',
    'CONFIGURATION': 'Check the approved Google project and AWS federation configuration file.',
    'CONFIGURATION_CHANGED': 'The Google connection configuration changed; request a fresh check.',
    'COMPANY_PROFILE': 'Check this Company’s named Google profile, allowlist, billing country and agreement settings.',
    'DEPENDENCY': 'Install the pinned SDK packages in the separate Google runtime; leave Bench dependencies unchanged.',
    'RUNTIME_CONFIGURATION': 'Set cfg_google_route_python to a separate isolated venv/bin/python; do not use Bench Python.',
    'RUNTIME_PROCESS': 'The separate Google helper could not run; inspect its runtime setup before retrying.',
    'RUNTIME_PROTOCOL': 'The separate Google helper returned an invalid or oversized protocol response.',
    'RUNTIME_TIMEOUT': 'The separate Google helper exceeded its deadline and was stopped; request an explicit fresh check.',
    'AUTHENTICATION': 'AWS federation or service-account authentication failed; check the approved IAM bindings.',
    'PERMISSION': 'Google denied API access; check Route Optimization and quota-project permissions.',
    'QUOTA': 'Google rejected the request because of quota; review usage before an explicit retry.',
    'TIMEOUT': 'Google connection deadline exceeded; no automatic request retry was made.',
    'HTTP': 'Google returned an unsuccessful response; review the connection setup before retrying.',
    'RESPONSE': 'Google returned an invalid, oversized or unsupported response.',
    'VALIDATION': 'Google reported request validation errors or warnings.',
}


class RouteOptimizationError(ValueError):
    """Only fixed safe messages cross the adapter boundary, never provider exceptions."""
    def __init__(self, code):
        self.code = code
        super().__init__(MESSAGES[code])


def validate_credentials(project, info):
    """Accept only the reviewed AWS/IMDSv2 format, not arbitrary credential URLs/code."""
    if not isinstance(project, str) or not PROJECT.fullmatch(project) or not isinstance(info, dict):
        raise RouteOptimizationError('CONFIGURATION')
    allowed = {'type', 'universe_domain', 'audience', 'subject_token_type', 'token_url',
        'credential_source', 'service_account_impersonation_url'}
    email = r'([a-z][a-z0-9-]{4,28}[a-z0-9]@' + re.escape(project) + r'\.iam\.gserviceaccount\.com)'
    impersonation = re.fullmatch(r'https://iamcredentials\.googleapis\.com/v1/projects/-/'
        r'serviceAccounts/' + email + r':generateAccessToken', str(info.get('service_account_impersonation_url') or ''))
    if (set(info) - allowed or info.get('type') != 'external_account'
            or info.get('universe_domain', 'googleapis.com') != 'googleapis.com'
            or not isinstance(info.get('audience'), str) or not AUDIENCE.fullmatch(info['audience'])
            or info.get('subject_token_type') != 'urn:ietf:params:aws:token-type:aws4_request'
            or info.get('token_url') != 'https://sts.googleapis.com/v1/token'
            or info.get('credential_source') != AWS_SOURCE or not impersonation):
        raise RouteOptimizationError('CONFIGURATION')
    return impersonation.group(1)


def read_configuration(conf):
    if conf.get('cfg_google_route_probe_enabled') not in (1, '1', True):
        raise RouteOptimizationError('DISABLED')
    project = conf.get('cfg_google_route_project_id')
    try:
        path = Path(conf.get('cfg_google_route_credentials_file') or '')
        if not path.is_absolute() or path.stat().st_mode & 0o022:
            raise ValueError()
        with path.open('rb') as stream:
            raw = stream.read(MAX_CREDENTIAL_BYTES + 1)
        if len(raw) > MAX_CREDENTIAL_BYTES:
            raise ValueError()
        info = json.loads(raw)
        email = validate_credentials(project, info)
    except (OSError, ValueError, TypeError):
        raise RouteOptimizationError('CONFIGURATION') from None
    identity = hashlib.sha256(model.encode(dict(project=project, credentials=info)).encode()).hexdigest()
    return dict(project=project, credentials=info, service_account=email, fingerprint=identity)


def build_request(payload, mode='VALIDATE_ONLY'):
    """Project only dated, opaque single-vehicle planning inputs to Google's schema."""
    if mode not in ('VALIDATE_ONLY', 'DEFAULT_SOLVE'):
        raise ValueError('Use an explicit supported Google solving mode')
    required = {'vehicle_label', 'shipments', 'preserve_order', 'start_time', 'end_time',
        'start_location', 'end_location', 'capacity_grams'}
    if not isinstance(payload, dict) or set(payload) not in (required, required | {'road_options'}) or payload['vehicle_label'] != 'V0001':
        raise ValueError('Use the bounded single-vehicle planner model')
    if not isinstance(payload['preserve_order'], bool):
        raise ValueError('Specify the planned-order policy explicitly')
    start, end = model.timestamp(payload['start_time']), model.timestamp(payload['end_time'])
    if start.date() != end.date() or end <= start:
        raise ValueError('Use a dated single-day departure and return window')
    capacity = int(model.number(payload['capacity_grams'], 'Usable payload (grams)', integer=True))
    vehicle = dict(label='V0001', startLocation=model.point(payload['start_location'], 'Start gate'),
        endLocation=model.point(payload['end_location'], 'Return gate'),
        startTimeWindows=[dict(startTime=start.isoformat(), endTime=start.isoformat())],
        endTimeWindows=[dict(startTime=start.isoformat(), endTime=end.isoformat())],
        loadLimits={'grams': {'maxLoad': str(capacity)}}, costPerKilometer=1)
    if not isinstance(payload['shipments'], list) or not 1 <= len(payload['shipments']) <= model.MAX_STOPS:
        raise ValueError('Use one to fifty mandatory visits')
    shipments, total = [], 0
    for index, row in enumerate(payload['shipments'], 1):
        expected = {'label', 'arrival_location', 'service_seconds', 'earliest_start', 'latest_start', 'load_grams'}
        if not isinstance(row, dict) or set(row) != expected or row['label'] != f'S{index:04d}':
            raise ValueError('Every mandatory visit needs its original opaque label')
        opening, closing = model.timestamp(row['earliest_start']), model.timestamp(row['latest_start'])
        seconds = int(model.number(row['service_seconds'], 'Service seconds', integer=True, maximum=28800))
        weight = int(model.number(row['load_grams'], 'Packed load (grams)', integer=True))
        if opening < start or closing < opening or closing + timedelta(seconds=seconds) > end:
            raise ValueError('Every receiving window and service duration must fit the shift')
        total += weight
        shipments.append(dict(label=row['label'], allowedVehicleIndices=[0],
            loadDemands={'grams': {'amount': str(weight)}}, deliveries=[dict(
                arrivalLocation=model.point(row['arrival_location'], row['label']), duration=f'{seconds}s',
                timeWindows=[dict(startTime=opening.isoformat(), endTime=closing.isoformat())])]))
    if total > capacity:
        raise ValueError('Packed load exceeds usable payload')
    result = dict(globalStartTime=start.isoformat(), globalEndTime=end.isoformat(),
        vehicles=[vehicle], shipments=shipments)
    if payload['preserve_order']:
        result['precedenceRules'] = [dict(firstIndex=i, secondIndex=i + 1,
            firstIsDelivery=True, secondIsDelivery=True) for i in range(len(shipments) - 1)]
    policy = road.options(payload['road_options']) if 'road_options' in payload else None
    if policy and policy['costs_configured']:
        vehicle['costPerKilometer'] = policy['cost_per_km']
        vehicle['costPerHour'] = policy['cost_per_hour']
    if policy:
        vehicle['routeModifiers'] = dict(avoidTolls=policy['avoid_tolls'], avoidHighways=policy['avoid_highways'], avoidFerries=policy['avoid_ferries'])
    # A nonzero distance objective avoids Google warning 920. No optional penalty can skip an order.
    return dict(solvingMode=mode, timeout=f'{SOLVE_SECONDS}s', model=result,
        considerRoadTraffic=policy['traffic'] if policy else False, populatePolylines=bool(policy), populateTransitionPolylines=bool(policy),
        maxValidationErrors=10)


def parse_response(payload, response):
    """Normalize in memory; no raw Google response or metrics are retained here."""
    build_request(payload, 'DEFAULT_SOLVE')
    if not isinstance(response, dict):
        raise RouteOptimizationError('RESPONSE')
    if response.get('validationErrors'):
        raise RouteOptimizationError('VALIDATION')
    if response.get('skippedShipments'):
        raise ValueError('Google skipped a mandatory visit')
    routes = response.get('routes')
    if not isinstance(routes, list) or len(routes) != 1 or not isinstance(routes[0], dict):
        raise RouteOptimizationError('RESPONSE')
    route = routes[0]
    if route.get('vehicleLabel') != payload['vehicle_label'] or type(route.get('vehicleIndex', 0)) is not int or route.get('vehicleIndex', 0) != 0:
        raise ValueError('Google returned a different vehicle')
    visits = route.get('visits')
    if not isinstance(visits, list) or len(visits) != len(payload['shipments']):
        raise ValueError('Google must return every mandatory visit exactly once')
    normalized = []
    for visit in visits:
        if not isinstance(visit, dict):
            raise RouteOptimizationError('RESPONSE')
        index = visit.get('shipmentIndex', 0)  # Protobuf omits the default zero index.
        if (type(index) is not int or not 0 <= index < len(payload['shipments'])
                or visit.get('shipmentLabel') != payload['shipments'][index]['label']
                or type(visit.get('visitRequestIndex', 0)) is not int or visit.get('visitRequestIndex', 0) != 0
                or visit.get('isPickup', False) is not False
                or visit.get('visitType') not in (None, 'DELIVER_SHIPMENT')):
            raise ValueError('Google returned an unknown or incompatible delivery visit')
        normalized.append(dict(shipment_label=visit['shipmentLabel'], start_time=visit.get('startTime')))
    output = dict(vehicle_label=route['vehicleLabel'], visits=normalized,
        skipped_shipments=[], end_time=route.get('vehicleEndTime'))
    model.validate_proposal(payload, output)
    departure = model.timestamp(route.get('vehicleStartTime'))
    if departure != model.timestamp(payload['start_time']) or departure > model.timestamp(normalized[0]['start_time']):
        raise ValueError('Google changed the fixed departure time')
    if 'road_options' in payload:
        output['road'] = road.extract(payload, route)
        road.validate(payload, output)
    return output


def validate_proposal(payload, proposal):
    return road.validate(payload, proposal) if 'road_options' in payload else model.validate_proposal(payload, proposal)


class _IMDSv2Transport:
    """Require observed token-authenticated metadata; never permit IMDSv1 fallback.

    Tokens stay only in this transient request object. Only the verified boolean is
    returned to the helper. Google token exchange is gated on all metadata checks.
    """
    def __init__(self, request, configuration):
        self.request = request
        self.impersonation = configuration['credentials']['service_account_impersonation_url']
        self.tokens = set()
        self.successful = set()
        self.exchanges = set()

    @property
    def verified(self):
        return self.successful == {'region', 'role', 'credentials'} and bool(self.tokens)

    def __call__(self, url, method='GET', headers=None, **kwargs):
        method = method.upper()
        category = None
        source = AWS_SOURCE
        if url == source['imdsv2_session_token_url'] and method == 'PUT':
            category = 'token'
        elif method == 'GET':
            if url == source['region_url']:
                category = 'region'
            elif url == source['url']:
                category = 'role'
            elif re.fullmatch(re.escape(source['url']) + r'/[A-Za-z0-9+=,.@_-]{1,64}', url):
                category = 'credentials'
            token = next((v for k, v in (headers or {}).items() if k.lower() == 'x-aws-ec2-metadata-token'), None)
            if isinstance(token, str):
                token = token.encode()
            if category is None or token not in self.tokens:
                raise RouteOptimizationError('AUTHENTICATION')
        elif url in ('https://sts.googleapis.com/v1/token', self.impersonation) and method == 'POST':
            if not self.verified or url in self.exchanges:
                raise RouteOptimizationError('AUTHENTICATION')
            self.exchanges.add(url)  # SDK-internal retries must not resubmit an auth exchange.
        else:
            raise RouteOptimizationError('AUTHENTICATION')
        # Reject metadata redirects even inside SDK authentication, independently of caller.
        kwargs['allow_redirects'] = False
        response = self.request(url=url, method=method, headers=headers, **kwargs)
        if response.status == 200:
            if category == 'token':
                token = response.data.encode() if isinstance(response.data, str) else response.data
                if not isinstance(token, bytes) or not token or len(token) > 4096:
                    raise RouteOptimizationError('AUTHENTICATION')
                self.tokens.add(token)
            elif category:
                self.successful.add(category)
        return response


class GoogleRouteOptimizer:
    def __init__(self, configuration, *, require_imdsv2=False):
        self.require_imdsv2 = require_imdsv2
        self.imdsv2_verified = False
        self.configuration = copy.deepcopy(configuration)
        validate_credentials(configuration['project'], configuration['credentials'])

    def _post(self, payload, mode):
        return self._post_body(build_request(payload, mode))

    def _post_body(self, body):
        # Shared bounded OAuth/IMDSv2 transport; callers validate their operation schema.
        try:
            from google.auth import aws
            from google.auth.transport.requests import AuthorizedSession, Request
            import requests
        except ImportError:
            raise RouteOptimizationError('DEPENDENCY') from None
        deadline = time.monotonic() + DEADLINE_SECONDS
        transport = Request()
        transport.session.trust_env = False
        self.imdsv2_verified = False
        metadata = _IMDSv2Transport(transport, self.configuration) if self.require_imdsv2 else transport

        def bounded_request(*args, **kwargs):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RouteOptimizationError('TIMEOUT')
            kwargs['timeout'] = min(20, remaining)
            kwargs['allow_redirects'] = False
            return metadata(*args, **kwargs)

        try:
            credentials = aws.Credentials.from_info(self.configuration['credentials'], scopes=[SCOPE])
            credentials.refresh(bounded_request)
            if self.require_imdsv2:
                self.imdsv2_verified = metadata.verified
                if not self.imdsv2_verified:
                    raise RouteOptimizationError('AUTHENTICATION')
        except RouteOptimizationError:
            transport.session.close()
            raise
        except requests.exceptions.Timeout:
            transport.session.close()
            raise RouteOptimizationError('TIMEOUT') from None
        except Exception:
            transport.session.close()
            raise RouteOptimizationError('AUTHENTICATION') from None
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RouteOptimizationError('TIMEOUT')
            with AuthorizedSession(credentials, auth_request=bounded_request, max_refresh_attempts=0) as session:
                session.trust_env = False
                with session.post(ENDPOINT.format(project=self.configuration['project']), json=body,
                        headers={'X-Goog-User-Project': self.configuration['project']},
                        timeout=min(35, remaining), allow_redirects=False, stream=True) as response:
                    code = response.status_code
                    if code != 200:
                        category = {400: 'VALIDATION', 401: 'AUTHENTICATION', 403: 'PERMISSION',
                            408: 'TIMEOUT', 429: 'QUOTA', 504: 'TIMEOUT'}.get(code, 'HTTP')
                        raise RouteOptimizationError(category)
                    content = bytearray()
                    for part in response.iter_content(chunk_size=16384):
                        content.extend(part)
                        if len(content) > MAX_RESPONSE_BYTES:
                            raise RouteOptimizationError('RESPONSE')
                        if time.monotonic() >= deadline:
                            raise RouteOptimizationError('TIMEOUT')
            result = json.loads(content)
            if not isinstance(result, dict):
                raise RouteOptimizationError('RESPONSE')
            return result
        except RouteOptimizationError:
            raise
        except requests.exceptions.Timeout:
            raise RouteOptimizationError('TIMEOUT') from None
        except requests.exceptions.RequestException:
            raise RouteOptimizationError('HTTP') from None
        except Exception:
            raise RouteOptimizationError('RESPONSE') from None
        finally:
            transport.session.close()

    def validate(self, payload):
        response = self._post(payload, 'VALIDATE_ONLY')
        if set(response) - {'validationErrors'} or ('validationErrors' in response
                and not isinstance(response['validationErrors'], list)):
            raise RouteOptimizationError('RESPONSE')
        if response.get('validationErrors'):
            raise RouteOptimizationError('VALIDATION')
        return dict(validated=True)  # No Google content enters a connection job/result.

    def solve(self, payload):
        """Transient adapter only: deliberately not wired to office Trip/Run persistence."""
        return parse_response(payload, self._post(payload, 'DEFAULT_SOLVE'))
