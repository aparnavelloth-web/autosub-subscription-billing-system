/**
 * Admin Dashboard Metrics Service for AutoSub Frontend.
 * Communicates with protected backend endpoints:
 * - GET /api/v1/dashboard/summary
 * - GET /api/v1/dashboard/revenue-by-plan
 * - GET /api/v1/dashboard/subscription-metrics
 */

function getAuthHeaders() {
  const token = localStorage.getItem('autosub_access_token');
  const headers = { 'Content-Type': 'application/json' };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

async function handleResponse(res, fallbackMessage) {
  if (res.status === 401 || res.status === 403) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Authentication required or session expired. Please sign in again.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `${fallbackMessage} (HTTP ${res.status})`);
  }
  return data;
}

export const dashboardService = {
  /**
   * Fetches top-level summary KPIs, selected currency MRR/ARR, and recent AuditLog activity.
   */
  async getSummary({ currency = 'INR', activityLimit = 10 } = {}) {
    const params = new URLSearchParams();
    params.set('currency', (currency || 'INR').toUpperCase());
    params.set('activity_limit', String(activityLimit));

    const res = await fetch(`/api/v1/dashboard/summary?${params.toString()}`, {
      headers: getAuthHeaders(),
    });
    return handleResponse(res, 'Failed to load dashboard summary');
  },

  /**
   * Fetches GST-exclusive recurring revenue grouped by plan for the selected currency.
   */
  async getRevenueByPlan({ currency = 'INR' } = {}) {
    const params = new URLSearchParams();
    params.set('currency', (currency || 'INR').toUpperCase());

    const res = await fetch(`/api/v1/dashboard/revenue-by-plan?${params.toString()}`, {
      headers: getAuthHeaders(),
    });
    return handleResponse(res, 'Failed to load revenue by plan');
  },

  /**
   * Fetches subscription counts across all 4 statuses, churn rate, and trial conversion rate.
   */
  async getSubscriptionMetrics() {
    const res = await fetch('/api/v1/dashboard/subscription-metrics', {
      headers: getAuthHeaders(),
    });
    return handleResponse(res, 'Failed to load subscription metrics');
  },
};
