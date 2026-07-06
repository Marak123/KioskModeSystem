/* ============================================================================
   KioskMode Monitor - Host Detail Page
   Detailed view of a single host with metrics chart
   Dynamic DOM updates (no flickering)
   ============================================================================ */

const HostDetail = {
    hostname: '',
    detail: {},
    metricsData: {},

    init() {
        const mainEl = document.querySelector('.main[data-hostname]');
        if (mainEl) {
            this.hostname = mainEl.dataset.hostname;
        }
        if (!this.hostname) return;

        this.fetchData();
        this.listen();
    },

    async fetchData() {
        const [detailData, metricsData] = await Promise.all([
            App.fetchJSON('/api/host/' + encodeURIComponent(this.hostname)),
            App.fetchJSON('/api/metrics/' + encodeURIComponent(this.hostname) + '?hours=1')
        ]);

        if (detailData) {
            this.detail = detailData;
        }
        if (metricsData) {
            this.metricsData = metricsData;
        }

        this.renderAll();
        App.updateLastTime();
    },

    listen() {
        document.addEventListener('sse:status_update', (e) => {
            const data = e.detail;
            if (data.hostname === this.hostname) {
                if (this.detail.last_status) {
                    if (this.detail.last_status.system_metrics) {
                        this.detail.last_status.system_metrics.cpu_percent = data.cpu;
                        this.detail.last_status.system_metrics.memory_percent = data.memory;
                        this.detail.last_status.system_metrics.disk_c_percent = data.disk;
                    }
                    this.detail.system_state = data.system_state;
                    this.detail.last_seen = data.timestamp;
                    if (data.full_status) {
                        this.detail.last_status = data.full_status;
                    }
                }
                this.renderInfo();
                this.renderMetricsBars();
                this.renderApps();
            }
        });

        document.addEventListener('sse:new_error', (e) => {
            const data = e.detail;
            if (data.hostname === this.hostname) {
                if (!this.detail.recent_errors) this.detail.recent_errors = [];
                this.detail.recent_errors.unshift(data);
                this.renderErrors();
            }
        });

        document.addEventListener('app:refresh', () => {
            this.fetchData();
        });
    },

    renderAll() {
        this.renderInfo();
        this.renderMetricsBars();
        this.renderApps();
        this.renderChart();
        this.renderErrors();
    },

    renderInfo() {
        const status = this.detail.last_status || {};
        const network = status.network || {};

        const fields = {
            'info-state': this.detail.system_state || '?',
            'info-uptime': status.uptime_human || '?',
            'info-lastseen': App.formatDateShort(this.detail.last_seen),
            'info-firstseen': App.formatDateShort(this.detail.first_seen),
            'info-version': status.kiosk_version ? 'v' + status.kiosk_version : '?',
            'info-internet': network.internet_connected !== undefined
                ? (network.internet_connected ? 'Connected' : 'None') : '?',
        };

        for (const [id, val] of Object.entries(fields)) {
            const el = document.getElementById(id);
            if (el && el.textContent !== String(val)) el.textContent = val;
        }
    },

    renderMetricsBars() {
        const status = this.detail.last_status || {};
        const metrics = status.system_metrics || {};
        const cpu = Math.round(metrics.cpu_percent || 0);
        const ram = Math.round(metrics.memory_percent || 0);
        const disk = Math.round(metrics.disk_c_percent || 0);

        this._updateBar('bar-cpu', cpu);
        this._updateBar('bar-ram', ram);
        this._updateBar('bar-disk', disk);
    },

    _updateBar(id, value) {
        const valEl = document.getElementById(id + '-val');
        if (valEl && valEl.textContent !== value + '%') valEl.textContent = value + '%';

        const fillEl = document.getElementById(id + '-fill');
        if (fillEl) {
            fillEl.style.width = value + '%';
            const colorClass = App.getColorClass(value);
            fillEl.className = 'progress-bar-fill ' + colorClass;
        }
    },

    renderApps() {
        const status = this.detail.last_status || {};
        const apps = status.applications || [];
        const el = document.getElementById('detailApps');
        if (!el) return;

        if (!apps.length) {
            const noApps = '<span style="color:var(--text-muted); font-size:12px;">No applications</span>';
            if (el.innerHTML !== noApps) el.innerHTML = noApps;
            return;
        }

        // Build and compare
        const newHtml = '<table style="width:100%"><thead><tr>' +
            '<th>Type</th><th>Status</th><th>PID</th><th>Restarts</th><th>Error</th>' +
            '</tr></thead><tbody>' +
            apps.map(function(a) {
                const s = a.state || {};
                const hs = s.health_status || 'unknown';
                const badgeClass = hs === 'healthy' ? 'online' : hs === 'unhealthy' ? 'offline' : '';
                return '<tr>' +
                    '<td><span class="app-tag ' + hs + '">' + App.esc(a.app_type || '?') + '</span></td>' +
                    '<td><span class="badge ' + badgeClass + '">' + App.esc(hs) + '</span></td>' +
                    '<td>' + (s.process_id || '-') + '</td>' +
                    '<td>' + (s.restart_count || 0) + '</td>' +
                    '<td class="msg-cell" title="' + App.esc(s.error_message || '') + '">' + App.esc(s.error_message || '-') + '</td>' +
                '</tr>';
            }).join('') +
            '</tbody></table>';

        if (el.innerHTML !== newHtml) el.innerHTML = newHtml;
    },

    renderChart() {
        const chartData = (this.metricsData.metrics || []).slice(-60);
        const chart = document.getElementById('metricsChart');
        if (!chart) return;

        if (!chartData.length) {
            const noData = '<span style="color:var(--text-muted); font-size:12px; padding:20px;">No metric data</span>';
            if (chart.innerHTML !== noData) chart.innerHTML = noData;
            return;
        }

        chart.innerHTML = chartData.map(function(m) {
            const cpuH = Math.max(2, (m.cpu_percent || 0));
            const ramH = Math.max(2, (m.memory_percent || 0));
            const diskH = Math.max(2, (m.disk_percent || 0));
            return '<div class="chart-bar-group">' +
                '<div class="chart-bar cpu" style="height:' + cpuH + '%" title="CPU: ' + Math.round(m.cpu_percent || 0) + '%"></div>' +
                '<div class="chart-bar ram" style="height:' + ramH + '%" title="RAM: ' + Math.round(m.memory_percent || 0) + '%"></div>' +
                '<div class="chart-bar disk" style="height:' + diskH + '%" title="Disk: ' + Math.round(m.disk_percent || 0) + '%"></div>' +
            '</div>';
        }).join('');
    },

    renderErrors() {
        const errors = this.detail.recent_errors || [];
        const errBody = document.getElementById('detailErrors');
        if (!errBody) return;

        if (!errors.length) {
            const noErr = '<tr><td colspan="4" style="text-align:center; color:var(--text-muted); padding:16px;">No errors</td></tr>';
            if (errBody.innerHTML !== noErr) errBody.innerHTML = noErr;
            return;
        }

        errBody.innerHTML = errors.slice(0, 50).map(function(e) {
            return '<tr>' +
                '<td class="ts-cell">' + App.formatDateShort(e.timestamp) + '</td>' +
                '<td>' + App.esc(e.source || '?') + '</td>' +
                '<td><span class="sev-badge ' + App.esc(e.severity || 'error') + '">' + App.esc(e.severity || 'error') + '</span></td>' +
                '<td class="msg-cell" title="' + App.esc(e.message || '') + '">' + App.esc(e.message || '') + '</td>' +
            '</tr>';
        }).join('');
    }
};

document.addEventListener('DOMContentLoaded', () => HostDetail.init());
