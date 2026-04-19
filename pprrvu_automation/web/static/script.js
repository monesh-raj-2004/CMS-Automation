/* ══════════════════════════════════════════════════════════════════
   CMS PPRRVU, Anesthesia & NPA Dashboard — Client-Side Logic
   ══════════════════════════════════════════════════════════════════ */

// ── State ─────────────────────────────────────────────────────────
let currentSource = 'pprrvu';
let currentPage = 1;
let anesCurrentPage = 1;
let npaCurrentPage = 1;
const perPage = 50;
let totalPages = 0;
let anesTotalPages = 0;
let npaTotalPages = 0;
let searchTimeout = null;
let anesSearchTimeout = null;
let npaSearchTimeout = null;
let statusPollInterval = null;

const SOURCE_URLS = {
    pprrvu: 'https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files',
    anesthesia: 'https://www.cms.gov/medicare/payment/fee-schedules/physician/anesthesiologists-center',
    npa: 'https://www.cms.gov/medicare/payment/fee-schedules/physician/national-payment-amount-file',
};

const SOURCE_LABELS = {
    pprrvu: 'Run PPRRVU Pipeline',
    anesthesia: 'Run Anesthesia Pipeline',
    npa: 'Run NPA Pipeline',
};

// ── Initialize ────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    loadStats();
    loadAnesStats();
    loadNpaStats();
    loadFilters();
    loadAnesFilters();
    loadNpaFilters();
    loadData();
    loadAnesData();
    loadNpaData();
    loadHistory();
    checkPipelineStatus();
});

// ── API Helpers ───────────────────────────────────────────────────
async function api(endpoint) {
    const response = await fetch(endpoint);
    return response.json();
}

async function apiPost(endpoint) {
    const response = await fetch(endpoint, { method: 'POST' });
    return response.json();
}

// ── Source Switching ──────────────────────────────────────────────
function switchSource(source) {
    currentSource = source;

    // Update tabs
    document.getElementById('tab-pprrvu').classList.toggle('active', source === 'pprrvu');
    document.getElementById('tab-anesthesia').classList.toggle('active', source === 'anesthesia');
    document.getElementById('tab-npa').classList.toggle('active', source === 'npa');

    // Toggle sections
    toggleSection('stats-section-pprrvu', source === 'pprrvu');
    toggleSection('data-section-pprrvu', source === 'pprrvu');
    toggleSection('stats-section-anes', source === 'anesthesia');
    toggleSection('data-section-anes', source === 'anesthesia');
    toggleSection('stats-section-npa', source === 'npa');
    toggleSection('data-section-npa', source === 'npa');

    // Update source link
    document.getElementById('source-link').href = SOURCE_URLS[source];

    // Update run button text
    const btn = document.getElementById('run-pipeline-btn');
    if (!btn.disabled) {
        btn.innerHTML = `
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                <path d="M4 2L14 8L4 14V2Z" fill="currentColor"/>
            </svg>
            ${SOURCE_LABELS[source]}`;
    }
}

function toggleSection(id, show) {
    const el = document.getElementById(id);
    if (show) {
        el.classList.remove('hidden');
        el.style.animation = 'fadeSlideIn 0.35s ease forwards';
    } else {
        el.classList.add('hidden');
    }
}

// ── PPRRVU Stats ──────────────────────────────────────────────────
async function loadStats() {
    try {
        const stats = await api('/api/stats');
        animateNumber('stat-total-records', stats.total_records || 0);
        animateNumber('stat-unique-hcpcs', stats.unique_hcpcs || 0);
        const yearsText = stats.min_year && stats.max_year ? `${stats.min_year}–${stats.max_year}` : '—';
        document.getElementById('stat-years-covered').textContent = stats.years_covered ? yearsText : '—';
        animateNumber('stat-quarters-loaded', stats.quarters_loaded || 0);
        document.getElementById('pprrvu-count').textContent = stats.total_records ? stats.total_records.toLocaleString() : '—';
    } catch (e) { console.error('Error loading stats:', e); }
}

