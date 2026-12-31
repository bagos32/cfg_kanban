"""Native, Company-scoped ordering authority. Mirrored roles are not ERP roles."""
import frappe


def company_allowed(company, target, user=None):
    user = user or frappe.session.user
    if not company or user == 'Guest':
        return False
    if user == 'Administrator':
        return True
    permissions = frappe.permissions.get_user_permissions(user)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(permissions.get('Company', []), target)
    return (not allowed or company in allowed) and frappe.has_permission(
        'Company', 'read', doc=frappe.get_doc('Company', company), user=user)


def require_company(company, target, user=None):
    if not company_allowed(company, target, user):
        frappe.throw('This order is outside your permitted Company scope', frappe.PermissionError)


def require_native(document, action='read', user=None):
    if not frappe.has_permission(document.doctype, action, doc=document, user=user or frappe.session.user):
        frappe.throw('Native ERP permission required: '+document.doctype+' / '+action,
                     frappe.PermissionError)
    if document.get('company'):
        require_company(document.company, document.doctype, user)


def demand_company(doc):
    source = frappe.db.get_value('Sales Order', doc.sales_order, 'company')
    master = frappe.db.get_value('CFG Kanban Master', doc.kanban_master, 'company')
    return source if source and source == master and (not doc.get('company') or doc.company == source) else None


def demand_permission(doc, user=None, permission_type=None, **kwargs):
    if not company_allowed(demand_company(doc), 'CFG Kanban Demand', user):
        return False
    # None retains the ordinary native role matrix; this never grants a role.
    return None


def demand_query(user=None):
    user = user or frappe.session.user
    if user == 'Guest':
        return '1=0'
    # Legacy Demands have no saved Company; read through their existing source,
    # never backfill or change historical production on migration.
    up = frappe.permissions.get_user_permissions(user)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(up.get('Company', []), 'CFG Kanban Demand')
    scope = '' if not allowed else ' and so.company in ('+', '.join(frappe.db.escape(v) for v in allowed)+')'
    return """exists (select 1 from `tabSales Order` so inner join `tabCFG Kanban Master` km
        on km.name=`tabCFG Kanban Demand`.kanban_master
        where so.name=`tabCFG Kanban Demand`.sales_order and so.company=km.company
        and (ifnull(`tabCFG Kanban Demand`.company,'')='' or `tabCFG Kanban Demand`.company=so.company)"""+scope+')'


def request_permission(doc,user=None,permission_type=None,**kwargs):
    if not (company_allowed(doc.company,'CFG Kanban B2B Order',user)
            and company_allowed(doc.manufacturing_company,'CFG Kanban B2B Order',user)):
        return False
    return None


def _company_query(target,columns,user=None):
    user=user or frappe.session.user
    if user=='Guest':
        return '1=0'
    permissions=frappe.permissions.get_user_permissions(user)
    allowed=frappe.permissions.get_allowed_docs_for_doctype(permissions.get('Company',[]),target)
    if not allowed:
        return ''
    values=', '.join(frappe.db.escape(v) for v in allowed)
    return ' and '.join('`tab'+target+'`.`'+column+'` in ('+values+')' for column in columns)


def request_query(user=None):
    return _company_query('CFG Kanban B2B Order',('company','manufacturing_company'),user)


def policy_permission(doc,user=None,permission_type=None,**kwargs):
    target='Sales Order' if permission_type=='select' else 'CFG Kanban Intercompany Order Policy'
    if not company_allowed(doc.source_company,target,user):
        return False
    if permission_type!='select' and not company_allowed(doc.manufacturing_company,target,user):
        return False
    return None


def policy_query(user=None):
    # Select-only sales users can discover names within their source Company;
    # finance/executor fields still require the separate native Read permission.
    return _company_query('CFG Kanban Intercompany Order Policy',('source_company','manufacturing_company'),user)
