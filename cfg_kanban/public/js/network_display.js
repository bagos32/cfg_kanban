/* Unattended display only. Credentials stay in HttpOnly cookies, never in this code. */
(function (root) {
    'use strict';
    var API = '/api/method/cfg_kanban.services.network_display.';
    function guarded(data) { return data && (data.sequence || data.mode==='stock_balance' || data.mode==='process_synchronization'); }
    function clock() { return root.performance ? root.performance.now() : Date.now(); }
    function node(tag, text, cls) {
        var el = document.createElement(tag);
        if (text !== undefined && text !== null) { el.textContent = String(text); }
        if (cls) { el.className = cls; }
        return el;
    }
    function request(method, done, payload) {
        var xhr = new XMLHttpRequest();
        xhr.open('POST', API + method, true);
        xhr.timeout = 12000;
        xhr.setRequestHeader('Content-Type', 'application/json');
        xhr.setRequestHeader('Accept', 'application/json');
        var csrf = document.querySelector('meta[name="csrf-token"]');
        if (csrf && csrf.content) { xhr.setRequestHeader('X-Frappe-CSRF-Token', csrf.content); }
        xhr.onload = function () {
            var payload;
            try { payload = JSON.parse(xhr.responseText); } catch (_) { payload = {}; }
            if (xhr.status >= 200 && xhr.status < 300 && payload.message) { done(null, payload.message); }
            else { done({csrf: payload.exc_type === 'CSRFTokenError', denied: xhr.status === 401 || xhr.status === 403 || payload.exc_type === 'PermissionError'}); }
        };
        xhr.onerror = xhr.ontimeout = function () { done({network: true}); };
        xhr.send(JSON.stringify(payload || {}));
        return xhr;
    }
    function chunks(data, width, height) {
        var columns = width < height ? 1 : Math.max(1, Math.min(4, Number(data.profile.columns) || 3));
        var scale = Number(data.device.display_scale || 100) / 100;
        var perStation = scale > 1.15 || width < height ? 2 : 3;
        var stations = [];
        data.stations.forEach(function (station) {
            var rows = station.rows || [];
            var rowLimit = rows.some(function(row){return row.kind === "followup";}) ? Math.min(2, perStation) : perStation;
            if (!rows.length) { stations.push({workstation: station.workstation, rows: [], total_followups: station.total_followups || 0, total_queued: station.total_queued}); }
            for (var i = 0; i < rows.length; i += rowLimit) {
                stations.push({workstation: station.workstation, rows: rows.slice(i, i + rowLimit),
                    total_followups: station.total_followups || 0, total_queued: station.total_queued, part: Math.floor(i / rowLimit) + 1,
                    parts: Math.ceil(rows.length / rowLimit)});
            }
        });
        var pages = [];
        for (var j = 0; j < stations.length; j += columns) { pages.push(stations.slice(j, j + columns)); }
        return {columns: columns, pages: pages.length ? pages : [[]]};
    }
    function Display(options) {
        options = options || {};
        this.main = options.main || document.getElementById('display-content');
        this.status = options.status || document.getElementById('display-state');
        this.footer = options.footer || document.getElementById('display-updated');
        this.now = options.now || clock;
        this.transport = options.request || request;
        this.reload = options.reload || function () { root.location.reload(); };
        this.needsReload = false;
        this.data = null;
        this.timer = null;
        this.busy = false;
        this.epoch = 0;
        this.failures = 0;
        this.page = 0;
        this.pages = 1;
        this.sequencePosition = 0;
        this.sequenceVersion = null;
        this.renderedEntry = null;
        this.switching = false;
        this.pairing = false;
        this.reloadRevision = null;
        this.pendingAck = null;
        this.reportedLive = false;
        this.healthBusy = false;
        this.queuedReport = null;
    }
    Display.prototype.label = function (text, warning) {
        this.status.textContent = text;
        document.body.classList.toggle('warning', !!warning);
    };
    Display.prototype.clear = function (message) {
        this.data = null;
        this.pendingAck = null;
        this.reportedLive = false;
        this.countdown = null;
        while (this.main.firstChild) { this.main.removeChild(this.main.firstChild); }
        var section = node('section', null, 'pairing');
        section.appendChild(node('h1', message));
        this.main.appendChild(section);
        this.footer.textContent = 'No operational data displayed';
    };
    Display.prototype.schedule = function (seconds) {
        var self = this;
        clearTimeout(this.timer);
        this.timer = setTimeout(function () { self.poll(); }, seconds * 1000 * (0.85 + Math.random() * 0.3));
    };
    Display.prototype.receive = function (error, data, roundTripSeconds) {
        this.busy = false;
        if (error) {
            if (error.csrf) {
                // Native CSRF validation rejected this POST before its handler ran.
                // Obtain a fresh page/session token; never disable the check or
                // keep resending the same invalid request in the background.
                this.needsReload = true; this.pairing = false;
                clearTimeout(this.timer);
                this.clear('Display page session changed');
                this.label('Reload Required', true);
                var reloadButton = node('button', 'Reload display page');
                var current = this;
                reloadButton.onclick = function () { current.reload(); };
                this.main.firstChild.appendChild(reloadButton);
                return;
            }
            if(guarded(this.data))this.clear('Dashboard data unavailable · reconnecting');
            this.failures += 1;
            if (error.denied) {
                this.clear('Authorization Required'); this.label('Authorization Required', true);
            } else { this.reportedLive = false; this.label(this.data ? 'Reconnecting · Data Stale' : 'Server Unavailable', true); }
            this.schedule(Math.min(60, 5 * Math.pow(2, Math.min(this.failures, 4))));
            return;
        }
        this.failures = 0;
        if (data.state === 'Active' && data.stations) {
            this.pairing = false;
            if (!this.data) { this.turned=this.now(); }
            var entry = data.sequence ? [data.sequence.name,data.sequence.version,data.sequence.index].join(':') : null;
            if (this.switching || entry !== this.renderedEntry) {
                this.page=0;this.turned=this.now();this.reportedLive=false;
            }
            this.renderedEntry=entry;this.switching=false;
            this.sequencePosition=data.sequence ? data.sequence.index : 0;
            this.sequenceVersion=data.sequence ? data.sequence.version : null;
            this.data = data;
            this.received = this.now() - (Number(data.data_age_seconds || 0) + (guarded(data)?Number(roundTripSeconds||0):0)) * 1000;
            if(guarded(data) && this.now()-this.received>=Number(data.device.stale_seconds)*1000){
                this.clear('Data Stale · dashboard information cleared');this.label('Data Stale',true);this.schedule(5);return;
            }
            if (this.turned === undefined) { this.turned = this.now(); }
            if (this.reloadRevision !== null && this.reloadRevision !== data.device.reload_revision) {
                this.clear('Reloading display'); root.location.reload(); return;
            }
            this.reloadRevision = data.device.reload_revision;
            try {
                this.render();
                this.didRender(data);
            } catch (_) {
                this.renderFailure();
            }
            this.schedule(data.profile.refresh_seconds || data.profile.refresh_interval_seconds || 30);
        } else if (data.state === 'Active') {
            this.pairing = false; this.schedule(0.1);
        } else if (data.state === 'Pending') {
            this.pairing = true;
            this.clear('Device Registration Required');
            var section = this.main.firstChild;
            section.appendChild(node('div', data.pairing_code, 'pair-code'));
            this.countdown = node('p', ''); section.appendChild(this.countdown);
            this.expires = this.now() + Number(data.expires_in) * 1000;
            section.appendChild(node('p', 'Awaiting Administrator Approval'));
            this.label('Connected · Awaiting approval'); this.schedule(4);
        } else if (data.state === 'Unpaired') {
            this.clear('Device Registration Required'); this.begin();
        } else {
            this.pairing = false;
            this.clear(data.state === 'Revoked' ? 'Authorization Revoked' : data.state);
            this.label(data.state, true);
            if (data.state === 'Authorization Required' || data.state === 'Disabled' || data.state === 'Network Restricted') {
                var guidance = data.state === 'Authorization Required'
                    ? 'This browser is paired. The office must review the assigned Dashboard Profile and approving user read access.'
                    : data.state === 'Disabled' ? 'This browser is paired. Ask the office to enable this Display.'
                    : 'This browser is paired. Ask the office to review its allowed network.';
                this.main.firstChild.appendChild(node('p', guidance));
            } else {
                var button = node('button', 'Request a new pairing code');
                var self = this;
                button.onclick = function () { self.begin(); };
                this.main.firstChild.appendChild(button);
            }
            this.schedule(30);
        }
        this.tick();
    };
    Display.prototype.begin = function () {
        if (this.busy || this.needsReload) { return; }
        this.busy = true; this.pairing = true;
        var self = this, epoch = ++this.epoch;
        this.transport('begin_pairing', function (e, d) { if (epoch === self.epoch) { self.receive(e, d); } });
    };
    Display.prototype.renderFailure = function () {
        this.clear('Display rendering failed. Retrying the production view.');
        this.label('Display Error', true); this.report('Render Error');
    };
    Display.prototype.report = function (state, receipt) {
        this.queuedReport = {client_state: state, render_receipt: receipt || null};
        this.drainReport();
    };
    Display.prototype.drainReport = function () {
        if (this.healthBusy || !this.queuedReport || this.needsReload) { return; }
        var self = this, payload = this.queuedReport, epoch = this.epoch;
        this.queuedReport = null; this.healthBusy = true;
        this.transport('report_display', function (error, result) {
            self.healthBusy = false;
            if (epoch === self.epoch && !document.hidden) {
                if ((error && (error.csrf || error.denied)) || (!error && result.state !== 'Active')) {
                    ++self.epoch; self.busy = false;
                    self.receive(error, result);
                } else if (!error && result.refresh_required) {
                    ++self.epoch;self.busy=false;clearTimeout(self.timer);
                    self.clear('Dashboard scope changed · refreshing');self.label('Refreshing',true);self.poll();
                } else if (!error && result.acknowledged) {
                    self.reportedLive = true;
                    if (self.pendingAck === payload.render_receipt) { self.pendingAck = null; }
                }
            }
            self.drainReport();
        }, payload);
    };
    Display.prototype.didRender = function (data) {
        if (!data.render_receipt) { return; } // Older server remains usable during rollout.
        var self = this, epoch = this.epoch;
        var ready = root.requestAnimationFrame || function (fn) { return setTimeout(fn, 0); };
        ready(function () {
            if (epoch !== self.epoch || document.hidden || self.data !== data ||
                self.now() - self.received >= Number(data.device.stale_seconds) * 1000) { return; }
            self.pendingAck = data.render_receipt;
            if (!self.reportedLive) { self.report('Live', data.render_receipt); }
        });
    };
    Display.prototype.poll = function () {
        if (this.busy || this.needsReload || document.hidden) { return; }
        this.busy = true;
        var self = this, epoch = ++this.epoch, sent = this.pendingAck, started = this.now();
        this.transport(this.pairing ? 'pairing_status' : 'display_data', function (e, d) {
            if (epoch !== self.epoch) { return; }
            if (!e && d.acknowledged && self.pendingAck === sent) { self.pendingAck = null; }
            if (!e && sent && !d.acknowledged) { self.reportedLive = false; }
            self.receive(e, d, Math.max(0,self.now()-started)/1000);
        }, this.pairing ? {} : {render_receipt:sent || null,
            sequence_position:this.sequencePosition, sequence_version:this.sequenceVersion});
    };
    Display.prototype.tick = function () {
        if (this.pairing && this.countdown) {
            var remaining = Math.max(0, Math.ceil((this.expires - this.now()) / 1000));
            this.countdown.textContent = 'Code expires in ' + remaining + ' seconds';
            if (!remaining) { this.pairing = false; this.countdown = null; this.clear('Pairing code expired'); this.begin(); }
        }
        if (!this.data) { return; }
        if (this.now() - this.received >= Number(this.data.device.stale_seconds) * 1000) {
            this.report('Stale');
            this.clear('Data Stale · reconnecting. Production information has been cleared.');
            this.label('Data Stale', true); return;
        }
        var seconds = this.data.sequence ? this.data.sequence.page_seconds : this.data.device.page_seconds;
        if (this.now() - this.turned >= Number(seconds) * 1000) {
            if (this.data.sequence && this.page + 1 >= this.pages) {
                if (this.busy) { return; }
                this.sequencePosition=(this.data.sequence.index+1)%this.data.sequence.entries.length;
                this.sequenceVersion=this.data.sequence.version;this.switching=true;
                clearTimeout(this.timer);this.clear('Loading next dashboard');this.label('Loading');this.poll();return;
            }
            this.page += 1; this.turned = this.now();
            try { this.render(); } catch (_) { this.renderFailure(); }
        }
    };
    Display.prototype.render = function () {
        var data = this.data;
        if (!data) { return; }
        if (data.mode === 'sales_order_delivery' || data.mode === 'service_task_floor' || data.mode === 'process_synchronization' || data.mode === 'stock_balance') {
            var queue = root.CFGDashboardList.render(data, {network:true, page:this.page, scale:data.device.display_scale});
            this.page = queue.page;this.pages=queue.pages;
            while (this.main.firstChild) { this.main.removeChild(this.main.firstChild); }
            document.body.classList.toggle('light', data.device.display_theme === 'Light');
            document.documentElement.style.setProperty('--scale', Number(data.device.display_scale || 100) / 100);
            this.main.appendChild(queue.element);this.label('Live');
            this.footer.textContent = this.caption(data,queue.page,queue.pages);
            return;
        }
        var layout = chunks(data, root.innerWidth, root.innerHeight);
        this.pages=layout.pages.length;this.page = this.page % this.pages;
        while (this.main.firstChild) { this.main.removeChild(this.main.firstChild); }
        document.body.classList.toggle('light', data.device.display_theme === 'Light');
        document.documentElement.style.setProperty('--scale', Number(data.device.display_scale || 100) / 100);
        var heading = node('div', null, 'display-heading');
        heading.appendChild(node('h1', data.profile.title));
        if (data.profile.show_statistics) {
            var stats = node('div', null, 'stats');
            ['running', 'ready', 'waiting', 'paused', 'blocked'].forEach(function (k) {
                stats.appendChild(node('span', k + ': ' + Number(data.statistics[k] || 0)));
            });
            heading.appendChild(stats);
        }
        this.main.appendChild(heading);
        var grid = node('div', null, 'station-grid');
        grid.style.setProperty('--columns', layout.columns);
        layout.pages[this.page].forEach(function (station) {
            var panel = node('section', null, 'station');
            panel.appendChild(node('h2', station.workstation));
            panel.appendChild(node('div', (station.total_followups ? 'Output next actions: ' + station.total_followups + ' · ' : '') + 'Queued: ' + station.total_queued + (station.parts > 1 ? ' · panel ' + station.part + '/' + station.parts : ''), 'queue-total'));
            if (!station.rows.length) { panel.appendChild(node('p', 'No visible work', 'empty')); }
            station.rows.forEach(function (row) {
                var job = node('article', null, 'job');
                if (row.kind === 'followup') {
                    job.classList.add('output-followup', row.tone === 'error' ? 'error' : 'waiting');
                    job.appendChild(node('span', row.status, 'status'));
                    job.appendChild(node('h3', row.item_code + (row.item_name ? ' · '+row.item_name : '')));
                    job.appendChild(node('strong', row.qty == null ? 'Quantity unavailable' : Number(row.qty).toLocaleString(undefined,{maximumFractionDigits:3})+' '+(row.stock_uom || ''), 'output-quantity'));
                    job.appendChild(node('p', row.next_action, 'output-next'));
                    if (row.reported_qty != null) job.appendChild(node('p', 'Final good '+row.reported_qty+' · ERP received '+row.received_qty+' · Pending declared '+row.pending_declared_qty, 'meta'));
                    job.appendChild(node('p', (row.work_order || '')+' · '+(row.reference || '')+(row.tag_code ? ' · '+row.tag_code : ''), 'meta'));
                    panel.appendChild(job);return;
                }
                job.appendChild(node('span', row.status, 'status ' + String(row.status).toLowerCase().replace(/\s/g, '-')));
                job.appendChild(node('h3', row.item_code + (row.item_name ? ' · ' + row.item_name : '')));
                job.appendChild(node('p', row.operation));
                job.appendChild(node('p', 'Good ' + Number(row.good_qty || 0) + ' / Target ' + Number(row.target_qty || 0) + ' · Reject ' + Number(row.reject_qty || 0)));
                var bar = node('div', null, 'progress'), progress = node('span');
                progress.style.width = Math.max(0, Math.min(100, Number(row.progress_percent || 0))) + '%'; bar.appendChild(progress); job.appendChild(bar);
                job.appendChild(node('p', (row.work_order || '') + ' · ' + (row.job_card || ''), 'meta'));
                if (data.profile.show_alerts) { job.appendChild(node('p', row.readiness + ' · Input ' + Number(row.input_available_qty || 0) + ' · ' + row.effective_priority, 'meta')); }
                panel.appendChild(job);
            });
            grid.appendChild(panel);
        });
        this.main.appendChild(grid);
        this.footer.textContent = this.caption(data,this.page,layout.pages.length);
        this.label(this.failures ? 'Reconnecting · Data Stale' : 'Live', !!this.failures);
    };
    Display.prototype.caption = function (data,page,pages) {
        var sequence=data.sequence ? ' · '+data.sequence.title+' · Profile '+(data.sequence.index+1)+'/'+data.sequence.entries.length : '';
        return data.updated_at+' · '+(data.device.name || 'Display')+' · '+data.device.location+sequence+' · Page '+(page+1)+'/'+pages;
    };
    Display.prototype.start = function () {
        var self = this;
        this.poll();
        this.interval = setInterval(function () { self.tick(); }, 1000);
        root.addEventListener('resize', function () { try { self.render(); } catch (_) { self.renderFailure(); } });
        function hide() {
            var hadData = !!self.data;
            ++self.epoch; self.busy = false;
            if (hadData) { self.report('Hidden'); }
            if (!self.needsReload) { self.clear('Display hidden'); }
            clearTimeout(self.timer);
        }
        root.addEventListener('pagehide', hide);
        root.addEventListener('pageshow', function (event) { if (event.persisted) { self.poll(); } });
        document.addEventListener('visibilitychange', function () {
            if (document.hidden) { hide(); } else { self.poll(); }
        });
    };
    root.CFGNetworkDisplay = {Display: Display, chunks: chunks};
    if (!root.CFG_DISPLAY_TEST) {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', function () { new Display().start(); });
        } else { new Display().start(); }
    }
}(window));
