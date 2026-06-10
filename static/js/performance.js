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
