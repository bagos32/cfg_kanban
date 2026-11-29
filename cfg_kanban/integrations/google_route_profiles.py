"""Company-specific preparation and named server connections, with no Frappe/SDK imports.

Agreement labels record administrator input. They grant no content/map rights and
never enable paid solving, provider selection or live Trip acceptance.
"""
import re
from urllib.parse import urlsplit

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.services import route_planner_model as model

NOTICE_URL_MAX_LENGTH = 1000

AGREEMENTS = ('Not Reviewed', 'Standard non-EEA', 'Standard EEA', 'Negotiated / Reseller')
ALIAS = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z')


def validate_settings(doc, read):
    """Validate only supplied metadata; ordinary mock/legacy settings need no Google profile."""
    operating = doc.get('operating_country')
    if not operating:
        operating = read('Company', doc.company).get('country')
        if operating:
            doc.operating_country = operating
    for name in (operating, doc.get('google_billing_country')):
        if name:
            if not isinstance(name, str) or len(name) > 140 or any(ord(c) < 32 for c in name):
                raise ValueError('Select an exact Country record for the operating or billing country')
            read('Country', name)
    timezone = doc.get('planning_timezone')
    before = doc.get_doc_before_save() if not doc.is_new() else None
    changed_company = bool(before and before.get('company') != doc.company)
    if not timezone and before and before.get('planning_timezone') and not changed_company:
        raise ValueError('Select a planning timezone; an explicitly configured timezone cannot be cleared')
    if not timezone and (doc.is_new() or changed_company) and operating and operating != 'Malaysia':
        raise ValueError('Select the Company planning timezone explicitly for this operating country')
    doc.planning_timezone = model.planning_zone(timezone).key
    alias = doc.get('google_connection_profile')
    if alias and (not isinstance(alias, str) or not ALIAS.fullmatch(alias)):
        raise ValueError('Use a named Google connection profile of up to 64 letters, digits, hyphens or underscores')
    agreement = doc.get('google_agreement_type') or 'Not Reviewed'
    if agreement not in AGREEMENTS:
        raise ValueError('Select the applicable Google agreement type for this billing account')
    doc.google_agreement_type = agreement
    if agreement != 'Not Reviewed' and not doc.get('google_billing_country'):
        raise ValueError('Select the Google billing country independently of the operating country')
    for field in ('google_terms_url', 'google_privacy_url'):
        value = doc.get(field)
        if not value:
            continue
        if isinstance(value, str) and len(value) > NOTICE_URL_MAX_LENGTH:
            raise ValueError('Public terms and privacy URLs must be 1000 characters or fewer')
        try:
            if not isinstance(value, str):
                raise ValueError()
            parsed = urlsplit(value)
            if (parsed.scheme != 'https'
                    or not parsed.hostname or parsed.username or parsed.password or parsed.fragment
                    or any(c.isspace() for c in value)):
                raise ValueError()
            parsed.port
        except (ValueError, TypeError):
            raise ValueError('Use an absolute HTTPS URL without embedded credentials for the public terms/privacy notice') from None
    if len(str(doc.get('google_review_reference') or '')) > 2000:
        raise ValueError('Keep the agreement review reference within 2000 characters')
    limit = doc.get('google_preview_limit')
    if limit is not None:
        model.number(limit, 'Maximum Google previews per Trip', integer=True, maximum=20)
    if doc.get('google_preview_enabled'):
        if not (doc.get('google_preview_reviewed') and alias and agreement != 'Not Reviewed'
                and all(doc.get(field) for field in ('google_terms_url', 'google_privacy_url', 'google_review_reference'))):
            raise ValueError('Record the reviewed preview data handling, named connection, agreement and public notices before enabling Google previews')


def company_configuration(conf, company, settings):
    """Resolve an explicit alias and Company allowlist before any credential file is read."""
    alias = settings.get('google_connection_profile')
    profiles = conf.get('cfg_google_route_company_profiles')
    if not isinstance(alias, str) or not ALIAS.fullmatch(alias) or not isinstance(profiles, dict):
        raise google.RouteOptimizationError('COMPANY_PROFILE')
    profile = profiles.get(alias)
    allowed = {'enabled', 'companies', 'project_id', 'credentials_file', 'python', 'billing_country', 'agreement_type'}
    if (settings.get('company') != company or not isinstance(profile, dict) or set(profile) - allowed
            or profile.get('enabled') not in (1, '1', True)
            or not isinstance(profile.get('companies'), list) or company not in profile['companies']
            or not all(isinstance(name, str) and name for name in profile['companies'])
            or not isinstance(profile.get('billing_country'), str) or not profile['billing_country']
            or profile['billing_country'] != settings.get('google_billing_country')
            or profile.get('agreement_type') not in AGREEMENTS
            or profile['agreement_type'] != (settings.get('google_agreement_type') or 'Not Reviewed')):
        raise google.RouteOptimizationError('COMPANY_PROFILE')
    try:
        timezone = model.planning_zone(settings.get('planning_timezone')).key
    except ValueError:
        raise google.RouteOptimizationError('COMPANY_PROFILE') from None
    metadata = dict(company=company, connection_profile=alias, billing_country=profile['billing_country'],
        agreement_type=profile['agreement_type'], planning_timezone=timezone,
        operating_country=settings.get('operating_country') or '',
        settings_name=settings.get('name'), settings_modified=str(settings.get('modified') or ''))
    # Shared runtimes are allowed. Project and credential identity must be explicit per alias.
    configuration = dict(cfg_google_route_probe_enabled=conf.get('cfg_google_route_probe_enabled'),
        cfg_google_route_project_id=profile.get('project_id'),
        cfg_google_route_credentials_file=profile.get('credentials_file'),
        cfg_google_route_python=profile.get('python') or conf.get('cfg_google_route_python'))
    return configuration, metadata


def profile_choices(conf, company):
    """Expose only usable alias names to this Company's setup editor, never server paths."""
    profiles = conf.get('cfg_google_route_company_profiles')
    if not isinstance(profiles, dict):
        return []
    return sorted(alias for alias, value in profiles.items()
        if isinstance(alias, str) and ALIAS.fullmatch(alias) and isinstance(value, dict)
        and value.get('enabled') in (1, '1', True) and isinstance(value.get('companies'), list)
        and company in value['companies'])