// ── Anesthesia Stats ─────────────────────────────────────────────
async function loadAnesStats() {
    try {
        const stats = await api('/api/anes/stats');
        animateNumber('stat-anes-total', stats.total_records || 0);
        animateNumber('stat-anes-localities', stats.unique_localities || 0);
        const yearsText = stats.min_year && stats.max_year ? `${stats.min_year}–${stats.max_year}` : '—';
        document.getElementById('stat-anes-years').textContent = stats.years_covered ? stats.years_covered : '—';
        document.getElementById('stat-anes-year-range').textContent = stats.min_year ? yearsText : '—';
        document.getElementById('anes-count').textContent = stats.total_records ? stats.total_records.toLocaleString() : '—';
    } catch (e) { console.error('Error loading anes stats:', e); }
}

// ── NPA Stats ─────────────────────────────────────────────────────
async function loadNpaStats() {
    try {
        const stats = await api('/api/npa/stats');
        animateNumber('stat-npa-total', stats.total_records || 0);
        animateNumber('stat-npa-hcpcs', stats.unique_hcpcs || 0);
        const yearsText = stats.min_year && stats.max_year ? `${stats.min_year}–${stats.max_year}` : '—';
        document.getElementById('stat-npa-years').textContent = stats.years_covered ? yearsText : '—';
        animateNumber('stat-npa-quarters', stats.quarters_loaded || 0);
        document.getElementById('npa-count').textContent = stats.total_records ? stats.total_records.toLocaleString() : '—';
    } catch (e) { console.error('Error loading NPA stats:', e); }
}

function animateNumber(elementId, target) {
    const el = document.getElementById(elementId);
    if (!el) return;
    if (target === 0) { el.textContent = '0'; return; }
    const duration = 600;
    const startTime = performance.now();
    function update(currentTime) {
        const elapsed = currentTime - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = Math.round(target * eased).toLocaleString();
        if (progress < 1) requestAnimationFrame(update);
    }
    requestAnimationFrame(update);
}

// ── Filters ───────────────────────────────────────────────────────
async function loadFilters() {
    try {
        const filters = await api('/api/filters');
        populateSelect('filter-year', filters.years);
        populateSelect('filter-quarter', filters.quarters);
        populateSelect('filter-status', filters.status_codes, true);
    } catch (e) { console.error('Error loading filters:', e); }
}

async function loadAnesFilters() {
    try {
        const filters = await api('/api/anes/filters');
        populateSelect('anes-filter-year', filters.years);
    } catch (e) { console.error('Error loading anes filters:', e); }
}

async function loadNpaFilters() {
    try {
        const filters = await api('/api/npa/filters');
        populateSelect('npa-filter-year', filters.years);
        populateSelect('npa-filter-quarter', filters.quarters || []);
    } catch (e) { console.error('Error loading NPA filters:', e); }
}

function populateSelect(selectId, values, blankLabel) {
    const select = document.getElementById(selectId);
    // Remove old dynamic options (keep first "All..." option)
    while (select.options.length > 1) select.remove(1);
    values.forEach(v => {
        const opt = document.createElement('option');
        opt.value = v;
        opt.textContent = (blankLabel && !v) ? '(blank)' : v;
        select.appendChild(opt);
    });
}

function applyFilters() { currentPage = 1; loadData(); }
function applyAnesFilters() { anesCurrentPage = 1; loadAnesData(); }
function applyNpaFilters() { npaCurrentPage = 1; loadNpaData(); }

function debounceSearch() { clearTimeout(searchTimeout); searchTimeout = setTimeout(() => { currentPage = 1; loadData(); }, 350); }
function debounceAnesSearch() { clearTimeout(anesSearchTimeout); anesSearchTimeout = setTimeout(() => { anesCurrentPage = 1; loadAnesData(); }, 350); }
function debounceNpaSearch() { clearTimeout(npaSearchTimeout); npaSearchTimeout = setTimeout(() => { npaCurrentPage = 1; loadNpaData(); }, 350); }

