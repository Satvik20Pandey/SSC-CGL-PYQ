/* SSC CGL CBT Exam Engine — section-wise palette */

(function () {
    const TOTAL = EXAM_DATA.questions.length;
    const DURATION = (EXAM_DATA.duration_minutes || 60) * 60;
    const PARTS = ['A', 'B', 'C', 'D'];

    const SECTION_MAP = {};
    const SECTION_RANGES = {};
    EXAM_DATA.sections.forEach((s, i) => {
        SECTION_MAP[s.key] = s.name;
        SECTION_RANGES[s.key] = { start: s.start, end: s.end, part: 'PART-' + PARTS[i] };
    });

    let currentIndex = 0;
    let currentSectionKey = EXAM_DATA.sections[0].key;
    let timeLeft = DURATION;
    let timerInterval = null;
    let startTime = Date.now();
    let zoomLevel = 1;

    const state = {};
    EXAM_DATA.questions.forEach(q => {
        state[q.id] = { answer: null, visited: false, marked_review: false, saved: false };
    });

    const timerDisplay = document.getElementById('timerDisplay');
    const paletteGrid = document.getElementById('paletteGrid');
    const questionText = document.getElementById('questionText');
    const optionsContainer = document.getElementById('optionsContainer');
    const currentQNum = document.getElementById('currentQNum');
    const answeredCount = document.getElementById('answeredCount');
    const sectionTitle = document.getElementById('sectionTitle');
    const analysisTitle = document.getElementById('analysisTitle');
    const partAnswered = document.getElementById('partAnswered');
    const partNotAnswered = document.getElementById('partNotAnswered');

    document.getElementById('rollNo').textContent =
        String(Math.floor(Math.random() * 90000000000000) + 10000000000000);

    function init() {
        buildSectionPalette(currentSectionKey);
        renderQuestion(0);
        startTimer();
        bindEvents();
        state[EXAM_DATA.questions[0].id].visited = true;
        updateCounts();
    }

    function getSectionQuestions(sectionKey) {
        const range = SECTION_RANGES[sectionKey];
        return EXAM_DATA.questions.filter(q => q.id >= range.start && q.id <= range.end);
    }

    function buildSectionPalette(sectionKey) {
        currentSectionKey = sectionKey;
        const qs = getSectionQuestions(sectionKey);
        const range = SECTION_RANGES[sectionKey];

        paletteGrid.innerHTML = '';
        qs.forEach((q, localIdx) => {
            const globalIdx = EXAM_DATA.questions.findIndex(x => x.id === q.id);
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'palette-btn not-visited';
            btn.textContent = localIdx + 1;
            btn.title = 'Question ' + q.id;
            btn.dataset.index = globalIdx;
            btn.addEventListener('click', () => goToQuestion(globalIdx));
            paletteGrid.appendChild(btn);
        });

        sectionTitle.textContent = SECTION_MAP[sectionKey];
        analysisTitle.textContent = range.part + ' Analysis';
        highlightSectionTab(sectionKey);
        updateCounts();
    }

    function getStatus(qid) {
        const s = state[qid];
        if (!s.visited) return 'not-visited';
        if (s.marked_review && s.answer) return 'answered-marked';
        if (s.marked_review) return 'marked';
        if (s.answer) return 'answered';
        return 'not-answered';
    }

    function updateCounts() {
        let totalAnswered = 0;
        EXAM_DATA.questions.forEach(q => { if (state[q.id].answer) totalAnswered++; });
        answeredCount.textContent = totalAnswered;

        const qs = getSectionQuestions(currentSectionKey);
        let pAns = 0, pNot = 0;
        qs.forEach(q => {
            const s = state[q.id];
            if (s.answer) pAns++;
            else if (s.visited) pNot++;
            else pNot++;
        });
        partAnswered.textContent = pAns;
        partNotAnswered.textContent = qs.length - pAns;

        const buttons = paletteGrid.querySelectorAll('.palette-btn');
        qs.forEach((q, i) => {
            const globalIdx = EXAM_DATA.questions.findIndex(x => x.id === q.id);
            const status = getStatus(q.id);
            buttons[i].className = 'palette-btn ' + status + (globalIdx === currentIndex ? ' current' : '');
        });
    }

    function renderQuestion(index) {
        currentIndex = index;
        const q = EXAM_DATA.questions[index];
        const s = state[q.id];
        s.visited = true;

        if (q.section !== currentSectionKey) {
            buildSectionPalette(q.section);
        }

        const range = SECTION_RANGES[q.section];
        currentQNum.textContent = q.id - range.start + 1;

        if (q.text_html) {
            questionText.innerHTML = q.text_html;
        } else {
            questionText.innerHTML = formatQuestionHtml(q.text);
        }

        if (q.question_image) {
            const qImg = document.createElement('img');
            qImg.className = 'question-figure';
            qImg.src = '/static/' + q.question_image;
            qImg.alt = 'Question figure';
            questionText.appendChild(document.createElement('br'));
            questionText.appendChild(qImg);
        }

        optionsContainer.innerHTML = '';

        ['a', 'b', 'c', 'd'].forEach(letter => {
            if (!q.options[letter]) return;
            const label = document.createElement('label');
            label.className = 'option-row' + (s.answer === letter ? ' selected' : '');
            const optVal = q.options[letter];
            const optImgMap = q.option_images || {};
            const isImgPath = optVal.startsWith('img/papers/') || optVal.startsWith('/static/');
            const isPlaceholder = /\[Image\/Figure option/i.test(optVal);
            const optImgPath = optImgMap[letter] || (isImgPath ? optVal : '');

            let content = '<input type="radio" name="opt" value="' + letter + '"' +
                (s.answer === letter ? ' checked' : '') + '> ';
            if (optImgPath || isPlaceholder) {
                const src = optImgPath
                    ? (optImgPath.startsWith('/') ? optImgPath : '/static/' + optImgPath)
                    : '';
                if (src) {
                    content += '<img class="option-figure" src="' + src + '" alt="Option ' + letter.toUpperCase() + '">';
                } else {
                    content += '<span class="opt-missing">[Figure loading — check paper]</span>';
                }
            } else {
                content += '<span>' + escapeHtml(optVal) + '</span>';
            }
            label.innerHTML = content;
            label.querySelector('input').addEventListener('change', () => selectOption(letter));
            optionsContainer.appendChild(label);
        });

        updateCounts();
        highlightSectionTab(q.section);
    }

    function highlightSectionTab(sectionKey) {
        document.querySelectorAll('.part-tab').forEach(tab => {
            tab.classList.toggle('active', tab.dataset.section === sectionKey);
        });
    }

    function selectOption(letter) {
        state[EXAM_DATA.questions[currentIndex].id].answer = letter;
        optionsContainer.querySelectorAll('.option-row').forEach(el => {
            el.classList.toggle('selected', el.querySelector('input').value === letter);
        });
        updateCounts();
    }

    function goToQuestion(index) {
        if (index >= 0 && index < TOTAL) renderQuestion(index);
    }

    function saveAndNext(markReview) {
        const q = EXAM_DATA.questions[currentIndex];
        state[q.id].saved = true;
        state[q.id].marked_review = markReview;
        if (currentIndex < TOTAL - 1) renderQuestion(currentIndex + 1);
        else updateCounts();
    }

    function clearResponse() {
        const q = EXAM_DATA.questions[currentIndex];
        state[q.id].answer = null;
        optionsContainer.querySelectorAll('input[type=radio]').forEach(r => { r.checked = false; });
        optionsContainer.querySelectorAll('.option-row').forEach(el => el.classList.remove('selected'));
        updateCounts();
    }

    function bindEvents() {
        document.getElementById('saveNextBtn').addEventListener('click', () => saveAndNext(false));
        document.getElementById('markReviewBtn').addEventListener('click', () => saveAndNext(true));
        document.getElementById('clearResponseBtn').addEventListener('click', clearResponse);
        document.getElementById('backBtn').addEventListener('click', () => {
            if (currentIndex > 0) renderQuestion(currentIndex - 1);
        });

        document.querySelectorAll('.part-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                const start = parseInt(tab.dataset.start, 10);
                const idx = EXAM_DATA.questions.findIndex(q => q.id === start);
                if (idx >= 0) renderQuestion(idx);
            });
        });

        document.getElementById('submitExamBtn').addEventListener('click', showSubmitModal);
        document.getElementById('cancelSubmit').addEventListener('click', () => {
            document.getElementById('submitModal').hidden = true;
        });
        document.getElementById('confirmSubmit').addEventListener('click', submitExam);

        document.getElementById('symbolsLink').addEventListener('click', e => {
            e.preventDefault();
            document.getElementById('symbolsModal').hidden = false;
        });
        document.getElementById('closeSymbols').addEventListener('click', () => {
            document.getElementById('symbolsModal').hidden = true;
        });

        document.getElementById('zoomIn').addEventListener('click', () => setZoom(zoomLevel + 0.05));
        document.getElementById('zoomOut').addEventListener('click', () => setZoom(zoomLevel - 0.05));

        window.addEventListener('beforeunload', e => { e.preventDefault(); e.returnValue = ''; });
    }

    function setZoom(level) {
        zoomLevel = Math.max(0.75, Math.min(1.15, level));
        document.getElementById('examShell').style.transform = 'scale(' + zoomLevel + ')';
        document.getElementById('examShell').style.width = (100 / zoomLevel) + '%';
        document.getElementById('examShell').style.height = (100 / zoomLevel) + 'vh';
    }

    function showSubmitModal() {
        let answered = 0, marked = 0, unvisited = 0;
        EXAM_DATA.questions.forEach(q => {
            const s = state[q.id];
            if (s.answer) answered++;
            if (s.marked_review) marked++;
            if (!s.visited) unvisited++;
        });
        document.getElementById('submitSummary').innerHTML =
            '<p>Total Questions: ' + TOTAL + '</p>' +
            '<p>Answered: ' + answered + '</p>' +
            '<p>Marked for Review: ' + marked + '</p>' +
            '<p>Not Visited: ' + unvisited + '</p>' +
            '<p style="color:#c00;margin-top:8px;">Confirm submission?</p>';
        document.getElementById('submitModal').hidden = false;
    }

    async function submitExam() {
        clearInterval(timerInterval);
        const responses = {};
        EXAM_DATA.questions.forEach(q => {
            responses[q.id] = {
                answer: state[q.id].answer,
                marked_review: state[q.id].marked_review,
            };
        });
        try {
            const resp = await fetch('/api/submit', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    name: CANDIDATE_NAME,
                    paper_id: EXAM_DATA.id,
                    responses,
                    time_taken_seconds: Math.round((Date.now() - startTime) / 1000),
                }),
            });
            sessionStorage.setItem('examResult', JSON.stringify(await resp.json()));
            window.location.href = '/result';
        } catch (err) {
            alert('Submission failed. Please try again.');
        }
    }

    function startTimer() {
        updateTimerDisplay();
        timerInterval = setInterval(() => {
            timeLeft--;
            updateTimerDisplay();
            if (timeLeft <= 0) {
                clearInterval(timerInterval);
                document.getElementById('timeUpModal').hidden = false;
                setTimeout(submitExam, 2000);
            }
        }, 1000);
    }

    function updateTimerDisplay() {
        const m = Math.floor(timeLeft / 60);
        const s = timeLeft % 60;
        timerDisplay.textContent =
            String(m).padStart(2, '0') + ' : ' + String(s).padStart(2, '0');
    }

    function escapeHtml(str) {
        return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function formatQuestionHtml(text) {
        if (!text) return '';
        let t = escapeHtml(text);
        t = t.replace(/\n\n/g, '<br><br>').replace(/\n/g, '<br>');
        t = t.replace(/&lt;strong&gt;/g, '<strong>').replace(/&lt;\/strong&gt;/g, '</strong>');
        return t;
    }

    init();
})();
