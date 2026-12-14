<template>
    <div class="container my-4">
        <div class="d-flex align-items-center gap-2 mb-3">
            <h2 class="mb-0">SQL Query</h2>
            <span
                v-if="isReadonly"
                class="badge bg-warning text-dark"
                title="Only SELECT / SHOW / EXPLAIN statements are permitted for non-superusers"
                >Read-only</span
            >
            <span v-else class="badge bg-success" title="Full read-write access"
                >Read-write</span
            >
            <button
                type="button"
                class="btn btn-sm btn-outline-secondary ms-auto"
                @click="historyCollapsed = !historyCollapsed"
                :title="historyCollapsed ? 'Show history' : 'Hide history'"
            >
                <i
                    class="bi"
                    :class="
                        historyCollapsed
                            ? 'bi-chevron-left'
                            : 'bi-chevron-right'
                    "
                ></i>
                History
            </button>
        </div>

        <div class="row">
            <!-- Editor + results -->
            <div :class="historyCollapsed ? 'col-12' : 'col-md-8'">
                <div class="card mb-3">
                    <div class="card-body">
                        <div class="d-flex align-items-center gap-1">
                            <label class="form-label fw-bold mb-0">SQL</label>
                            <div
                                class="sql-help-wrap"
                                @mouseenter="showHelp = true"
                                @mouseleave="showHelp = false"
                            >
                                <button
                                    type="button"
                                    class="btn btn-link btn-sm p-0 text-muted"
                                    @click.prevent
                                    title="SQL command help"
                                >
                                    <i class="bi bi-question-circle"></i>
                                </button>
                                <div v-if="showHelp" class="sql-help-popover">
                                    <table
                                        class="table table-sm table-bordered mb-0"
                                    >
                                        <thead class="table-dark">
                                            <tr>
                                                <th class="command-col">
                                                    Command
                                                </th>
                                                <th>What it does</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr
                                                v-for="c in commandHelp"
                                                :key="c.cmd"
                                            >
                                                <td class="command-col">
                                                    <code>{{ c.cmd }}</code>
                                                </td>
                                                <td>{{ c.desc }}</td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        </div>
                        <textarea
                            v-model="sql"
                            class="form-control font-monospace"
                            rows="6"
                            spellcheck="false"
                            placeholder="SELECT * FROM silrec.polygon LIMIT 10;"
                            @keydown.ctrl.enter.prevent="runQuery"
                            @keydown.meta.enter.prevent="runQuery"
                        ></textarea>
                        <div class="d-flex align-items-center gap-2 mt-2">
                            <button
                                type="button"
                                class="btn btn-primary"
                                @click="runQuery"
                                :disabled="running || !sql.trim()"
                                title="Run query (Ctrl+Enter)"
                            >
                                <span
                                    v-if="running"
                                    class="spinner-border spinner-border-sm me-1"
                                ></span>
                                Run
                            </button>
                            <button
                                type="button"
                                class="btn btn-outline-secondary"
                                @click="clearEditor"
                            >
                                Clear
                            </button>
                        </div>
                    </div>
                </div>

                <div v-if="error" class="alert alert-danger">
                    <div class="fw-bold mb-1">Error</div>
                    <pre class="mb-0" style="white-space: pre-wrap">{{
                        error
                    }}</pre>
                </div>

                <div v-if="result" class="card mb-3">
                    <div
                        class="card-header d-flex justify-content-between align-items-center"
                    >
                        <span class="fw-bold">Results</span>
                        <div class="d-flex align-items-center gap-2">
                            <span class="text-muted small">{{
                                resultSummary
                            }}</span>
                            <button
                                type="button"
                                class="btn btn-sm btn-outline-secondary"
                                @click="exportCsv"
                                :disabled="!hasTabularResult"
                                title="Export results to CSV"
                            >
                                <i class="bi bi-filetype-csv me-1"></i>CSV
                            </button>
                            <button
                                type="button"
                                class="btn btn-sm btn-outline-secondary"
                                @click="exportExcel"
                                :disabled="!hasTabularResult"
                                title="Export results to Excel"
                            >
                                <i class="bi bi-file-earmark-excel me-1"></i
                                >Excel
                            </button>
                        </div>
                    </div>
                    <div class="card-body p-0">
                        <div
                            v-if="result.columns && result.columns.length"
                            class="table-responsive"
                            style="max-height: 60vh; overflow: auto"
                        >
                            <table
                                class="table table-sm table-striped table-bordered mb-0"
                            >
                                <thead
                                    class="table-dark"
                                    style="position: sticky; top: 0"
                                >
                                    <tr>
                                        <th
                                            v-for="c in result.columns"
                                            :key="c"
                                            class="font-monospace"
                                        >
                                            {{ c }}
                                        </th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr
                                        v-for="(row, i) in result.rows"
                                        :key="i"
                                    >
                                        <td
                                            v-for="(cell, j) in row"
                                            :key="j"
                                            class="font-monospace"
                                        >
                                            {{ cell === null ? 'NULL' : cell }}
                                        </td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                        <div v-else class="p-3 text-muted">
                            {{ resultSummary }}
                        </div>
                    </div>
                </div>
            </div>

            <!-- History (collapsible side panel) -->
            <div v-if="!historyCollapsed" class="col-md-4">
                <div class="card">
                    <div
                        class="card-header d-flex justify-content-between align-items-center"
                    >
                        <span class="fw-bold">History</span>
                        <button
                            type="button"
                            class="btn btn-sm btn-outline-secondary"
                            @click="confirmClearHistory"
                            title="Clear history"
                            :disabled="!history.length"
                        >
                            <i class="bi bi-trash"></i>
                        </button>
                    </div>
                    <div
                        class="card-body p-0"
                        style="max-height: 70vh; overflow-y: auto"
                    >
                        <div v-if="!history.length" class="p-3 text-muted">
                            No queries yet.
                        </div>
                        <div
                            v-for="h in history"
                            :key="h.id"
                            class="history-item border-bottom p-2"
                            role="button"
                            @click="loadHistory(h)"
                            :title="'Click to load into the editor'"
                        >
                            <div class="font-monospace text-truncate small">
                                {{ h.query }}
                            </div>
                            <div class="text-muted small">
                                <span
                                    v-if="h.is_write"
                                    class="badge bg-secondary me-1"
                                    >write</span
                                >
                                <span
                                    v-else
                                    class="badge bg-info text-dark me-1"
                                    >read</span
                                >
                                {{ h.error ? 'error' : h.row_count + ' rows' }}
                                <span v-if="h.created"> · {{ h.created }}</span>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</template>

