(function () {
    const container = document.getElementById('resultContainer');
    const raw = sessionStorage.getItem('examResult');

    if (!raw) {
        container.innerHTML = '<div class="no-data"><p>No exam result found.</p>' +
            '<div class="result-actions"><a href="/" class="btn-primary">Home</a></div></div>';
        return;
    }

    container.innerHTML = renderResult(JSON.parse(raw));
    bindFilters();
})();

function renderResult(data) {
    const passClass = data.passed ? 'pass' : 'fail';

    const secItems = Object.entries(data.section_scores).map(([, sec]) =>
        '<div class="sec-item"><h4>' + sec.name + '</h4>' +
        '<div class="bar-track"><div class="bar-fill" style="width:' + sec.accuracy + '%"></div></div>' +
        'Score: ' + sec.score + '/' + sec.max_score + ' | Acc: ' + sec.accuracy + '% | ' +
        'C:' + sec.correct + ' W:' + sec.wrong + ' U:' + sec.unattempted + '</div>'
    ).join('');

    const weakList = data.weak_areas.length
        ? data.weak_areas.map(w => '<li class="weak"><span>' + w.topic + ' (' + w.section + ')</span><span>' + w.accuracy + '%</span></li>').join('')
        : '<li>No significant weak areas identified.</li>';

    const strongList = data.strong_areas.length
        ? data.strong_areas.map(s => '<li class="strong"><span>' + s.topic + ' (' + s.section + ')</span><span>' + s.accuracy + '%</span></li>').join('')
        : '<li>Attempt more papers to identify strengths.</li>';

    const focusList = data.focus_topics.length
        ? data.focus_topics.map(f => '<li class="focus"><span>' + f.topic + ' - ' + f.book + '</span><span>' + f.priority + '</span></li>').join('')
        : '<li>Balanced performance across sections.</li>';

    const answerCards = data.answers_detail.map(a =>
        '<div class="answer-item" data-status="' + a.status + '">' +
        '<div class="answer-item-head ' + a.status + '">' +
        '<span>Q' + a.id + ' - ' + a.section_name + (a.marked_review ? ' [Review]' : '') + '</span>' +
        '<span>' + (a.marks_obtained > 0 ? '+' : '') + a.marks_obtained + '</span></div>' +
        '<div class="answer-item-body">' +
        '<div>' + escapeHtml(a.question) + '</div>' +
        '<div style="margin-top:4px">Your: <strong>' + a.your_answer + '</strong> | Correct: <strong>' + a.correct_answer + '</strong></div>' +
        (a.explanation ? '<div class="expl-box">' + escapeHtml(a.explanation) + '</div>' : '') +
        (a.lucent_reference ? '<div class="lucent-tag">Study: ' + escapeHtml(a.lucent_reference) + '</div>' : '') +
        '</div></div>'
    ).join('');

    return '<div class="score-panel ' + passClass + '">' +
        '<div class="candidate">Candidate: ' + escapeHtml(data.candidate_name) + '</div>' +
        '<div class="paper">' + escapeHtml(data.paper_label) + '</div>' +
        '<div class="score-big">' + data.score + '<span> / ' + data.max_score + '</span></div>' +
        '<span class="result-badge ' + passClass + '">' + (data.passed ? 'PASSED (Cutoff 160)' : 'NOT PASSED (Cutoff 160)') + '</span>' +
        '<p style="margin-top:8px;font-size:11px;color:#555">' + data.pass_message + '</p></div>' +
        '<div class="stats-row">' +
        '<div class="stat-box"><div class="val">' + data.correct + '</div><div class="lbl">Correct</div></div>' +
        '<div class="stat-box"><div class="val">' + data.wrong + '</div><div class="lbl">Wrong</div></div>' +
        '<div class="stat-box"><div class="val">' + data.unattempted + '</div><div class="lbl">Unattempted</div></div>' +
        '<div class="stat-box"><div class="val">' + data.accuracy + '%</div><div class="lbl">Accuracy</div></div></div>' +
        '<div class="section-panel"><div class="section-panel-head">Section-wise Score</div>' +
        '<div class="section-panel-body"><div class="sec-grid">' + secItems + '</div></div></div>' +
        '<div class="section-panel"><div class="section-panel-head">Weak Areas</div>' +
        '<ul class="list-panel">' + weakList + '</ul></div>' +
        '<div class="section-panel"><div class="section-panel-head">Strong Areas</div>' +
        '<ul class="list-panel">' + strongList + '</ul></div>' +
        '<div class="section-panel"><div class="section-panel-head">Topics to Study (Lucent GK / Maths / English)</div>' +
        '<ul class="list-panel">' + focusList + '</ul></div>' +
        '<div class="section-panel"><div class="section-panel-head">Answer Key &amp; Explanations</div>' +
        '<div class="section-panel-body"><div class="answer-filter">' +
        '<button class="filter-btn active" data-filter="all">All (' + data.answers_detail.length + ')</button>' +
        '<button class="filter-btn" data-filter="correct">Correct (' + data.correct + ')</button>' +
        '<button class="filter-btn" data-filter="wrong">Wrong (' + data.wrong + ')</button>' +
        '<button class="filter-btn" data-filter="unattempted">Unattempted (' + data.unattempted + ')</button></div>' +
        '<div id="answerCards">' + answerCards + '</div></div></div>' +
        '<div class="result-actions">' +
        '<a href="/instructions?name=' + encodeURIComponent(data.candidate_name) +
        '&paper_id=' + encodeURIComponent(data.paper_id) + '" class="btn-primary">Re-attempt This Paper</a>' +
        '<a href="/" class="btn-outline">Attempt Another Paper</a>' +
        '<a href="/performance?name=' + encodeURIComponent(data.candidate_name) + '" class="btn-outline">Performance Report</a></div>';
}

function bindFilters() {
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const f = btn.dataset.filter;
            document.querySelectorAll('.answer-item').forEach(c => {
                c.style.display = (f === 'all' || c.dataset.status === f) ? '' : 'none';
            });
        });
    });
}

function escapeHtml(str) {
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