// ── PPRRVU Data Table ─────────────────────────────────────────────
async function loadData() {
    const tbody = document.getElementById('data-tbody');
    const year = document.getElementById('filter-year').value;
    const quarter = document.getElementById('filter-quarter').value;
    const status = document.getElementById('filter-status').value;
    const search = document.getElementById('filter-search').value;

    let url = `/api/data?page=${currentPage}&per_page=${perPage}`;
    if (year) url += `&year=${year}`;
    if (quarter) url += `&quarter=${quarter}`;
    if (status) url += `&status_code=${encodeURIComponent(status)}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    try {
        const result = await api(url);
        totalPages = result.total_pages;
        if (result.data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="7" class="loading-cell">No data found. Run the pipeline to download and process files.</td></tr>';
        } else {
            tbody.innerHTML = result.data.map(row => `
                <tr>
                    <td>${esc(row.HCPCS)}</td><td>${esc(row.MOD)}</td><td>${esc(row.MP_RVU)}</td>
                    <td>${esc(row.CONV_FACTOR)}</td>
                    <td><span class="badge badge-green">${esc(row.STATUS_CODE)}</span></td>
                    <td>${row.source_year}</td><td>${esc(row.source_quarter)}</td>
                </tr>`).join('');
        }
        updatePagination('pagination-text', 'page-indicator', 'prev-btn', 'next-btn', currentPage, totalPages, result.total, perPage);
    } catch (e) {
        console.error('Error loading data:', e);
        tbody.innerHTML = '<tr><td colspan="7" class="loading-cell">Error loading data.</td></tr>';
    }
}

// ── Anesthesia Data Table ─────────────────────────────────────────
async function loadAnesData() {
    const tbody = document.getElementById('anes-data-tbody');
    const year = document.getElementById('anes-filter-year').value;
    const search = document.getElementById('anes-filter-search').value;
    let url = `/api/anes/data?page=${anesCurrentPage}&per_page=${perPage}`;
    if (year) url += `&year=${year}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    try {
        const result = await api(url);
        anesTotalPages = result.total_pages;
        if (result.data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="loading-cell">No anesthesia data found. Run the Anesthesia pipeline.</td></tr>';
        } else {
            tbody.innerHTML = result.data.map(row => `
                <tr>
                    <td>${esc(row.CONTRACTOR)}</td><td>${esc(row.LOCALITY)}</td>
                    <td style="font-weight:600;color:var(--text-primary)">${esc(row.LOCALITY_NAME)}</td>
                    <td><span class="badge badge-indigo">${esc(row.WORK_GPCI)}</span></td>
                    <td><span class="badge badge-emerald">${esc(row.ANES_CF)}</span></td>
                    <td>${row.source_year}</td>
                </tr>`).join('');
        }
        updatePagination('anes-pagination-text', 'anes-page-indicator', 'anes-prev-btn', 'anes-next-btn', anesCurrentPage, anesTotalPages, result.total, perPage);
    } catch (e) {
        console.error('Error loading anes data:', e);
        tbody.innerHTML = '<tr><td colspan="6" class="loading-cell">Error loading data.</td></tr>';
    }
}

