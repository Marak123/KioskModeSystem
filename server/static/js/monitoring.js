/* ============================================================================
   KioskMode Monitor - Monitoring Page
   Resource comparison table with sorting and color-coded cells
   Dynamic DOM updates (no flickering)
   ============================================================================ */

const Monitoring = {
    hosts: [],
    sortColumn: 'hostname',
    sortAsc: true,
    _rowElements: {},  // hostname -> TR element cache

    init() {
        this.bindSort();
        this.fetchData();
        this.listen();
    },

    async fetchData() {
        const data = await App.fetchJSON('/api/hosts');
        if (data) {
            this.hosts = (data.hosts || []).map(function(h) {
                const status = h.full_status || {};
                const metrics = status.system_metrics || {};
                return {
                    hostname: h.hostname,
                    cpu: Math.round(metrics.cpu_percent || 0),
                    ram: Math.round(metrics.memory_percent || 0),
                    disk: Math.round(metrics.disk_c_percent || 0),
                    is_online: h.is_online,
                    system_state: h.system_state || 'unknown',
                    last_seen: h.last_seen,
                    age_human: h.age_human || '?',
                    age_seconds: h.age_seconds || 0,
                };
            });
        }

        const statsData = await App.fetchJSON('/api/stats');
        if (statsData) {
            App.updateErrorBadge(statsData.errors_24h || 0);
        }

        this.renderAll();
        App.updateLastTime();
    },

    bindSort() {
        const headers = document.querySelectorAll('#monitoringTable thead th.sortable');
        headers.forEach(th => {
            th.addEventListener('click', () => {
                const col = th.dataset.sort;
                if (this.sortColumn === col) {
                    this.sortAsc = !this.sortAsc;
                } else {
                    this.sortColumn = col;
                    this.sortAsc = true;
                }
                this.updateSortIndicators();
                this.renderTable();
            });
        });
    },

    updateSortIndicators() {
        const headers = document.querySelectorAll('#monitoringTable thead th.sortable');
        headers.forEach(th => {
            th.classList.remove('sorted-asc', 'sorted-desc');
            if (th.dataset.sort === this.sortColumn) {
                th.classList.add(this.sortAsc ? 'sorted-asc' : 'sorted-desc');
            }
        });
    },

    listen() {
        document.addEventListener('sse:status_update', (e) => {
            this.handleStatusUpdate(e.detail);
        });

        document.addEventListener('app:refresh', () => {
            this.fetchData();
        });
    },

    handleStatusUpdate(data) {
        const idx = this.hosts.findIndex(h => h.hostname === data.hostname);
        if (idx >= 0) {
            const h = this.hosts[idx];
            h.cpu = Math.round(data.cpu || 0);
            h.ram = Math.round(data.memory || 0);
            h.disk = Math.round(data.disk || 0);
            h.is_online = true;
            h.system_state = data.system_state || 'unknown';
            h.last_seen = data.timestamp;
            h.age_human = '0s ago';
            h.age_seconds = 0;

            // Surgical update of just this row
            this.renderSummary();
            this._updateRow(h);
        } else {
            this.fetchData();
        }
    },

    getSortedHosts() {
        const col = this.sortColumn;
        const asc = this.sortAsc;
        return [...this.hosts].sort(function(a, b) {
            let va, vb;
            switch (col) {
                case 'hostname': va = a.hostname.toLowerCase(); vb = b.hostname.toLowerCase(); break;
                case 'cpu': va = a.cpu; vb = b.cpu; break;
                case 'ram': va = a.ram; vb = b.ram; break;
                case 'disk': va = a.disk; vb = b.disk; break;
                case 'status': va = a.is_online ? 1 : 0; vb = b.is_online ? 1 : 0; break;
                case 'state': va = a.system_state; vb = b.system_state; break;
                case 'last_seen': va = a.last_seen || ''; vb = b.last_seen || ''; break;
                default: va = a.hostname; vb = b.hostname;
            }
            if (va < vb) return asc ? -1 : 1;
            if (va > vb) return asc ? 1 : -1;
            return 0;
        });
    },

    renderAll() {
        this.renderSummary();
        this.renderTable();
    },

    renderSummary() {
        const total = this.hosts.length;
        const online = this.hosts.filter(h => h.is_online).length;
        const cpuValues = this.hosts.filter(h => h.is_online).map(h => h.cpu);
        const ramValues = this.hosts.filter(h => h.is_online).map(h => h.ram);

        const avgCpu = cpuValues.length ? Math.round(cpuValues.reduce((a, b) => a + b, 0) / cpuValues.length) : 0;
        const avgRam = ramValues.length ? Math.round(ramValues.reduce((a, b) => a + b, 0) / ramValues.length) : 0;
        const highLoad = this.hosts.filter(h => h.cpu >= 90 || h.ram >= 90).length;

        const set = function(id, val) {
            const el = document.getElementById(id);
            if (el && el.textContent !== String(val)) el.textContent = val;
        };
        set('sumTotal', total);
        set('sumOnline', online);
        set('sumAvgCpu', avgCpu + '%');
        set('sumAvgRam', avgRam + '%');
        set('sumHighLoad', highLoad);
    },

    renderTable() {
        const sorted = this.getSortedHosts();
        const tbody = document.getElementById('monitoringBody');
        const empty = document.getElementById('emptyMonitoring');
        if (!tbody) return;

        if (!sorted.length) {
            tbody.innerHTML = '';
            this._rowElements = {};
            if (empty) empty.style.display = 'block';
            return;
        }
        if (empty) empty.style.display = 'none';

        // Rebuild order - reuse existing rows, create new ones
        const currentHostnames = new Set(sorted.map(h => h.hostname));

        // Remove rows that no longer exist
        for (const hostname of Object.keys(this._rowElements)) {
            if (!currentHostnames.has(hostname)) {
                const tr = this._rowElements[hostname];
                if (tr && tr.parentNode) tr.parentNode.removeChild(tr);
                delete this._rowElements[hostname];
            }
        }

        // Build/update rows in sorted order
        const fragment = document.createDocumentFragment();
        for (const h of sorted) {
            let tr = this._rowElements[h.hostname];
            if (!tr) {
                tr = this._createRow(h);
                this._rowElements[h.hostname] = tr;
            } else {
                this._updateRowElement(tr, h);
            }
            fragment.appendChild(tr);
        }
        tbody.appendChild(fragment);
    },

    _createRow(h) {
        const tr = document.createElement('tr');
        tr.style.cursor = 'pointer';
        tr.dataset.hostname = h.hostname;
        tr.onclick = function() { window.location.href = '/host/' + encodeURIComponent(h.hostname); };

        tr.innerHTML =
            '<td><strong>' + App.esc(h.hostname) + '</strong></td>' +
            '<td class="' + this.getCellClasses(h.cpu) + '" data-field="cpu">' + h.cpu + '%</td>' +
            '<td class="' + this.getCellClasses(h.ram) + '" data-field="ram">' + h.ram + '%</td>' +
            '<td class="' + this.getCellClasses(h.disk) + '" data-field="disk">' + h.disk + '%</td>' +
            '<td data-field="status"><span class="badge ' + (h.is_online ? 'online' : 'offline') + '">' + (h.is_online ? 'Online' : 'Offline') + '</span></td>' +
            '<td data-field="state">' + App.esc(h.system_state) + '</td>' +
            '<td class="ts-cell" data-field="last_seen">' + App.formatDateShort(h.last_seen) + '</td>';
        return tr;
    },

    _updateRow(h) {
        const tr = this._rowElements[h.hostname];
        if (tr) this._updateRowElement(tr, h);
    },

    _updateRowElement(tr, h) {
        const cpuTd = tr.querySelector('[data-field="cpu"]');
        if (cpuTd) {
            const newCls = this.getCellClasses(h.cpu);
            if (cpuTd.className !== newCls) cpuTd.className = newCls;
            if (cpuTd.textContent !== h.cpu + '%') cpuTd.textContent = h.cpu + '%';
        }
        const ramTd = tr.querySelector('[data-field="ram"]');
        if (ramTd) {
            const newCls = this.getCellClasses(h.ram);
            if (ramTd.className !== newCls) ramTd.className = newCls;
            if (ramTd.textContent !== h.ram + '%') ramTd.textContent = h.ram + '%';
        }
        const diskTd = tr.querySelector('[data-field="disk"]');
        if (diskTd) {
            const newCls = this.getCellClasses(h.disk);
            if (diskTd.className !== newCls) diskTd.className = newCls;
            if (diskTd.textContent !== h.disk + '%') diskTd.textContent = h.disk + '%';
        }
        const statusTd = tr.querySelector('[data-field="status"]');
        if (statusTd) {
            const newHtml = '<span class="badge ' + (h.is_online ? 'online' : 'offline') + '">' + (h.is_online ? 'Online' : 'Offline') + '</span>';
            if (statusTd.innerHTML !== newHtml) statusTd.innerHTML = newHtml;
        }
        const stateTd = tr.querySelector('[data-field="state"]');
        if (stateTd && stateTd.textContent !== h.system_state) stateTd.textContent = h.system_state;

        const lastTd = tr.querySelector('[data-field="last_seen"]');
        const lastVal = App.formatDateShort(h.last_seen);
        if (lastTd && lastTd.textContent !== lastVal) lastTd.textContent = lastVal;
    },

    getCellClasses(value) {
        if (value >= 90) return 'cell-red cell-bg-red';
        if (value >= 70) return 'cell-yellow cell-bg-yellow';
        return 'cell-green cell-bg-green';
    }
};

document.addEventListener('DOMContentLoaded', () => Monitoring.init());
