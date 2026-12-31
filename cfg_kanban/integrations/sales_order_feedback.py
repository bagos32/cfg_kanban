from cfg_kanban.services.sales_demand import cancel_sales_order_demands, evaluate_sales_order


def on_submit(doc, method=None):
    from cfg_kanban.services.order_to_make import on_submit as order_submit
    order_submit(doc)
    # The private B2B worker evaluates its target after persisting exact row links.
    if doc.get('cfg_b2b_origin') != 'Manufacturer Target':
        evaluate_sales_order(doc)


def on_update_after_submit(doc, method=None):
    from cfg_kanban.services.order_to_make import on_change
    on_change(doc)
    if doc.get('cfg_b2b_origin') != 'Manufacturer Target':
        evaluate_sales_order(doc)


def on_cancel(doc, method=None):
    from cfg_kanban.services.order_to_make import on_change
    on_change(doc)
    cancel_sales_order_demands(doc)