// ── NPA Data Table ────────────────────────────────────────────────
async function loadNpaData() {
    const tbody = document.getElementById('npa-data-tbody');
    const year = document.getElementById('npa-filter-year').value;
    const quarter = document.getElementById('npa-filter-quarter').value;
    const search = document.getElementById('npa-filter-search').value;
    let url = `/api/npa/data?page=${npaCurrentPage}&per_page=${perPage}`;
    if (year) url += `&year=${year}`;
    if (quarter) url += `&quarter=${quarter}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    try {
        const result = await api(url);
        npaTotalPages = result.total_pages;
        if (result.data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="9" class="loading-cell">No NPA data found. Run the NPA pipeline to download and process files.</td></tr>';
        } else {
            tbody.innerHTML = result.data.map(row => `
                <tr>
                    <td>${esc(row.YEAR)}</td>
                    <td>${esc(row.CARRIER)}</td>
                    <td>${esc(row.LOCALITY)}</td>
                    <td style="font-weight:600;color:var(--text-primary)">${esc(row.HCPCS)}</td>
                    <td>${esc(row.MODIFIER)}</td>
                    <td><span class="badge badge-cyan">${esc(row.NON_FACILITY_FEE)}</span></td>
                    <td><span class="badge badge-cyan">${esc(row.FACILITY_FEE)}</span></td>
                    <td><span class="badge badge-green">${esc(row.STATUS_CODE)}</span></td>
                    <td>${esc(row.source_quarter)}</td>
                </tr>`).join('');
        }
        updatePagination('npa-pagination-text', 'npa-page-indicator', 'npa-prev-btn', 'npa-next-btn', npaCurrentPage, npaTotalPages, result.total, perPage);
    } catch (e) {
        console.error('Error loading NPA data:', e);
        tbody.innerHTML = '<tr><td colspan="9" class="loading-cell">Error loading data.</td></tr>';
    }
}

// ── Pagination Helpers ────────────────────────────────────────────
function updatePagination(textId, indicatorId, prevId, nextId, page, pages, total, pp) {
    const start = (page - 1) * pp + 1;
    const end = Math.min(page * pp, total);
    document.getElementById(textId).textContent =
        total > 0 ? `Showing ${start.toLocaleString()}–${end.toLocaleString()} of ${total.toLocaleString()}` : 'No records';
    document.getElementById(indicatorId).textContent = `Page ${page} of ${pages || 1}`;
    document.getElementById(prevId).disabled = page <= 1;
    document.getElementById(nextId).disabled = page >= pages;
}

function prevPage() { if (currentPage > 1) { currentPage--; loadData(); } }
function nextPage() { if (currentPage < totalPages) { currentPage++; loadData(); } }
function anesePrevPage() { if (anesCurrentPage > 1) { anesCurrentPage--; loadAnesData(); } }
function aneseNextPage() { if (anesCurrentPage < anesTotalPages) { anesCurrentPage++; loadAnesData(); } }
function npaPrevPage() { if (npaCurrentPage > 1) { npaCurrentPage--; loadNpaData(); } }
function npaNextPage() { if (npaCurrentPage < npaTotalPages) { npaCurrentPage++; loadNpaData(); } }

// ── History ───────────────────────────────────────────────────────
async function loadHistory() {
    const tbody = document.getElementById('history-tbody');
    try {
        const history = await api('/api/history');
        if (history.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="loading-cell">No processing history yet. Run a pipeline to get started.</td></tr>';
        } else {
            tbody.innerHTML = history.map(row => {
                const st = row.source_type || 'pprrvu';
                const badges = {
                    pprrvu: '<span class="badge badge-indigo">PPRRVU</span>',
                    anesthesia: '<span class="badge badge-emerald">Anesthesia</span>',
                    npa: '<span class="badge badge-cyan">NPA</span>',
                };
                return `
                    <tr>
                        <td style="font-weight:600;color:var(--text-primary)">${esc(row.rvu_label)}</td>
                        <td>${badges[st] || badges.pprrvu}</td>
                        <td>${row.year}</td>
                        <td>${esc(row.quarter || '—')}</td>
                        <td>${(row.rows_total || 0).toLocaleString()}</td>
                        <td><span class="badge badge-green">${(row.rows_inserted || 0).toLocaleString()}</span></td>
                        <td><span class="badge badge-amber">${(row.rows_skipped || 0).toLocaleString()}</span></td>
                        <td>${formatDate(row.processed_at)}</td>
                    </tr>`;
            }).join('');
            document.getElementById('last-run-text').textContent = `Last run: ${formatDate(history[0].processed_at)}`;
        }
    } catch (e) { console.error('Error loading history:', e); }
}

// ── Pipeline Control ──────────────────────────────────────────────
async function triggerPipeline() {
    const btn = document.getElementById('run-pipeline-btn');
    btn.disabled = true;
    btn.innerHTML = '<div class="spinner" style="width:14px;height:14px;border-width:2px"></div> Running...';

    try {
        const result = await apiPost(`/api/run?source=${currentSource}`);
        if (result.status === 'error') { alert(result.message); resetRunButton(); return; }
        const label = SOURCE_LABELS[currentSource] || 'Pipeline';
        showBanner(`${label.replace('Run ', '')} is running — this may take several minutes...`);
        startStatusPolling();
    } catch (e) {
        console.error('Error triggering pipeline:', e);
        alert('Failed to start pipeline');
        resetRunButton();
    }
}

function startStatusPolling() {
    if (statusPollInterval) clearInterval(statusPollInterval);
    statusPollInterval = setInterval(async () => {
        try {
            const status = await api('/api/status');
            if (!status.running) {
                clearInterval(statusPollInterval);
                statusPollInterval = null;
                hideBanner();
                resetRunButton();
                loadStats(); loadAnesStats(); loadNpaStats();
                loadData(); loadAnesData(); loadNpaData();
                loadHistory(); loadFilters(); loadAnesFilters(); loadNpaFilters();
                if (status.last_result) showResultModal(status.last_result);
            }
        } catch (e) { console.error('Error polling status:', e); }
    }, 3000);
}

async function checkPipelineStatus() {
    try {
        const status = await api('/api/status');
        if (status.running) {
            const btn = document.getElementById('run-pipeline-btn');
            btn.disabled = true;
            btn.innerHTML = '<div class="spinner" style="width:14px;height:14px;border-width:2px"></div> Running...';
            showBanner('Pipeline is running...');
            startStatusPolling();
        }
    } catch (e) { /* ignore */ }
}

function resetRunButton() {
    const btn = document.getElementById('run-pipeline-btn');
    btn.disabled = false;
    btn.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M4 2L14 8L4 14V2Z" fill="currentColor"/>
        </svg>
        ${SOURCE_LABELS[currentSource]}`;
}

