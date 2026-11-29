frappe.pages['kanban-google-preview'].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({ parent: wrapper, title: __('Google Trip Preview'), single_column: true });
  let view, epoch = 0;
  const show = async () => {
    const ticket = ++epoch;
    view?.destroy(); view = null;
    const route = frappe.get_route().join('|');
    try { await frappe.require('cfg_google_preview.bundle.js'); }
    catch (_) {
      if (ticket === epoch && route === frappe.get_route().join('|')) {
        $(page.body).html(`<p role="alert">${__('Preview assets could not load. Build the CFG app and reload. Normal Trip planning remains available.')}</p>`);
      }
      return;
    }
    if (ticket !== epoch || route !== frappe.get_route().join('|')) return;
    const trip = frappe.get_route()[1];
    if (!trip) { $(page.body).html(`<p>${__('Open Google Preview from a saved office Delivery Trip.')}</p>`); return; }
    view = window.cfg_google_route_preview.mount($(page.body), trip);
  };
  frappe.pages['kanban-google-preview'].on_page_show = show;
  frappe.pages['kanban-google-preview'].on_page_hide = () => { epoch++; view?.destroy(); view = null; };
  show();
};
