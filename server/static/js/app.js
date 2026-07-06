/* ============================================================================
   KioskMode Monitor - Shared Application Logic
   SSE connection, auto-refresh, utility functions
   ============================================================================ */

const App = {
    es: null,
    reconnectDelay: 1000,
    maxReconnectDelay: 30000,
    refreshInterval: null,

    // ===== INIT =====
    init() {
        this.connectSSE();
        this.startAutoRefresh();
    },

    // ===== SSE CONNECTION =====
    connectSSE() {
        if (this.es) {
            this.es.close();
        }
        this.es = new EventSource('/api/stream');

        this.es.onopen = () => {
            this.reconnectDelay = 1000;
            this.setConnected(true);
        };

        this.es.addEventListener('status_update', (e) => {
            try {
                const data = JSON.parse(e.data);
                document.dispatchEvent(new CustomEvent('sse:status_update', { detail: data }));
                this.flashDot();
                this.updateLastTime();
            } catch (err) {
                console.error('SSE status_update parse error:', err);
            }
        });

        this.es.addEventListener('new_error', (e) => {
            try {
                const data = JSON.parse(e.data);
                document.dispatchEvent(new CustomEvent('sse:new_error', { detail: data }));
                this.flashDot();
                this.updateLastTime();
            } catch (err) {
                console.error('SSE new_error parse error:', err);
            }
        });

        this.es.addEventListener('ping', () => {
            // keepalive
        });

        this.es.onerror = () => {
            this.setConnected(false);
            this.es.close();
            setTimeout(() => this.connectSSE(), this.reconnectDelay);
            this.reconnectDelay = Math.min(this.reconnectDelay * 2, this.maxReconnectDelay);
        };
    },

    // ===== CONNECTION STATUS =====
    setConnected(connected) {
        const dot = document.getElementById('liveDot');
        const status = document.getElementById('connectionStatus');
        if (dot && status) {
            if (connected) {
                dot.classList.add('connected');
                dot.classList.remove('flash');
                status.textContent = 'Live';
            } else {
                dot.classList.remove('connected');
                status.textContent = 'Reconnecting...';
            }
        }
    },

    flashDot() {
        const dot = document.getElementById('liveDot');
        if (dot) {
            dot.classList.remove('flash');
            // Force reflow to restart animation
            void dot.offsetWidth;
            dot.classList.add('flash');
            setTimeout(() => {
                dot.classList.remove('flash');
                dot.classList.add('connected');
            }, 300);
        }
    },

    updateLastTime() {
        const el = document.getElementById('lastUpdate');
        if (el) {
            el.textContent = new Date().toLocaleString('pl-PL');
        }
    },

    // ===== AUTO REFRESH =====
    startAutoRefresh() {
        if (this.refreshInterval) clearInterval(this.refreshInterval);
        this.refreshInterval = setInterval(() => {
            document.dispatchEvent(new CustomEvent('app:refresh'));
        }, 30000);
    },

    // ===== UTILITY FUNCTIONS =====

    /**
     * Format seconds into human-readable age string (Polish).
     */
    formatAge(seconds) {
        if (seconds == null || isNaN(seconds)) return '?';
        // Negative age = clock skew - show as 0 (do not hide it via Math.abs)
        if (seconds < 0) seconds = 0;
        if (seconds < 60) return Math.floor(seconds) + 's ago';
        if (seconds < 3600) return Math.floor(seconds / 60) + 'm ago';
        if (seconds < 86400) return Math.floor(seconds / 3600) + 'h ago';
        return Math.floor(seconds / 86400) + 'd ago';
    },

    /**
     * Format ISO timestamp to local Polish date string.
     */
    formatDate(iso) {
        if (!iso) return '?';
        try {
            return new Date(iso).toLocaleString('pl-PL');
        } catch {
            return iso.substring(0, 19);
        }
    },

    /**
     * Format ISO timestamp to short time (just date + time, no ms).
     */
    formatDateShort(iso) {
        if (!iso) return '?';
        return (iso || '').substring(0, 19).replace('T', ' ');
    },

    /**
     * Fetch JSON from URL with error handling.
     */
    async fetchJSON(url) {
        try {
            const res = await fetch(url);
            if (!res.ok) throw new Error('HTTP ' + res.status);
            return await res.json();
        } catch (err) {
            console.error('fetchJSON error:', url, err);
            return null;
        }
    },

    /**
     * Escape HTML entities.
     */
    esc(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    },

    /**
     * Get color class based on percentage value.
     */
    getColorClass(value) {
        if (value >= 90) return 'red';
        if (value >= 70) return 'yellow';
        return 'green';
    },

    /**
     * Update error badge in navigation.
     */
    updateErrorBadge(count) {
        const badge = document.getElementById('errBadge');
        if (badge) {
            if (count > 0) {
                badge.textContent = count;
                badge.style.display = 'inline';
            } else {
                badge.style.display = 'none';
            }
        }
    }
};

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => App.init());
