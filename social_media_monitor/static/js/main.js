// Main JavaScript for Social Media Monitor

// API Base URL
const API_BASE = '/api';

// Utility Functions
const Utils = {
    // Escape HTML to prevent XSS
    escapeHtml: function(text) {
        if (!text) return '';
        const map = {
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#039;'
        };
        return text.replace(/[&<>"']/g, m => map[m]);
    },

    // Format date to relative time
    formatDate: function(dateString) {
        if (!dateString) return 'Unknown';
        const date = new Date(dateString);
        const now = new Date();
        const diff = (now - date) / 1000; // seconds

        if (diff < 60) return 'just now';
        if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
        if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
        if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;

        return date.toLocaleDateString();
    },

    // Format number with K/M suffixes
    formatNumber: function(num) {
        if (num >= 1000000) {
            return (num / 1000000).toFixed(1) + 'M';
        }
        if (num >= 1000) {
            return (num / 1000).toFixed(1) + 'K';
        }
        return num.toString();
    },

    // Get sentiment color class
    getSentimentColor: function(sentiment) {
        switch(sentiment) {
            case 'positive': return 'success';
            case 'negative': return 'danger';
            case 'neutral': return 'secondary';
            default: return 'light';
        }
    },

    // Show notification
    showNotification: function(message, type = 'info') {
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert alert-${type} alert-dismissible fade show position-fixed top-0 start-50 translate-middle-x mt-3`;
        alertDiv.style.zIndex = '9999';
        alertDiv.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        document.body.appendChild(alertDiv);

        setTimeout(() => {
            alertDiv.remove();
        }, 5000);
    },

    // Debounce function
    debounce: function(func, wait) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                clearTimeout(timeout);
                func(...args);
            };
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
        };
    }
};

// API Client
const API = {
    // Fetch with error handling
    fetch: async function(url, options = {}) {
        try {
            const response = await fetch(url, options);
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            return await response.json();
        } catch (error) {
            console.error('API Error:', error);
            Utils.showNotification('Failed to fetch data. Please try again.', 'danger');
            throw error;
        }
    },

    // Get posts
    getPosts: function(params = {}) {
        const queryString = new URLSearchParams(params).toString();
        return this.fetch(`${API_BASE}/posts?${queryString}`);
    },

    // Get post detail
    getPostDetail: function(postId, includeComments = true, includeAnalysis = true) {
        return this.fetch(`${API_BASE}/posts/${postId}?include_comments=${includeComments}&include_analysis=${includeAnalysis}`);
    },

    // Get statistics
    getStats: function(daysBack = 7) {
        return this.fetch(`${API_BASE}/stats?days_back=${daysBack}`);
    },

    // Get platforms
    getPlatforms: function() {
        return this.fetch(`${API_BASE}/platforms`);
    },

    // Get trending topics
    getTrending: function(platform = null, limit = 20) {
        let url = `${API_BASE}/trending?limit=${limit}`;
        if (platform) url += `&platform=${platform}`;
        return this.fetch(url);
    },

    // Get timeline data
    getTimeline: function(days = 7, platform = null) {
        let url = `${API_BASE}/timeline?days=${days}`;
        if (platform) url += `&platform=${platform}`;
        return this.fetch(url);
    },

    // Search posts
    search: function(query, limit = 20) {
        return this.fetch(`${API_BASE}/search?q=${encodeURIComponent(query)}&limit=${limit}`);
    },

    // Get keywords
    getKeywords: function(limit = 50, category = null) {
        let url = `${API_BASE}/keywords?limit=${limit}`;
        if (category) url += `&category=${category}`;
        return this.fetch(url);
    }
};

// Chart Manager
const ChartManager = {
    charts: {},

    // Create or update line chart
    createLineChart: function(canvasId, labels, data, label = 'Data') {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;

        if (this.charts[canvasId]) {
            this.charts[canvasId].destroy();
        }

        this.charts[canvasId] = new Chart(ctx.getContext('2d'), {
            type: 'line',
            data: {
                labels: labels,
                datasets: [{
                    label: label,
                    data: data,
                    borderColor: 'rgb(75, 192, 192)',
                    backgroundColor: 'rgba(75, 192, 192, 0.2)',
                    tension: 0.1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true
                    }
                }
            }
        });
    },

    // Create or update bar chart
    createBarChart: function(canvasId, labels, datasets) {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;

        if (this.charts[canvasId]) {
            this.charts[canvasId].destroy();
        }

        this.charts[canvasId] = new Chart(ctx.getContext('2d'), {
            type: 'bar',
            data: {
                labels: labels,
                datasets: datasets
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true
                    }
                }
            }
        });
    },

    // Create or update pie chart
    createPieChart: function(canvasId, labels, data, colors) {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;

        if (this.charts[canvasId]) {
            this.charts[canvasId].destroy();
        }

        this.charts[canvasId] = new Chart(ctx.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: labels,
                datasets: [{
                    data: data,
                    backgroundColor: colors,
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom'
                    }
                }
            }
        });
    }
};

// Post Manager
const PostManager = {
    // Render post card
    renderPostCard: function(post) {
        return `
            <div class="post-item border-bottom pb-3 mb-3 fade-in">
                <div class="d-flex justify-content-between align-items-start">
                    <div class="flex-grow-1">
                        <h5 class="mb-1">
                            <a href="#" onclick="PostManager.showPostDetail(${post.id}); return false;" class="text-decoration-none">
                                ${Utils.escapeHtml(post.title)}
                            </a>
                        </h5>
                        <div class="text-muted small">
                            <span class="badge bg-primary">${post.platform}</span>
                            ${post.author ? `<span><i class="fas fa-user"></i> ${Utils.escapeHtml(post.author)}</span>` : ''}
                            <span><i class="fas fa-clock"></i> ${Utils.formatDate(post.posted_at)}</span>
                            <span><i class="fas fa-comments"></i> ${post.comment_count}</span>
                            ${post.sentiment_label ? `<span class="badge bg-${Utils.getSentimentColor(post.sentiment_label)}">${post.sentiment_label}</span>` : ''}
                        </div>
                    </div>
                    <div class="ms-3">
                        <a href="${post.url}" target="_blank" class="btn btn-sm btn-outline-primary" title="View Original">
                            <i class="fas fa-external-link-alt"></i>
                        </a>
                    </div>
                </div>
            </div>
        `;
    },

    // Show post detail modal
    showPostDetail: async function(postId) {
        const modalElement = document.getElementById('postModal');
        if (!modalElement) {
            console.error('Post modal not found');
            return;
        }

        const modal = new bootstrap.Modal(modalElement);
        modal.show();

        try {
            const post = await API.getPostDetail(postId);
            
            document.getElementById('postModalTitle').textContent = post.title;
            document.getElementById('postModalBody').innerHTML = this.renderPostDetail(post);
        } catch (error) {
            document.getElementById('postModalBody').innerHTML = `
                <div class="alert alert-danger">
                    Failed to load post details. Please try again.
                </div>
            `;
        }
    },

    // Render post detail
    renderPostDetail: function(post) {
        return `
            <div class="mb-3">
                <span class="badge bg-primary">${post.platform}</span>
                ${post.author ? `<span class="text-muted">by ${Utils.escapeHtml(post.author)}</span>` : ''}
                <span class="text-muted ms-2">${Utils.formatDate(post.posted_at)}</span>
            </div>
            
            ${post.content ? `
                <div class="card mb-3">
                    <div class="card-body">
                        <p>${Utils.escapeHtml(post.content).replace(/\n/g, '<br>')}</p>
                    </div>
                </div>
            ` : ''}
            
            <div class="row mb-3">
                <div class="col">
                    <strong>Comments:</strong> ${post.comment_count}
                </div>
                <div class="col">
                    <strong>Sentiment:</strong> 
                    <span class="badge bg-${Utils.getSentimentColor(post.sentiment_label)}">${post.sentiment_label || 'N/A'}</span>
                </div>
            </div>
            
            ${post.analysis_results && post.analysis_results.ai_summary ? `
                <div class="card mb-3">
                    <div class="card-header bg-info text-white">
                        <h6 class="mb-0"><i class="fas fa-brain"></i> AI Analysis</h6>
                    </div>
                    <div class="card-body">
                        <p><strong>Summary:</strong> ${post.analysis_results.ai_summary.summary}</p>
                        
                        ${post.analysis_results.ai_summary.technical_issues && post.analysis_results.ai_summary.technical_issues.length > 0 ? `
                            <div class="mb-2">
                                <strong>Technical Issues:</strong>
                                <ul class="mb-0">
                                    ${post.analysis_results.ai_summary.technical_issues.map(issue => `<li>${Utils.escapeHtml(issue)}</li>`).join('')}
                                </ul>
                            </div>
                        ` : ''}
                        
                        ${post.analysis_results.ai_summary.microchip_products && post.analysis_results.ai_summary.microchip_products.length > 0 ? `
                            <div class="mb-2">
                                <strong>Products Mentioned:</strong>
                                ${post.analysis_results.ai_summary.microchip_products.map(product => `<span class="badge bg-secondary me-1">${Utils.escapeHtml(product)}</span>`).join('')}
                            </div>
                        ` : ''}
                        
                        <div class="row mt-2">
                            <div class="col">
                                <small><strong>Problem Type:</strong> ${post.analysis_results.ai_summary.problem_type || 'N/A'}</small>
                            </div>
                            <div class="col">
                                <small><strong>Urgency:</strong> <span class="badge bg-${post.analysis_results.ai_summary.urgency === 'high' ? 'danger' : post.analysis_results.ai_summary.urgency === 'medium' ? 'warning' : 'success'}">${post.analysis_results.ai_summary.urgency || 'N/A'}</span></small>
                            </div>
                            <div class="col">
                                <small><strong>Solved:</strong> ${post.analysis_results.ai_summary.solved || 'Unknown'}</small>
                            </div>
                        </div>
                    </div>
                </div>
            ` : ''}
            
            ${post.keywords && post.keywords.length > 0 ? `
                <div class="mb-3">
                    <strong>Keywords:</strong>
                    ${post.keywords.map(kw => `<span class="badge bg-secondary me-1">${kw}</span>`).join('')}
                </div>
            ` : ''}
            
            ${post.comments && post.comments.length > 0 ? `
                <div class="card">
                    <div class="card-header">
                        <h6>Top Comments</h6>
                    </div>
                    <div class="card-body" style="max-height: 300px; overflow-y: auto;">
                        ${post.comments.map(comment => `
                            <div class="border-bottom pb-2 mb-2">
                                <div class="small text-muted">
                                    <strong>${Utils.escapeHtml(comment.author)}</strong>
                                    <span class="ms-2">${Utils.formatDate(comment.posted_at)}</span>
                                    <span class="ms-2"><i class="fas fa-arrow-up"></i> ${comment.score}</span>
                                </div>
                                <p class="mb-0 small">${Utils.escapeHtml(comment.content)}</p>
                            </div>
                        `).join('')}
                    </div>
                </div>
            ` : ''}
            
            <div class="mt-3">
                <a href="${post.url}" target="_blank" class="btn btn-primary">
                    <i class="fas fa-external-link-alt"></i> View Original
                </a>
            </div>
        `;
    }
};

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', function() {
    // Add smooth scrolling
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
            e.preventDefault();
            const target = document.querySelector(this.getAttribute('href'));
            if (target) {
                target.scrollIntoView({
                    behavior: 'smooth'
                });
            }
        });
    });

    // Initialize tooltips
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });

    // Add fade-in animation to cards
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('fade-in');
            }
        });
    });

    document.querySelectorAll('.card').forEach(card => {
        observer.observe(card);
    });
});

// Export for use in other scripts
window.Utils = Utils;
window.API = API;
window.ChartManager = ChartManager;
window.PostManager = PostManager;