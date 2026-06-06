/**
 * Dashboard JavaScript for Discord Ticket Management System
 * Handles real-time updates, API interactions, and UI enhancements
 */

// Global variables
let socket = null;
let isConnected = false;
let reconnectAttempts = 0;
const maxReconnectAttempts = 5;

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    initializeEventListeners();
    if (typeof initializeRealTimeUpdates === 'function') {
        initializeRealTimeUpdates();
    }
    initializeTooltips();
    initializeAutoRefresh();
});

/**
 * Initialize real-time updates using Socket.IO
 */
function initializeRealTimeUpdates() {
    try {
        socket = io();
        
        socket.on('connect', function() {
            console.log('Connected to server');
            isConnected = true;
            reconnectAttempts = 0;
            updateConnectionStatus(true);
            
            // Request initial stats
            socket.emit('request_stats');
        });
        
        socket.on('disconnect', function() {
            console.log('Disconnected from server');
            isConnected = false;
            updateConnectionStatus(false);
        });
        
        socket.on('connect_error', function(error) {
            console.error('Connection error:', error);
            isConnected = false;
            updateConnectionStatus(false);
            handleReconnection();
        });
        
        socket.on('stats_update', function(stats) {
            updateDashboardStats(stats);
        });
        
        socket.on('connected', function(data) {
            console.log('Server message:', data.message);
        });
        
    } catch (error) {
        console.error('Error initializing real-time updates:', error);
        fallbackToPolling();
    }
}

/**
 * Handle reconnection attempts
 */
function handleReconnection() {
    if (reconnectAttempts < maxReconnectAttempts) {
        reconnectAttempts++;
        const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 30000);
        
        setTimeout(function() {
            console.log(`Reconnection attempt ${reconnectAttempts}/${maxReconnectAttempts}`);
            if (socket) {
                socket.connect();
            }
        }, delay);
    } else {
        console.log('Max reconnection attempts reached, falling back to polling');
        fallbackToPolling();
    }
}

/**
 * Fallback to polling when WebSocket fails
 */
function fallbackToPolling() {
    console.log('Using polling for updates');
    setInterval(function() {
        refreshDashboardStats();
    }, 30000); // Poll every 30 seconds
}

/**
 * Update connection status indicator
 */
function updateConnectionStatus(connected) {
    const statusElement = document.getElementById('connection-status');
    if (statusElement) {
        if (connected) {
            statusElement.className = 'badge bg-success';
            statusElement.innerHTML = '<i class="fas fa-circle"></i> Connected';
        } else {
            statusElement.className = 'badge bg-danger';
            statusElement.innerHTML = '<i class="fas fa-circle"></i> Disconnected';
        }
    }
}

/**
 * Update dashboard statistics
 */
function updateDashboardStats(stats) {
    const elements = {
        'total-tickets': stats.total,
        'open-tickets': stats.open,
        'closed-tickets': stats.closed,
        'claimed-tickets': stats.claimed
    };
    
    Object.entries(elements).forEach(([id, value]) => {
        const element = document.getElementById(id);
        if (element) {
            // Add animation class
            element.classList.add('updating');
            
            setTimeout(() => {
                element.textContent = value;
                element.classList.remove('updating');
            }, 200);
        }
    });
}

/**
 * Refresh dashboard stats via API
 */
async function refreshDashboardStats() {
    try {
        const response = await fetch('/api/stats');
        if (response.ok) {
            const stats = await response.json();
            updateDashboardStats(stats);
        } else {
            console.error('Failed to fetch stats:', response.statusText);
        }
    } catch (error) {
        console.error('Error fetching stats:', error);
    }
}

/**
 * Initialize event listeners
 */
function initializeEventListeners() {
    // Add click handlers for dynamic elements
    document.addEventListener('click', function(event) {
        // Handle refresh button clicks
        if (event.target.matches('[data-action="refresh"]') || 
            event.target.closest('[data-action="refresh"]')) {
            event.preventDefault();
            handleRefreshAction(event.target);
        }
        
        // Handle ticket status updates
        if (event.target.matches('[data-action="update-status"]') || 
            event.target.closest('[data-action="update-status"]')) {
            event.preventDefault();
            handleStatusUpdate(event.target);
        }
    });
    
    // Handle form submissions
    document.addEventListener('submit', function(event) {
        if (event.target.matches('.ticket-form')) {
            handleTicketFormSubmission(event);
        }
    });
    
    // Handle keyboard shortcuts
    document.addEventListener('keydown', function(event) {
        // Ctrl/Cmd + R for refresh
        if ((event.ctrlKey || event.metaKey) && event.key === 'r' && event.target.tagName !== 'INPUT') {
            event.preventDefault();
            refreshDashboardStats();
        }
    });
}

/**
 * Handle refresh action
 */
function handleRefreshAction(element) {
    const button = element.closest('button') || element;
    const originalContent = button.innerHTML;
    
    // Show loading state
    button.disabled = true;
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Refreshing...';
    
    // Refresh stats
    refreshDashboardStats().finally(() => {
        setTimeout(() => {
            button.disabled = false;
            button.innerHTML = originalContent;
        }, 1000);
    });
}

