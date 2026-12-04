/* Shared feedback for the existing approval, retry and scanner actions. */
(function (root) {
    "use strict";
    function show(result, options) {
        options = options || {};
        const data = result?.purchase_execution || result || {};
        const attention = data.attention_required || data.status === "Purchase Attention Required";
        const status = data.status || __("Purchase result needs review");
        frappe.show_alert({message: __("Purchase result: {0}", [status]),
            indicator: attention ? "orange" : "green"}, 10);
        if (options.modal === false) return;
        const e = frappe.utils.escape_html;
        const lines = [e(status)];
        if (data.error) lines.push(e(data.error));
        [["Material Request", "material-request", data.material_request],
            ["Purchase Order", "purchase-order", data.purchase_order],
            ["Cycle", "cfg-kanban-cycle", data.cycle]].forEach(([label, route, name]) => {
            if (name) lines.push(e(__(label)) + ': <a href="/app/' + route + '/' +
                encodeURIComponent(name) + '">' + e(name) + '</a>');
        });
        if (attention) lines.push(e(__("The existing Cycle remains open. An authorized user should open it and use Retry Purchase Automation after resolving the cause. Do not trigger another replenishment.")));
        frappe.msgprint({title: attention ? __("Purchase Attention Required") : __("Purchase execution result"),
            indicator: attention ? "orange" : "green", message: lines.join("<br>")});
    }
    root.cfg_purchase_feedback = {show};
}(window));
