/* ============================================================================
   KioskMode Monitor - Errors Page
   Error listing with filters and live updates
   ============================================================================ */

const Errors = {
    errors: [],
    hostnames: [],

    init() {
        this.bindFilters();
        this.fetchData();
        this.listen();
    },

    async fetchData() {
        const [errorsData, hostsData, statsData] = await Promise.all([
            App.fetchJSON('/api/errors?limit=200'),
            App.fetchJSON('/api/hosts'),
            App.fetchJSON('/api/stats')
        ]);

        if (errorsData) {
            this.errors = errorsData.errors || [];
        }
        if (hostsData) {
            this.hostnames = (hostsData.hosts || []).map(h => h.hostname).sort();
        }
        if (statsData) {
            App.updateErrorBadge(statsData.errors_24h || 0);
        }

        this.updateHostFilter();
        this.renderErrors();
        App.updateLastTime();
    },

    bindFilters() {
        document.getElementById('filterHost').addEventListener('change', () => this.renderErrors());
        document.getElementById('filterSeverity').addEventListener('change', () => this.renderErrors());
    },

    listen() {
        document.addEventListener('sse:new_error', (e) => {
            this.handleNewError(e.detail);
        });

        document.addEventListener('app:refresh', () => {
            this.fetchData();
        });
    },

    handleNewError(data) {
        this.errors.unshift(data);
        if (this.errors.length > 200) this.errors.pop();

        // Add hostname to filter if new
        if (data.hostname && !this.hostnames.includes(data.hostname)) {
            this.hostnames.push(data.hostname);
            this.hostnames.sort();
            this.updateHostFilter();
        }

        this.renderErrors(true);
    },

    updateHostFilter() {
        const select = document.getElementById('filterHost');
        if (!select) return;
        const current = select.value;

        // Also gather hostnames from errors themselves
        const errorHosts = [...new Set(this.errors.map(e => e.hostname).filter(Boolean))];
        const allHosts = [...new Set([...this.hostnames, ...errorHosts])].sort();

        select.innerHTML = '<option value="">All</option>' +
            allHosts.map(h => '<option value="' + App.esc(h) + '"' + (h === current ? ' selected' : '') + '>' + App.esc(h) + '</option>').join('');
    },

    renderErrors(highlightFirst) {
        const hostFilter = document.getElementById('filterHost').value;
        const sevFilter = document.getElementById('filterSeverity').value;

        let filtered = this.errors;
        if (hostFilter) filtered = filtered.filter(e => e.hostname === hostFilter);
        if (sevFilter) filtered = filtered.filter(e => e.severity === sevFilter);

        const tbody = document.getElementById('errorsBody');
        const empty = document.getElementById('emptyErrors');
        if (!tbody) return;

        if (!filtered.length) {
            tbody.innerHTML = '';
            if (empty) empty.style.display = 'block';
            return;
        }
        if (empty) empty.style.display = 'none';

        tbody.innerHTML = filtered.slice(0, 100).map((e, i) => {
            const isNew = highlightFirst && i === 0;
            return '<tr' + (isNew ? ' class="error-new"' : '') + '>' +
                '<td class="ts-cell">' + App.formatDateShort(e.timestamp) + '</td>' +
                '<td>' + App.esc(e.hostname || '?') + '</td>' +
                '<td>' + App.esc(e.source || '?') + '</td>' +
                '<td><span class="sev-badge ' + App.esc(e.severity || 'error') + '">' + App.esc(e.severity || 'error') + '</span></td>' +
                '<td class="msg-cell" title="' + App.esc(e.message || '') + '">' + App.esc(e.message || '') + '</td>' +
            '</tr>';
        }).join('');
    }
};

document.addEventListener('DOMContentLoaded', () => Errors.init());