/**
 * Handle status update
 */
async function handleStatusUpdate(element) {
    const ticketId = element.dataset.ticketId;
    const newStatus = element.dataset.newStatus;
    
    if (!ticketId || !newStatus) {
        console.error('Missing ticket ID or status');
        return;
    }
    
    try {
        const response = await fetch(`/api/ticket/${ticketId}/status`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ status: newStatus })
        });
        
        if (response.ok) {
            showNotification('Status updated successfully', 'success');
            // Refresh the page or update UI
            setTimeout(() => {
                location.reload();
            }, 1000);
        } else {
            const error = await response.json();
            showNotification(error.message || 'Failed to update status', 'error');
        }
    } catch (error) {
        console.error('Error updating status:', error);
        showNotification('Failed to update status', 'error');
    }
}

/**
 * Handle ticket form submission
 */
function handleTicketFormSubmission(event) {
    event.preventDefault();
    const form = event.target;
    const formData = new FormData(form);
    const submitButton = form.querySelector('button[type="submit"]');
    
    // Show loading state
    if (submitButton) {
        submitButton.disabled = true;
        submitButton.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Processing...';
    }
    
    // Process form data
    const data = {};
    for (let [key, value] of formData.entries()) {
        data[key] = value;
    }
    
    // Submit form data (this would depend on the specific form)
    console.log('Form data:', data);
    
    // Reset button state
    setTimeout(() => {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.innerHTML = 'Submit';
        }
    }, 2000);
}

/**
 * Show notification to user
 */
function showNotification(message, type = 'info') {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `alert alert-${type === 'error' ? 'danger' : type} alert-dismissible fade show position-fixed`;
    notification.style.cssText = 'top: 20px; right: 20px; z-index: 9999; max-width: 300px;';
    
    notification.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    // Add to page
    document.body.appendChild(notification);
    
    // Auto-remove after 5 seconds
    setTimeout(() => {
        if (notification.parentNode) {
            notification.remove();
        }
    }, 5000);
}

/**
 * Initialize tooltips
 */
function initializeTooltips() {
    // Initialize Bootstrap tooltips if available
    if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });
    }
}

/**
 * Initialize auto-refresh functionality
 */
function initializeAutoRefresh() {
    // Auto-refresh every 5 minutes if not using WebSocket
    if (!socket || !isConnected) {
        setInterval(() => {
            if (document.visibilityState === 'visible') {
                refreshDashboardStats();
            }
        }, 5 * 60 * 1000); // 5 minutes
    }
    
    // Refresh when page becomes visible
    document.addEventListener('visibilitychange', function() {
        if (document.visibilityState === 'visible') {
            refreshDashboardStats();
        }
    });
}

/**
 * Format timestamp for display
 */
function formatTimestamp(timestamp) {
    const date = new Date(timestamp);
    const now = new Date();
    const diff = now - date;
    
    // Less than 1 minute
    if (diff < 60000) {
        return 'Just now';
    }
    
    // Less than 1 hour
    if (diff < 3600000) {
        const minutes = Math.floor(diff / 60000);
        return `${minutes} minute${minutes !== 1 ? 's' : ''} ago`;
    }
    
    // Less than 1 day
    if (diff < 86400000) {
        const hours = Math.floor(diff / 3600000);
        return `${hours} hour${hours !== 1 ? 's' : ''} ago`;
    }
    
    // More than 1 day
    return date.toLocaleDateString() + ' ' + date.toLocaleTimeString();
}

/**
 * Copy text to clipboard
 */
async function copyToClipboard(text) {
    try {
        await navigator.clipboard.writeText(text);
        showNotification('Copied to clipboard', 'success');
    } catch (error) {
        console.error('Failed to copy to clipboard:', error);
        showNotification('Failed to copy to clipboard', 'error');
    }
}

/**
 * Download data as JSON
 */
function downloadJSON(data, filename) {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

/**
 * Export utility functions for global use
 */
window.TicketDashboard = {
    refreshStats: refreshDashboardStats,
    showNotification: showNotification,
    copyToClipboard: copyToClipboard,
    downloadJSON: downloadJSON,
    formatTimestamp: formatTimestamp
};

// Add CSS animations
const style = document.createElement('style');
style.textContent = `
    .updating {
        animation: pulse 0.5s ease-in-out;
    }
    
    @keyframes pulse {
        0% { transform: scale(1); }
        50% { transform: scale(1.05); }
        100% { transform: scale(1); }
    }
    
    .fade-in {
        animation: fadeIn 0.3s ease-in-out;
    }
    
    @keyframes fadeIn {
        from { opacity: 0; }
        to { opacity: 1; }
    }
    
    .slide-down {
        animation: slideDown 0.3s ease-in-out;
    }
    
    @keyframes slideDown {
        from { transform: translateY(-10px); opacity: 0; }
        to { transform: translateY(0); opacity: 1; }
    }
`;
document.head.appendChild(style);

console.log('Dashboard JavaScript loaded successfully');
