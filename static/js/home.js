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

// loadPerformance + renderPerformanceHTML from performance-render.js
