"""Private nested Driver Route reads; never a Frappe permission override.

Only a validated operator session opens this scope. Every Trip is still checked
against current assignment and native Company access by driver_routes._trip.
Office forms, generic DocType RPCs and reports do not consult this context.
"""
from contextvars import ContextVar
from functools import wraps
from inspect import signature


_OPERATOR = ContextVar('cfg_driver_route_operator', default=None)


def current_operator():
    return _OPERATOR.get()


def driver_scoped(function):
    parameters = signature(function)

    @wraps(function)
    def scoped(*args, **kwargs):
        from cfg_kanban.services import driver_routes
        arguments = parameters.bind(*args, **kwargs)
        operator, _session = driver_routes._access(arguments.arguments.get('operator_session_token'))
        scope = _OPERATOR.set(operator)
        try:
            from cfg_kanban.services.shared_workflow_access import operator_scope
            with operator_scope(operator, _session, framework=driver_routes.frappe):
                return function(*args, **kwargs)
        finally:
            _OPERATOR.reset(scope)

    return scoped