function showBanner(text) {
    const banner = document.getElementById('pipeline-banner');
    document.getElementById('pipeline-banner-text').textContent = text;
    banner.classList.remove('hidden');
}
function hideBanner() { document.getElementById('pipeline-banner').classList.add('hidden'); }

// ── Result Modal ──────────────────────────────────────────────────
function showResultModal(result) {
    const body = document.getElementById('modal-body');
    const statusClass = result.status === 'success' ? 'result-success' : 'result-error';
    const statusText = result.status === 'success' ? '✓ Success' : '✗ Failed';
    let html = `
        <div class="result-item"><span class="result-label">Status</span><span class="result-value ${statusClass}">${statusText}</span></div>
        <div class="result-item"><span class="result-label">Files Processed</span><span class="result-value">${result.files_processed || 0}</span></div>
        <div class="result-item"><span class="result-label">Total Inserted</span><span class="result-value">${(result.total_inserted || 0).toLocaleString()}</span></div>
        <div class="result-item"><span class="result-label">Duration</span><span class="result-value">${result.duration || '—'}</span></div>
    `;
    if (result.message) html += `<div class="result-item"><span class="result-label">Message</span><span class="result-value">${esc(result.message)}</span></div>`;
    if (result.details && result.details.length > 0) {
        html += '<hr style="border-color:var(--border-subtle);margin:12px 0">';
        html += '<div style="font-size:0.78rem;color:var(--text-muted);margin-bottom:8px;font-weight:600">Details</div>';
        result.details.forEach(d => {
            const cls = d.status === 'success' ? 'result-success' : 'result-error';
            html += `<div class="result-item"><span class="result-label">${esc(d.label)}</span><span class="result-value ${cls}">${d.status === 'success' ? `✓ ${(d.inserted||0).toLocaleString()} new` : `✗ ${esc(d.message || 'error')}`}</span></div>`;
        });
    }
    body.innerHTML = html;
    document.getElementById('result-modal').classList.remove('hidden');
}
function closeModal() { document.getElementById('result-modal').classList.add('hidden'); }

// ── Utilities ─────────────────────────────────────────────────────
function esc(str) {
    if (str === null || str === undefined) return '';
    const div = document.createElement('div');
    div.textContent = String(str);
    return div.innerHTML;
}

function formatDate(isoString) {
    if (!isoString) return '—';
    try {
        const d = new Date(isoString);
        return d.toLocaleString('en-US', { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    } catch { return isoString; }
}
