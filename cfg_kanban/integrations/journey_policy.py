"""Company-scoped journey policy and controlled metadata writes; no SDK or Frappe."""
from contextvars import ContextVar
from cfg_kanban.services import route_planner_model as model

WRITE = ContextVar('cfg_journey_write', default=False)
FIELDS = ('journey_enabled','journey_eta_enabled','journey_eta_reviewed','journey_eta_review_reference',
    'journey_eta_auto','journey_eta_interval','journey_eta_trip_limit','journey_eta_month_limit',
    'journey_eta_unit_limit','journey_late_minutes')
LIMITS = {'journey_eta_interval': (300,3600), 'journey_eta_trip_limit': (20,100),
    'journey_eta_month_limit': (100,10000), 'journey_eta_unit_limit': (1000,100000),
    'journey_late_minutes': (10,180)}

def enabled(value):
    return value in (1,'1',True)

def values(doc):
    result = {}
    for field,(default,maximum) in LIMITS.items():
        value = doc.get(field)
        result[field] = int(model.number(default if value in (None,'') else value, field, integer=True, maximum=maximum))
    if result['journey_eta_interval'] < 300:
        raise ValueError('Traffic ETA automatic interval must be at least 300 seconds')
    return result

def validate(doc):
    result = values(doc)
    if len(str(doc.get('journey_eta_review_reference') or '')) > 2000:
        raise ValueError('Keep the journey review reference within 2000 characters')
    if enabled(doc.get('journey_eta_enabled')) and not (enabled(doc.get('journey_enabled'))
            and enabled(doc.get('journey_eta_reviewed')) and str(doc.get('journey_eta_review_reference') or '').strip()
            and doc.get('google_terms_url') and doc.get('google_privacy_url')):
        raise ValueError('Review live driver GPS sharing, traffic estimates and five-minute transient caching; publish notices before enabling Traffic ETA')
    if enabled(doc.get('journey_eta_auto')) and not enabled(doc.get('journey_eta_enabled')):
        raise ValueError('Enable reviewed Traffic ETA before automatic refresh')
    return result
