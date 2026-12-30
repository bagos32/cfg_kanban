"""MIT-licensed native v15.69.2 export formatting, exercised without a Bench.

Source: frappe/frappe v15.69.2 frappe/desk/query_report.py (format_fields/build_xlsx_data).
Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors. License: MIT.
Functions are loaded from a fixed local fixture; tests never fetch runtime code.
"""
import datetime


def format_fields(data):
    # These inventory columns have no Duration or Currency formatting.
    assert not any(c.get('fieldtype') in ('Duration','Currency') for c in data.columns)


def build_xlsx_data(data,visible_idx,include_indentation,include_filters=False,ignore_visible_idx=False):
    """Native projection semantics: only visible rows/columns, preserving None."""
    types=(str,bool,type(None),int,float,datetime.datetime,datetime.date,datetime.time,datetime.timedelta)
    if len(visible_idx)==len(data.result) or not visible_idx:ignore_visible_idx=True
    else:visible_idx=set(visible_idx)
    result=[];widths=[]
    if int(include_filters or 0):
        result += [[str(k),', '.join(map(str,v)) if isinstance(v,list) else str(v)]
                   for k,v in data.filters.items() if v]+[[]]
    columns=[c for c in data.columns if not c.get('hidden')]
    result.append([c.get('label') for c in columns]);widths=[int(c.get('width',0))/10 for c in columns]
    for index,row in enumerate(data.result):
        if ignore_visible_idx or index in visible_idx:
            values=[]
            for ci,column in enumerate(columns):
                value=row.get(column.get('fieldname'),row.get(column.get('label'),''))
                if not isinstance(value,types):value=str(value)
                if int(include_indentation or 0) and 'indent' in row and ci==0:value='    '*int(row['indent'])+str(value)
                values.append(value)
            result.append(values)
    return result,widths