<script>
import { helpers } from '@/utils/hooks';
import * as XLSX from 'xlsx-js-style';

export default {
    name: 'SqlQuery',
    data() {
        return {
            sql: '',
            running: false,
            error: null,
            result: null,
            history: [],
            historyCollapsed: false,
            isReadonly: true,
            isSuperuser: false,
            showHelp: false,
            commandHelp: [
                {
                    cmd: '\\d (or \\dt)',
                    desc: 'List all tables and views (schema, name, type)',
                },
                {
                    cmd: '\\d <table_name>',
                    desc: 'Describe a table — columns, type, nullable, default',
                },
                {
                    cmd: '\\d <table_name>*',
                    desc: 'List tables matching a wildcard (* = any chars, ? = one char)',
                },
                { cmd: '\\l', desc: 'List databases (superuser only)' },
                { cmd: '\\dn', desc: 'List schemas (superuser only)' },
                { cmd: '\\?', desc: 'Help' },
                { cmd: 'Ctrl+Enter', desc: 'Run the query' },
            ],
        };
    },
    computed: {
        resultSummary() {
            if (!this.result) return '';
            if (this.result.is_write) {
                return `${this.result.row_count} rows affected`;
            }
            const suffix = this.result.truncated
                ? ` (showing first ${this.result.row_count})`
                : '';
            return `${this.result.row_count} rows${suffix}`;
        },
        hasTabularResult() {
            return !!(
                this.result &&
                this.result.columns &&
                this.result.columns.length
            );
        },
    },
    async mounted() {
        await this.loadState();
    },
    methods: {
        csrfToken() {
            return helpers.getCookie('csrftoken');
        },
        async loadState() {
            try {
                const response = await fetch('/api/sql-query/');
                const data = await response.json();
                this.isSuperuser = !!data.is_superuser;
                this.isReadonly = !!data.is_readonly;
                this.history = data.history || [];
            } catch (e) {
                console.error('Failed to load SQL query state', e);
            }
        },
        async runQuery() {
            if (!this.sql.trim() || this.running) return;
            this.running = true;
            this.error = null;
            this.result = null;
            try {
                const response = await fetch('/api/sql-query/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': this.csrfToken(),
                    },
                    body: JSON.stringify({ sql: this.sql }),
                });
                const data = await response.json();
                if (!response.ok) {
                    this.error = data.error || 'Query failed';
                    this.history = data.history || this.history;
                } else {
                    this.result = data;
                    this.history = data.history || this.history;
                }
            } catch (e) {
                this.error = e.message || 'Request failed';
            } finally {
                this.running = false;
            }
        },
        loadHistory(item) {
            this.sql = item.query;
        },
        clearEditor() {
            this.sql = '';
            this.result = null;
            this.error = null;
        },
        async confirmClearHistory() {
            if (!this.history.length) return;
            const confirmation = await swal.fire({
                title: 'Clear history?',
                text: 'All your query history will be lost.',
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Yes, clear it',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#dc3545',
                cancelButtonColor: '#6c757d',
            });
            if (!confirmation.isConfirmed) return;
            await this.clearHistory();
        },
        async clearHistory() {
            try {
                await fetch('/api/sql-query/history/', {
                    method: 'DELETE',
                    headers: { 'X-CSRFToken': this.csrfToken() },
                });
                this.history = [];
            } catch (e) {
                console.error('Failed to clear history', e);
            }
        },
        exportCsv() {
            if (!this.hasTabularResult) return;
            const cols = this.result.columns;
            const rows = this.result.rows;
            const esc = (v) => {
                if (v === null || v === undefined) return '';
                const s = String(v);
                if (/[",\n]/.test(s)) {
                    return '"' + s.replace(/"/g, '""') + '"';
                }
                return s;
            };
            const lines = [cols.map(esc).join(',')];
            for (const row of rows) {
                lines.push(row.map(esc).join(','));
            }
            const csv = lines.join('\n');
            this.downloadBlob(
                new Blob([csv], { type: 'text/csv;charset=utf-8;' }),
                'sql_query_results.csv'
            );
        },
        exportExcel() {
            if (!this.hasTabularResult) return;
            const aoa = [this.result.columns].concat(this.result.rows);
            const worksheet = XLSX.utils.aoa_to_sheet(aoa);
            const workbook = XLSX.utils.book_new();
            XLSX.utils.book_append_sheet(workbook, worksheet, 'Results');
            XLSX.writeFile(workbook, 'sql_query_results.xlsx');
        },
        downloadBlob(blob, filename) {
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        },
    },
};
</script>

<style scoped>
.history-item {
    cursor: pointer;
    transition: background-color 0.15s ease;
}
.history-item:hover {
    background-color: #f8f9fa;
}

.sql-help-wrap {
    position: relative;
    display: inline-block;
}
.sql-help-popover {
    position: absolute;
    top: 100%;
    left: 0;
    z-index: 1050;
    background: #fff;
    border: 1px solid #dee2e6;
    border-radius: 0.375rem;
    box-shadow: 0 0.5rem 1rem rgba(0, 0, 0, 0.18);
    padding: 0.5rem;
    min-width: 460px;
}
.sql-help-popover .table {
    font-size: 0.85rem;
}
.command-col {
    width: 30%;
    white-space: nowrap;
}
</style>
