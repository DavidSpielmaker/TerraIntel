// TerraIntel Web Dashboard JavaScript

// Daemon status checker
async function updateDaemonStatus() {
    try {
        const response = await fetch('/api/daemon/status');
        const status = await response.json();

        const statusElement = document.getElementById('daemon-status');

        if (status.running) {
            statusElement.innerHTML = '<i class="bi bi-circle-fill"></i> Daemon Running';
            statusElement.className = 'badge bg-success me-2 daemon-running';
        } else {
            statusElement.innerHTML = '<i class="bi bi-circle-fill"></i> Daemon Stopped';
            statusElement.className = 'badge bg-danger me-2 daemon-stopped';
        }
    } catch (error) {
        console.error('Error checking daemon status:', error);
        const statusElement = document.getElementById('daemon-status');
        statusElement.innerHTML = '<i class="bi bi-circle-fill"></i> Status Unknown';
        statusElement.className = 'badge bg-secondary me-2';
    }
}

// Update daemon status on page load and every 10 seconds
document.addEventListener('DOMContentLoaded', () => {
    updateDaemonStatus();
    setInterval(updateDaemonStatus, 10000);
});

// Utility function to format dates
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString() + ' ' + date.toLocaleTimeString();
}

// Utility function to format relative time
function formatRelativeTime(dateString) {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now - date;
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins} minute${diffMins > 1 ? 's' : ''} ago`;
    if (diffHours < 24) return `${diffHours} hour${diffHours > 1 ? 's' : ''} ago`;
    return `${diffDays} day${diffDays > 1 ? 's' : ''} ago`;
}

// Show toast notification
function showToast(message, type = 'info') {
    const toastContainer = document.getElementById('toast-container') || createToastContainer();

    const toastEl = document.createElement('div');
    toastEl.className = `toast align-items-center text-white bg-${type} border-0`;
    toastEl.setAttribute('role', 'alert');
    toastEl.innerHTML = `
        <div class="d-flex">
            <div class="toast-body">${message}</div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;

    toastContainer.appendChild(toastEl);

    const toast = new bootstrap.Toast(toastEl, { autohide: true, delay: 3000 });
    toast.show();

    toastEl.addEventListener('hidden.bs.toast', () => {
        toastEl.remove();
    });
}

function createToastContainer() {
    const container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container position-fixed top-0 end-0 p-3';
    container.style.zIndex = '9999';
    document.body.appendChild(container);
    return container;
}

// Export utilities for global use
window.TerraIntel = {
    formatDate,
    formatRelativeTime,
    showToast,
    updateDaemonStatus
};
