/* Fixed Supervisor signal requests; durable retries never store operator tokens. */
(function (root) {
    'use strict';
    const KEY = 'cfg_supervisor_signal_request_v1';
    const METHODS = {approve: 'cfg_kanban.api.operator.approve_signal', cancel: 'cfg_kanban.api.operator.cancel_signal'};
    function create(options) {
        const {rpc, storage, token, owner, nonce} = options;
        let busy = false;
        const read = () => {
            const value = storage.getItem(KEY);
            if (!value) return null;
            try {
                const parsed = JSON.parse(value);
                if (!parsed.event || !parsed.employee || !METHODS[parsed.action] || !parsed.signal) throw Error();
                return parsed;
            } catch (_) { throw new Error('The pending Supervisor request cannot be read. Ask the office to reconcile it.'); }
        };
        async function perform(action, args) {
            if (busy) throw new Error('A Supervisor request is still being processed.');
            if (!METHODS[action]) throw new Error('Unsupported Supervisor action');
            const session = token(), employee = owner();
            const current = () => token() === session && owner() === employee && options.active();
            if (!session && employee !== 'native') throw new Error('Scan the Supervisor credential again.');
            let request = read();
            if (request && (request.employee !== employee || request.signal !== args.signal_name || request.action !== action)) {
                throw new Error('A different Supervisor request is pending. Return to that operator and Signal to review its result.');
            }
            if (request && String(request.reason || '') !== String(args.reason || '')) {
                throw new Error('Keep the original cancellation reason while this request is pending.');
            }
            request ||= {action, signal: args.signal_name, reason: args.reason || '', employee: employee || 'native', event: nonce()};
            storage.setItem(KEY, JSON.stringify(request));
            busy = true;
            options.onBusy?.(true);
            try {
                const response = await rpc(METHODS[action], {...args, operator_session_token: session || undefined, event_token: request.event});
                let result = response;
                for (let attempt = 0; result?.supervisor_bridge_job && ['Queued', 'Running'].includes(result.state); attempt++) {
                    if (!current()) throw new Error('Supervisor identity or page changed. The request is retained for review.');
                    if (attempt >= 40) throw new Error('Supervisor request is still processing (' + result.supervisor_bridge_job + '). Retry to check the same request.');
                    options.message?.(result.message + ' (' + result.supervisor_bridge_job + ')');
                    await options.wait(750);
                    result = await rpc('cfg_kanban.services.supervisor_bridge.get_job', {
                        job_name: result.supervisor_bridge_job, operator_session_token: session});
                }
                if (!current()) throw new Error('Supervisor identity changed. The result is retained for review.');
                if (result?.supervisor_bridge_job && result.state !== 'Completed') {
                    storage.removeItem(KEY);
                    throw new Error(result.message + ' (' + result.supervisor_bridge_job + ')');
                }
                storage.removeItem(KEY);
                return result?.supervisor_bridge_job ? result.result : result;
            } finally {
                busy = false;
                options.onBusy?.(false);
            }
        }
        return {perform, busy: () => busy, pending: read};
    }
    const api = {create, KEY};
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    root.cfg_supervisor_signal_client = api;
})(typeof window === 'undefined' ? globalThis : window);
