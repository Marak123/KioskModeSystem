/* ============================================================================
   KioskMode Monitor - Overview Page
   Host cards grid + stats bar - dynamic DOM updates (no flickering)
   ============================================================================ */

const ONLINE_THRESHOLD = 120; // sekundy - musi odpowiadac ONLINE_THRESHOLD_SECONDS w app.py

const Overview = {
    hosts: [],
    stats: {},
    _ageTimer: null,
    _cardElements: {},  // hostname -> DOM element cache

    init() {
        this.fetchData();
        this.listen();
        this._startAgeTimer();
    },

    async fetchData() {
        const [hostsData, statsData] = await Promise.all([
            App.fetchJSON('/api/hosts'),
            App.fetchJSON('/api/stats')
        ]);

        if (hostsData) {
            this.hosts = hostsData.hosts || [];
            this._revalidateOnline();
        }
        if (statsData) {
            this.stats = statsData;
        }
        this._recalcStats();
        this.renderAll();
        App.updateLastTime();
    },

    _revalidateOnline() {
        for (const h of this.hosts) {
            const age = h.age_seconds || 0;
            const clientSaysOnline = age >= 0 && age < ONLINE_THRESHOLD && h.system_state !== 'shutting_down';
            if (h.is_online && !clientSaysOnline) {
                h.is_online = false;
            }
        }
    },

    _recalcStats() {
        if (this.hosts.length) {
            const onlineCount = this.hosts.filter(h => h.is_online).length;
            this.stats.online_hosts = onlineCount;
            this.stats.offline_hosts = (this.stats.total_hosts || this.hosts.length) - onlineCount;
        }
    },

    listen() {
        document.addEventListener('sse:status_update', (e) => {
            this.handleStatusUpdate(e.detail);
        });

        document.addEventListener('sse:new_error', (e) => {
            this.stats.errors_24h = (this.stats.errors_24h || 0) + 1;
            this.renderStats();
        });

        document.addEventListener('app:refresh', () => {
            this.fetchData();
        });
    },

    handleStatusUpdate(data) {
        const idx = this.hosts.findIndex(h => h.hostname === data.hostname);
        if (idx >= 0) {
            const h = this.hosts[idx];
            h.age_seconds = 0;
            h.age_human = '0s ago';
            h.system_state = data.system_state;
            h.is_online = (data.system_state !== 'shutting_down');

            if (data.full_status) {
                h.full_status = data.full_status;
            }
            h.full_status = h.full_status || {};
            if (h.full_status.system_metrics) {
                h.full_status.system_metrics.cpu_percent = data.cpu;
                h.full_status.system_metrics.memory_percent = data.memory;
                h.full_status.system_metrics.disk_c_percent = data.disk;
            }
            h.full_status.uptime_seconds = data.uptime;

            this._recalcStats();
            this.renderStats();
            this._updateCard(h);
        } else {
            // New host - refetch
            this.fetchData();
        }
    },

    // ===== AGE TIMER =====
    _startAgeTimer() {
        if (this._ageTimer) clearInterval(this._ageTimer);
        this._ageTimer = setInterval(() => this._tickAges(), 1000);
    },

    _tickAges() {
        if (!this.hosts.length) return;

        let statusChanged = false;
        for (const h of this.hosts) {
            h.age_seconds = (h.age_seconds || 0) + 1;
            if (h.age_seconds < 0) h.age_seconds = 0;
            h.age_human = App.formatAge(h.age_seconds);

            const shouldBeOnline = (
                h.age_seconds >= 0
                && h.age_seconds < ONLINE_THRESHOLD
                && h.system_state !== 'shutting_down'
            );
            if (h.is_online !== shouldBeOnline) {
                h.is_online = shouldBeOnline;
                statusChanged = true;
            }

            // Update only the age text in existing card
            this._updateCardAge(h);
        }

        if (statusChanged) {
            this._recalcStats();
            this.renderStats();
            // Update online/offline badges for changed hosts
            for (const h of this.hosts) {
                this._updateCardStatus(h);
            }
        }
    },

    // ===== RENDERING =====

    renderAll() {
        this.renderStats();
        this.renderHosts();
    },

    renderStats() {
        const s = this.stats;
        const set = (id, val) => {
            const el = document.getElementById(id);
            if (el && el.textContent !== String(val != null ? val : '-')) {
                el.textContent = val != null ? val : '-';
            }
        };
        set('statTotal', s.total_hosts);
        set('statOnline', s.online_hosts);
        set('statOffline', s.offline_hosts);
        set('statErrors', s.errors_24h);
        App.updateErrorBadge(s.errors_24h || 0);
    },

    renderHosts() {
        const grid = document.getElementById('hostsGrid');
        const empty = document.getElementById('emptyHosts');
        if (!grid) return;

        if (!this.hosts.length) {
            grid.innerHTML = '';
            this._cardElements = {};
            if (empty) empty.style.display = 'block';
            return;
        }
        if (empty) empty.style.display = 'none';

        // Build set of current hostnames
        const currentHostnames = new Set(this.hosts.map(h => h.hostname));

        // Remove cards for hosts that no longer exist
        for (const hostname of Object.keys(this._cardElements)) {
            if (!currentHostnames.has(hostname)) {
                const el = this._cardElements[hostname];
                if (el && el.parentNode) el.parentNode.removeChild(el);
                delete this._cardElements[hostname];
            }
        }

        // Add or update each host card
        for (const h of this.hosts) {
            if (this._cardElements[h.hostname]) {
                this._updateCard(h);
            } else {
                this._createCard(grid, h);
            }
        }
    },

    _createCard(grid, h) {
        const card = document.createElement('div');
        card.className = 'host-card ' + (h.is_online ? 'online' : 'offline');
        card.dataset.hostname = h.hostname;
        card.onclick = () => Overview.openHost(h.hostname);
        card.innerHTML = this._cardInnerHTML(h);
        grid.appendChild(card);
        this._cardElements[h.hostname] = card;
    },

    _updateCard(h) {
        const card = this._cardElements[h.hostname];
        if (!card) return;

        // Update class (online/offline)
        const newClass = 'host-card ' + (h.is_online ? 'online' : 'offline');
        if (card.className !== newClass) card.className = newClass;

        // Update individual values surgically
        const status = h.full_status || {};
        const metrics = status.system_metrics || {};

        const cpu = Math.round(metrics.cpu_percent || 0);
        const ram = Math.round(metrics.memory_percent || 0);
        const disk = Math.round(metrics.disk_c_percent || 0);

        this._setTextIf(card, '[data-field="badge"]', h.is_online ? 'Online' : 'Offline');
        const badge = card.querySelector('[data-field="badge"]');
        if (badge) {
            const bc = 'badge ' + (h.is_online ? 'online' : 'offline');
            if (badge.className !== bc) badge.className = bc;
        }

        this._setTextIf(card, '[data-field="cpu-val"]', cpu + '%');
        this._setTextIf(card, '[data-field="ram-val"]', ram + '%');
        this._setTextIf(card, '[data-field="disk-val"]', disk + '%');

        const cpuBar = card.querySelector('[data-field="cpu-bar"]');
        if (cpuBar) cpuBar.style.width = cpu + '%';
        const ramBar = card.querySelector('[data-field="ram-bar"]');
        if (ramBar) ramBar.style.width = ram + '%';
        const diskBar = card.querySelector('[data-field="disk-bar"]');
        if (diskBar) diskBar.style.width = disk + '%';

        this._setTextIf(card, '[data-field="state"]', h.system_state);
        this._setTextIf(card, '[data-field="uptime"]', status.uptime_human || '?');
        this._setTextIf(card, '[data-field="age"]', h.age_human);

        // Apps
        const apps = status.applications || [];
        const appsEl = card.querySelector('[data-field="apps"]');
        if (appsEl) {
            const newAppsHtml = apps.length
                ? apps.map(a => {
                    const hs = a.state ? a.state.health_status : 'unknown';
                    const rc = a.state && a.state.restart_count > 0 ? ' (R:' + a.state.restart_count + ')' : '';
                    return '<span class="app-tag ' + hs + '">' + App.esc(a.app_type || '?') + rc + '</span>';
                }).join('')
                : '';
            if (appsEl.innerHTML !== newAppsHtml) appsEl.innerHTML = newAppsHtml;
        }
    },

    _updateCardAge(h) {
        const card = this._cardElements[h.hostname];
        if (!card) return;
        this._setTextIf(card, '[data-field="age"]', h.age_human);
    },

    _updateCardStatus(h) {
        const card = this._cardElements[h.hostname];
        if (!card) return;
        const newClass = 'host-card ' + (h.is_online ? 'online' : 'offline');
        if (card.className !== newClass) card.className = newClass;

        this._setTextIf(card, '[data-field="badge"]', h.is_online ? 'Online' : 'Offline');
        const badge = card.querySelector('[data-field="badge"]');
        if (badge) {
            const bc = 'badge ' + (h.is_online ? 'online' : 'offline');
            if (badge.className !== bc) badge.className = bc;
        }
    },

    _setTextIf(parent, selector, text) {
        const el = parent.querySelector(selector);
        if (el && el.textContent !== String(text)) {
            el.textContent = text;
        }
    },

    _cardInnerHTML(h) {
        const status = h.full_status || {};
        const metrics = status.system_metrics || {};
        const apps = status.applications || [];
        const network = status.network || {};
        const cpu = Math.round(metrics.cpu_percent || 0);
        const ram = Math.round(metrics.memory_percent || 0);
        const disk = Math.round(metrics.disk_c_percent || 0);

        let appsHtml = '';
        if (apps.length) {
            appsHtml = apps.map(a => {
                const hs = a.state ? a.state.health_status : 'unknown';
                const rc = a.state && a.state.restart_count > 0 ? ' (R:' + a.state.restart_count + ')' : '';
                return '<span class="app-tag ' + hs + '">' + App.esc(a.app_type || '?') + rc + '</span>';
            }).join('');
        }

        let internetRow = '';
        if (network.internet_connected !== undefined) {
            const iColor = network.internet_connected ? 'var(--online)' : 'var(--offline)';
            const iText = network.internet_connected ? 'Connected' : 'None';
            internetRow = '<div class="info-row"><span class="info-label">Internet</span><span class="info-value" style="color:' + iColor + '">' + iText + '</span></div>';
        }

        let versionRow = '';
        if (status.kiosk_version) {
            versionRow = '<div class="info-row"><span class="info-label">Version</span><span class="info-value">v' + App.esc(String(status.kiosk_version)) + '</span></div>';
        }

        return '<div class="card-header">' +
                '<div class="hostname">' + App.esc(h.hostname) + '</div>' +
                '<span class="badge ' + (h.is_online ? 'online' : 'offline') + '" data-field="badge">' +
                    (h.is_online ? 'Online' : 'Offline') +
                '</span>' +
            '</div>' +
            '<div class="metrics-row">' +
                '<div class="metric">' +
                    '<div class="metric-value cpu" data-field="cpu-val">' + cpu + '%</div>' +
                    '<div class="metric-label">CPU</div>' +
                    '<div class="metric-bar"><div class="metric-bar-fill cpu" data-field="cpu-bar" style="width:' + cpu + '%"></div></div>' +
                '</div>' +
                '<div class="metric">' +
                    '<div class="metric-value ram" data-field="ram-val">' + ram + '%</div>' +
                    '<div class="metric-label">RAM</div>' +
                    '<div class="metric-bar"><div class="metric-bar-fill ram" data-field="ram-bar" style="width:' + ram + '%"></div></div>' +
                '</div>' +
                '<div class="metric">' +
                    '<div class="metric-value disk" data-field="disk-val">' + disk + '%</div>' +
                    '<div class="metric-label">Disk</div>' +
                    '<div class="metric-bar"><div class="metric-bar-fill disk" data-field="disk-bar" style="width:' + disk + '%"></div></div>' +
                '</div>' +
            '</div>' +
            '<div class="info-rows">' +
                '<div class="info-row"><span class="info-label">State</span><span class="info-value" data-field="state">' + App.esc(h.system_state) + '</span></div>' +
                '<div class="info-row"><span class="info-label">Uptime</span><span class="info-value" data-field="uptime">' + App.esc(status.uptime_human || '?') + '</span></div>' +
                '<div class="info-row"><span class="info-label">Last seen</span><span class="info-value" data-field="age">' + App.esc(h.age_human) + '</span></div>' +
                versionRow +
                internetRow +
            '</div>' +
            '<div class="apps-row" data-field="apps">' + appsHtml + '</div>';
    },

    openHost(hostname) {
        window.location.href = '/host/' + encodeURIComponent(hostname);
    }
};

document.addEventListener('DOMContentLoaded', () => Overview.init());
