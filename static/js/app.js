// ===== Vision ID - Main JavaScript =====

// Update clock every second
function updateClock() {
    const el = document.getElementById('currentTime');
    if (el) {
        const now = new Date();
        el.textContent = now.toLocaleTimeString('en-US', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
        });
    }
}
setInterval(updateClock, 1000);
updateClock();
