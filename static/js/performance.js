document.getElementById('loadPerfBtn').addEventListener('click', () => {
    const name = document.getElementById('perfNameInput').value.trim();
    if (name) loadPerformance(name, document.getElementById('perfResults'));
});

document.getElementById('perfNameInput').addEventListener('keydown', e => {
    if (e.key === 'Enter') document.getElementById('loadPerfBtn').click();
});

const params = new URLSearchParams(window.location.search);
if (params.get('name')) {
    document.getElementById('perfNameInput').value = params.get('name');
    document.getElementById('loadPerfBtn').click();
}

async function loadPerformance(name, container) {
    container.innerHTML = '<div class="loading-state">Loading...</div>';
    try {
        const resp = await fetch('/api/performance/' + encodeURIComponent(name));
        const data = await resp.json();
        if (!resp.ok) {
            container.innerHTML = '<div class="no-data">' + (data.error || 'No records found.') + '</div>';
            return;
        }
        container.innerHTML = renderPerformanceHTML(data);
    } catch (err) {
        container.innerHTML = '<div class="no-data">Failed to load data.</div>';
    }
}

function renderPerformanceHTML(data) {
    let dailyBars = '';
    const daily = [...data.daily_progress].reverse().slice(-14);
    const maxScore = Math.max(...daily.map(d => d.total_score), 1);
    daily.forEach(d => {
        const h = Math.max(3, (d.total_score / maxScore) * 70);
        dailyBars += '<div class="day-col"><div class="day-bar" style="height:' + h + 'px"></div><div class="day-lbl">' + d.date.slice(5) + '</div></div>';
    });

    let historyRows = data.attempts.map(a =>
        '<tr><td>' + esc(a.paper_label) + '</td><td><strong>' + a.score + '</strong>/' + a.max_score +
        '</td><td>' + a.correct + '/' + a.wrong + '/' + a.unattempted +
        '</td><td class="' + (a.passed ? 'status-pass' : 'status-fail') + '">' + (a.passed ? 'PASS' : 'FAIL') +
        '</td><td>' + new Date(a.attempted_at).toLocaleDateString() + '</td>' +
        '<td><a href="/instructions?name=' + encodeURIComponent(data.name) +
        '&paper_id=' + encodeURIComponent(a.paper_id) + '" class="btn-link">Re-attempt</a></td></tr>'
    ).join('');

    return '<div class="perf-head"><div><h2>' + esc(data.name) + '</h2>' +
        '<p style="font-size:11px;color:#555">Member since ' + new Date(data.member_since).toLocaleDateString() + '</p></div>' +
        '<span class="result-badge ' + (data.total_passed > 0 ? 'pass' : 'fail') + '">Cutoff: ' + data.cutoff + '</span></div>' +
        '<div class="stats-row">' +
        '<div class="stat-box"><div class="val">' + data.total_exams + '</div><div class="lbl">Exams</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_passed + '</div><div class="lbl">Passed</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_correct + '</div><div class="lbl">Correct</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_wrong + '</div><div class="lbl">Wrong</div></div></div>' +
        '<div class="section-panel"><div class="section-panel-head">Daily Progress</div>' +
        '<div class="section-panel-body"><div class="daily-bars">' + (dailyBars || '<div class="no-data">No activity</div>') + '</div></div></div>' +
        '<div class="section-panel"><div class="section-panel-head">Exam History</div>' +
        '<div class="section-panel-body">' + (data.attempts.length ?
        '<table class="data-table"><thead><tr><th>Paper</th><th>Score</th><th>C/W/U</th><th>Result</th><th>Date</th><th></th></tr></thead><tbody>' +
        historyRows + '</tbody></table>' : '<div class="no-data">No exams attempted yet.</div>') + '</div></div>';
}

function esc(s) {
    return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}
