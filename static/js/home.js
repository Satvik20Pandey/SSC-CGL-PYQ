/* Home page — paper selection & performance modal */

(function () {
    const available = ALL_PAPERS.filter(p => p.available);

    const yearSelect = document.getElementById('paperYear');
    const dateSelect = document.getElementById('paperDate');
    const shiftSelect = document.getElementById('paperShift');
    const paperIdInput = document.getElementById('paperId');
    const startBtn = document.getElementById('startBtn');
    const preview = document.getElementById('paperPreview');
    const previewText = document.getElementById('previewText');

    function getDatesForYear(year) {
        const dates = [...new Set(
            available.filter(p => p.year === year).map(p => p.date)
        )].sort().reverse();
        return dates;
    }

    function getShiftsForDate(year, date) {
        return available
            .filter(p => p.year === year && p.date === date)
            .sort((a, b) => a.shift - b.shift);
    }

    yearSelect.addEventListener('change', () => {
        const year = yearSelect.value;
        dateSelect.innerHTML = '<option value="">Select Date</option>';
        shiftSelect.innerHTML = '<option value="">Select Shift</option>';
        shiftSelect.disabled = true;
        paperIdInput.value = '';
        startBtn.disabled = true;
        preview.hidden = true;

        if (!year) {
            dateSelect.disabled = true;
            return;
        }

        const dates = getDatesForYear(year);
        dates.forEach(d => {
            const opt = document.createElement('option');
            opt.value = d;
            const label = d === 'unknown' ? 'Date N/A' : formatDate(d);
            opt.textContent = label;
            dateSelect.appendChild(opt);
        });
        dateSelect.disabled = false;
    });

    dateSelect.addEventListener('change', () => {
        const year = yearSelect.value;
        const date = dateSelect.value;
        shiftSelect.innerHTML = '<option value="">Select Shift</option>';
        paperIdInput.value = '';
        startBtn.disabled = true;
        preview.hidden = true;

        if (!date) {
            shiftSelect.disabled = true;
            return;
        }

        getShiftsForDate(year, date).forEach(p => {
            const opt = document.createElement('option');
            opt.value = p.id;
            opt.textContent = `Shift ${p.shift} (English)`;
            shiftSelect.appendChild(opt);
        });
        shiftSelect.disabled = false;
    });

    shiftSelect.addEventListener('change', () => {
        const id = shiftSelect.value;
        paperIdInput.value = id;
        if (id) {
            const paper = available.find(p => p.id === id);
            previewText.textContent = paper ? paper.label : id;
            preview.hidden = false;
            startBtn.disabled = false;
        } else {
            preview.hidden = true;
            startBtn.disabled = true;
        }
    });

    function formatDate(d) {
        if (d === 'unknown') return 'Unknown Date';
        const parts = d.split('-');
        if (parts.length === 3) {
            const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
            return `${parts[2]} ${months[parseInt(parts[1], 10) - 1]} ${parts[0]}`;
        }
        return d;
    }

    // Performance modal
    const modal = document.getElementById('perfModal');
    document.getElementById('openPerformance').addEventListener('click', () => {
        modal.hidden = false;
    });
    document.getElementById('closePerfModal').addEventListener('click', () => {
        modal.hidden = true;
    });
    modal.addEventListener('click', e => {
        if (e.target === modal) modal.hidden = true;
    });

    document.getElementById('loadPerfBtn').addEventListener('click', () => {
        const name = document.getElementById('perfNameInput').value.trim();
        if (name) loadPerformance(name, document.getElementById('perfResults'));
    });

    document.getElementById('perfNameInput').addEventListener('keydown', e => {
        if (e.key === 'Enter') document.getElementById('loadPerfBtn').click();
    });
})();

async function loadPerformance(name, container) {
    container.innerHTML = '<div class="loading-state">Loading...</div>';
    try {
        const resp = await fetch(`/api/performance/${encodeURIComponent(name)}`);
        const data = await resp.json();
        if (!resp.ok) {
            container.innerHTML = `<div class="no-data">${data.error || 'No records found.'}</div>`;
            return;
        }
        container.innerHTML = renderPerformanceHTML(data);
    } catch (err) {
        container.innerHTML = '<div class="no-data">Failed to load performance data.</div>';
    }
}

function renderPerformanceHTML(data) {
    const passRate = data.total_exams ? Math.round(data.total_passed / data.total_exams * 100) : 0;

    let dailyBars = '';
    const daily = [...data.daily_progress].reverse().slice(-14);
    const maxScore = Math.max(...daily.map(d => d.total_score), 1);
    daily.forEach(d => {
        const h = Math.max(3, (d.total_score / maxScore) * 70);
        dailyBars += '<div class="day-col"><div class="day-bar" style="height:' + h + 'px"></div><div class="day-lbl">' + d.date.slice(5) + '</div></div>';
    });

    let historyRows = data.attempts.map(a =>
        '<tr><td>' + escapeHtml(a.paper_label) + '</td><td><strong>' + a.score + '</strong>/' + a.max_score +
        '</td><td>' + a.correct + '/' + a.wrong + '/' + a.unattempted +
        '</td><td class="' + (a.passed ? 'status-pass' : 'status-fail') + '">' + (a.passed ? 'PASS' : 'FAIL') +
        '</td><td>' + new Date(a.attempted_at).toLocaleDateString() + '</td>' +
        '<td><a href="/instructions?name=' + encodeURIComponent(data.name) +
        '&paper_id=' + encodeURIComponent(a.paper_id) + '" class="btn-link">Re-attempt</a></td></tr>'
    ).join('');

    return '<div class="perf-head"><div><h2>' + escapeHtml(data.name) + '</h2>' +
        '<p style="font-size:11px;color:#555">Member since ' + new Date(data.member_since).toLocaleDateString() + '</p></div>' +
        '<span class="result-badge ' + (data.total_passed > 0 ? 'pass' : 'fail') + '">Cutoff: ' + data.cutoff + '</span></div>' +
        '<div class="stats-row">' +
        '<div class="stat-box"><div class="val">' + data.total_exams + '</div><div class="lbl">Exams</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_passed + '</div><div class="lbl">Passed</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_correct + '</div><div class="lbl">Correct</div></div>' +
        '<div class="stat-box"><div class="val">' + data.total_wrong + '</div><div class="lbl">Wrong</div></div></div>' +
        '<div class="section-panel"><div class="section-panel-head">Daily Progress (Last 14 Days)</div>' +
        '<div class="section-panel-body"><div class="daily-bars">' + (dailyBars || '<div class="no-data">No activity</div>') + '</div></div></div>' +
        '<div class="section-panel"><div class="section-panel-head">Exam History</div>' +
        '<div class="section-panel-body">' + (data.attempts.length ?
        '<table class="data-table"><thead><tr><th>Paper</th><th>Score</th><th>C/W/U</th><th>Result</th><th>Date</th><th></th></tr></thead><tbody>' +
        historyRows + '</tbody></table>' : '<div class="no-data">No exams attempted yet.</div>') + '</div></div>';
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}
