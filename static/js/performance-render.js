/* Shared performance report renderer */

function formatDuration(seconds) {
    if (!seconds) return '—';
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return m + 'm ' + s + 's';
}

function formatDate(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) +
        ' ' + d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
}

function renderPerformanceHTML(data) {
    const passRate = data.total_exams ? Math.round(data.total_passed / data.total_exams * 100) : 0;

    let dailyBars = '';
    const daily = [...(data.daily_progress || [])].reverse().slice(-14);
    const maxScore = Math.max(...daily.map(d => d.total_score), 1);
    daily.forEach(d => {
        const h = Math.max(4, (d.total_score / maxScore) * 90);
        dailyBars += '<div class="day-col"><div class="day-bar" style="height:' + h + 'px" title="Score: ' +
            d.total_score + '"></div><div class="day-lbl">' + d.date.slice(5) + '</div></div>';
    });

    let attemptCards = '';
    data.attempts.forEach((a, idx) => {
        const secRows = Object.entries(a.section_scores || {}).map(([, sec]) =>
            '<div class="perf-sec-row"><span class="perf-sec-name">' + escapeHtml(sec.name) + '</span>' +
            '<div class="perf-sec-bar"><div class="perf-sec-fill" style="width:' + sec.accuracy + '%"></div></div>' +
            '<span class="perf-sec-score">' + sec.score + '/' + sec.max_score + ' (' + sec.accuracy + '%)</span></div>'
        ).join('');

        const weakTags = (a.weak_areas || []).slice(0, 4).map(w =>
            '<span class="tag tag-weak">' + escapeHtml(w.topic) + ' ' + w.accuracy + '%</span>'
        ).join('');

        attemptCards += '<div class="perf-attempt-card ' + (a.passed ? 'passed' : 'failed') + '">' +
            '<div class="perf-attempt-head" data-toggle="attempt-' + idx + '">' +
            '<div class="perf-attempt-title">' +
            '<span class="perf-attempt-num">#' + (data.attempts.length - idx) + '</span> ' +
            escapeHtml(a.paper_label) + '</div>' +
            '<div class="perf-attempt-meta">' +
            '<span class="score-pill ' + (a.passed ? 'pass' : 'fail') + '">' + a.score + '/' + a.max_score + '</span>' +
            '<span class="result-pill ' + (a.passed ? 'pass' : 'fail') + '">' + (a.passed ? 'PASSED' : 'NOT PASSED') + '</span>' +
            '</div></div>' +
            '<div class="perf-attempt-summary">' +
            '<span><strong>C:</strong> ' + a.correct + '</span>' +
            '<span><strong>W:</strong> ' + a.wrong + '</span>' +
            '<span><strong>U:</strong> ' + a.unattempted + '</span>' +
            '<span><strong>Acc:</strong> ' + (a.accuracy || 0) + '%</span>' +
            '<span><strong>Time:</strong> ' + formatDuration(a.time_taken_seconds) + '</span>' +
            '<span><strong>Date:</strong> ' + formatDate(a.attempted_at) + '</span>' +
            '<a href="/instructions?name=' + encodeURIComponent(data.name) +
            '&paper_id=' + encodeURIComponent(a.paper_id) + '" class="btn-reattempt">Re-attempt</a>' +
            '</div>' +
            '<div class="perf-attempt-detail" id="attempt-' + idx + '">' +
            '<div class="perf-sec-block"><div class="perf-sec-title">Section-wise Performance</div>' + secRows + '</div>' +
            (weakTags ? '<div class="perf-tags-block"><div class="perf-sec-title">Weak Areas</div>' + weakTags + '</div>' : '') +
            '</div></div>';
    });

    return '<div class="perf-dashboard">' +
        '<div class="perf-hero ' + (data.total_passed > 0 ? 'has-pass' : '') + '">' +
        '<div class="perf-hero-left">' +
        '<h2 class="perf-candidate-name">' + escapeHtml(data.name) + '</h2>' +
        '<p class="perf-member">Member since ' + formatDate(data.member_since).split(' ').slice(0, 3).join(' ') + '</p>' +
        '</div>' +
        '<div class="perf-hero-right">' +
        '<div class="perf-cutoff-badge">Cutoff: ' + data.cutoff + ' marks</div>' +
        '<div class="perf-pass-rate">' + passRate + '% pass rate</div>' +
        '</div></div>' +

        '<div class="stats-row perf-stats">' +
        '<div class="stat-box highlight"><div class="val">' + data.total_exams + '</div><div class="lbl">Exams Taken</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_passed + '</div><div class="lbl">Passed</div></div>' +
        '<div class="stat-box"><div class="val">' + (data.average_score || 0) + '</div><div class="lbl">Avg Score</div></div>' +
        '<div class="stat-box"><div class="val">' + (data.overall_accuracy || 0) + '%</div><div class="lbl">Accuracy</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_correct + '</div><div class="lbl">Total Correct</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_wrong + '</div><div class="lbl">Total Wrong</div></div>' +
        '</div>' +

        '<div class="section-panel"><div class="section-panel-head">Daily Activity (Last 14 Days)</div>' +
        '<div class="section-panel-body"><div class="daily-bars perf-daily">' +
        (dailyBars || '<div class="no-data">No activity recorded yet.</div>') +
        '</div></div></div>' +

        '<div class="section-panel"><div class="section-panel-head">Exam History &amp; Analysis</div>' +
        '<div class="section-panel-body perf-attempts-list">' +
        (data.attempts.length ? attemptCards : '<div class="no-data">No exams attempted yet. Start a mock test from the home page.</div>') +
        '</div></div></div>';
}

function bindPerformanceToggles(container) {
    container.querySelectorAll('.perf-attempt-head').forEach(head => {
        head.addEventListener('click', () => {
            const id = head.dataset.toggle;
            const detail = document.getElementById(id);
            if (detail) detail.classList.toggle('open');
            head.classList.toggle('open');
        });
    });
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

async function loadPerformance(name, container) {
    container.innerHTML = '<div class="loading-state">Loading performance report...</div>';
    try {
        const resp = await fetch('/api/performance/' + encodeURIComponent(name));
        const data = await resp.json();
        if (!resp.ok) {
            container.innerHTML = '<div class="no-data perf-not-found">' +
                '<p>' + escapeHtml(data.error || 'No records found for this name.') + '</p>' +
                '<p class="hint">Use the exact name entered when starting the exam. Performance is saved only after submitting the full test.</p></div>';
            return;
        }
        container.innerHTML = renderPerformanceHTML(data);
        bindPerformanceToggles(container);
    } catch (err) {
        container.innerHTML = '<div class="no-data">Failed to load performance data. Check your connection.</div>';
    }
}
