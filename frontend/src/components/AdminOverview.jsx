import React, { useState, useEffect, useCallback } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { dashboardService } from '../services/dashboard';

const CURRENCY_SYMBOLS = {
  INR: '₹',
  USD: '$',
  EUR: '€',
  GBP: '£',
  CAD: 'CA$',
  AUD: 'AU$',
};

const STATUS_CHART_COLORS = {
  Active: '#10b981',
  Trial: '#3b82f6',
  'Past Due': '#f59e0b',
  Cancelled: '#ef4444',
};

function getCurrencySymbol(currencyCode) {
  const code = (currencyCode || 'INR').toUpperCase();
  return CURRENCY_SYMBOLS[code] || `${code} `;
}

function formatMoney(amount, currencyCode) {
  const num = Number(amount ?? 0);
  const symbol = getCurrencySymbol(currencyCode);
  return `${symbol}${num.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function formatPercent(value) {
  const num = Number(value ?? 0);
  return `${num.toFixed(2)}%`;
}

export default function AdminOverview({ user, onSelectTab }) {
  const [selectedCurrency, setSelectedCurrency] = useState('INR');
  const [summary, setSummary] = useState(null);
  const [revenueByPlan, setRevenueByPlan] = useState(null);
  const [subMetrics, setSubMetrics] = useState(null);

  const [loading, setLoading] = useState(true);
  const [refreshingCurrency, setRefreshingCurrency] = useState(false);
  const [error, setError] = useState(null);

  const fetchAllData = useCallback(async (currency, isCurrencySwitch = false) => {
    try {
      setError(null);
      if (isCurrencySwitch) {
        setRefreshingCurrency(true);
      } else {
        setLoading(true);
      }

      const [summaryRes, revenueRes, metricsRes] = await Promise.all([
        dashboardService.getSummary({ currency, activityLimit: 10 }),
        dashboardService.getRevenueByPlan({ currency }),
        dashboardService.getSubscriptionMetrics(),
      ]);

      setSummary(summaryRes);
      setRevenueByPlan(revenueRes);
      setSubMetrics(metricsRes);
    } catch (err) {
      setError(err.message || 'Unable to load dashboard metrics.');
    } finally {
      setLoading(false);
      setRefreshingCurrency(false);
    }
  }, []);

  useEffect(() => {
    fetchAllData(selectedCurrency, false);
  }, [fetchAllData, selectedCurrency]);

  const handleCurrencyChange = (e) => {
    const nextCurrency = e.target.value;
    setSelectedCurrency(nextCurrency);
  };

  // Build currency selector options from summary.available_currencies, always including INR & selectedCurrency
  const currencyOptions = Array.from(
    new Set(['INR', selectedCurrency, ...(summary?.available_currencies || [])])
  );

  // Transform revenueByPlan.plans into numeric values for Recharts BarChart
  const planChartData = (revenueByPlan?.plans || []).map((plan) => ({
    planName: plan.plan_name,
    planCode: plan.plan_code,
    mrr: Number(plan.mrr || 0),
    arr: Number(plan.arr || 0),
    activeSubscriptions: plan.active_subscriptions,
    percentage: Number(plan.percentage_of_mrr || 0),
    currency: plan.currency,
  }));

  // Transform subscriptionMetrics into PieChart series
  const statusChartData = subMetrics
    ? [
        { name: 'Active', value: subMetrics.active || 0, color: STATUS_CHART_COLORS.Active },
        { name: 'Trial', value: subMetrics.trial || 0, color: STATUS_CHART_COLORS.Trial },
        { name: 'Past Due', value: subMetrics.past_due || 0, color: STATUS_CHART_COLORS['Past Due'] },
        { name: 'Cancelled', value: subMetrics.cancelled || 0, color: STATUS_CHART_COLORS.Cancelled },
      ]
    : [];

  const hasAnySubscriptions = (subMetrics?.total_subscriptions || 0) > 0;
  const currencySymbol = getCurrencySymbol(selectedCurrency);

  return (
    <div className="admin-overview-container">
      {/* Header & Currency Selector */}
      <div className="invoices-header">
        <div>
          <div className="status-pill online" style={{ marginBottom: '0.65rem' }}>
            <span className="status-dot"></span>
            Live Revenue & Subscription Telemetry
          </div>
          <h1 className="dashboard-title">
            Admin Overview{user?.full_name ? ` — ${user.full_name}` : ''}
          </h1>
          <p className="dashboard-subtitle">
            Real-time recurring revenue (ex-18% GST), subscription lifecycle distribution, churn, trial conversions, and audit activity.
          </p>
        </div>

        <div className="invoices-header-actions" style={{ flexWrap: 'wrap' }}>
          <div className="filter-item">
            <label className="filter-label" htmlFor="dashboard-currency-select">
              Currency
            </label>
            <select
              id="dashboard-currency-select"
              className="toolbar-select"
              value={selectedCurrency}
              onChange={handleCurrencyChange}
              disabled={loading || refreshingCurrency}
              style={{ minWidth: '110px', fontWeight: 600 }}
            >
              {currencyOptions.map((curr) => (
                <option key={curr} value={curr}>
                  {curr} ({getCurrencySymbol(curr).trim()})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="btn-secondary"
            onClick={() => fetchAllData(selectedCurrency, false)}
            disabled={loading || refreshingCurrency}
            style={{ alignSelf: 'flex-end' }}
          >
            {loading || refreshingCurrency ? 'Refreshing...' : '⟳ Refresh'}
          </button>
        </div>
      </div>

      {/* Error State with Retry */}
      {error && (
        <div
          className="auth-alert error"
          style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 0 }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <span>⚠️</span>
            <span>{error}</span>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => fetchAllData(selectedCurrency, false)}
            style={{ padding: '0.35rem 0.85rem', fontSize: '0.8rem' }}
          >
            Retry
          </button>
        </div>
      )}

      {/* Loading Indicator */}
      {loading && !summary ? (
        <div className="dash-card admin-loading-box">
          <div className="spinner-ring" aria-hidden="true"></div>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
            Loading dashboard metrics for {selectedCurrency}...
          </p>
        </div>
      ) : (
        <>
          {/* A. Summary Cards */}
          <div className="admin-kpi-grid">
            <div className="dash-card">
              <div className="dash-card-header">
                <span className="dash-card-tag">TOTAL CUSTOMERS</span>
              </div>
              <h3 className="admin-kpi-value">{summary?.total_customers ?? 0}</h3>
              <p className="dash-card-desc" style={{ marginBottom: 0 }}>
                Non-deleted customer accounts
              </p>
            </div>

            <div className="dash-card">
              <div className="dash-card-header">
                <span className="dash-card-tag" style={{ color: '#34d399' }}>ACTIVE SUBSCRIPTIONS</span>
              </div>
              <h3 className="admin-kpi-value" style={{ color: '#34d399' }}>
                {summary?.active_subscriptions ?? 0}
              </h3>
              <p className="dash-card-desc" style={{ marginBottom: 0 }}>
                {summary?.billable_subscriptions ?? 0} billable in {selectedCurrency}
                {(subMetrics?.paused || 0) > 0 ? ` (${subMetrics.paused} paused)` : ''}
              </p>
            </div>

            <div className="dash-card">
              <div className="dash-card-header">
                <span className="dash-card-tag">MRR ({selectedCurrency})</span>
              </div>
              <h3 className="admin-kpi-value">
                <span className="gradient-text">
                  {formatMoney(summary?.mrr ?? 0, selectedCurrency)}
                </span>
              </h3>
              <p className="dash-card-desc" style={{ marginBottom: 0 }}>
                Ex-18% GST · ARR {formatMoney(summary?.arr ?? 0, selectedCurrency)}
              </p>
            </div>

            <div className="dash-card">
              <div className="dash-card-header">
                <span className="dash-card-tag" style={{ color: '#f87171' }}>CANCELLED SUBSCRIPTIONS</span>
              </div>
              <h3 className="admin-kpi-value" style={{ color: '#f87171' }}>
                {subMetrics?.cancelled ?? 0}
              </h3>
              <p className="dash-card-desc" style={{ marginBottom: 0 }}>
                Out of {subMetrics?.total_subscriptions ?? 0} total subscriptions
              </p>
            </div>
          </div>

          {/* D. Business Metrics Row */}
          <div className="admin-business-metrics-grid">
            <div className="dash-card admin-metric-split-card">
              <div>
                <span className="dash-card-tag" style={{ color: '#fbbf24' }}>CHURN RATE</span>
                <h3 className="admin-kpi-value" style={{ marginTop: '0.35rem' }}>
                  {formatPercent(subMetrics?.churn_rate ?? summary?.churn_rate ?? 0)}
                </h3>
                <p className="dash-card-desc" style={{ marginBottom: 0 }}>
                  {subMetrics?.cancelled ?? 0} cancelled / {subMetrics?.total_subscriptions ?? 0} total subscriptions
                </p>
              </div>
              <span className="admin-metric-pill warning">Lifecycle Attrition</span>
            </div>

            <div className="dash-card admin-metric-split-card">
              <div>
                <span className="dash-card-tag" style={{ color: '#60a5fa' }}>TRIAL CONVERSION RATE</span>
                <h3 className="admin-kpi-value" style={{ marginTop: '0.35rem' }}>
                  {formatPercent(subMetrics?.trial_conversion_rate ?? summary?.trial_conversion_rate ?? 0)}
                </h3>
                <p className="dash-card-desc" style={{ marginBottom: 0 }}>
                  {subMetrics?.converted_trials ?? 0} converted / {subMetrics?.total_trials ?? 0} total trials (AuditLog)
                </p>
              </div>
              <span className="admin-metric-pill info">Trial → Active</span>
            </div>
          </div>

          {/* B. Revenue by Plan & C. Subscription Status Charts */}
          <div className="admin-charts-grid">
            {/* B. Revenue By Plan BarChart */}
            <div className="dash-card admin-chart-card">
              <div className="admin-chart-header">
                <div>
                  <span className="dash-card-tag">REVENUE BY PLAN ({selectedCurrency})</span>
                  <h3 className="admin-section-heading">Monthly Recurring Revenue by Plan</h3>
                </div>
                <span className="admin-currency-badge">
                  Total: {formatMoney(revenueByPlan?.total_mrr ?? 0, selectedCurrency)}
                </span>
              </div>

              {planChartData.length === 0 ? (
                <div className="admin-empty-chart">
                  <p style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                    No billable subscriptions in {selectedCurrency}
                  </p>
                  <p style={{ fontSize: '0.825rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                    Switch currency or activate a subscription in {selectedCurrency} to view plan revenue.
                  </p>
                </div>
              ) : (
                <div className="admin-chart-wrapper">
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart data={planChartData} margin={{ top: 12, right: 16, left: 8, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255, 255, 255, 0.08)" vertical={false} />
                      <XAxis
                        dataKey="planName"
                        stroke="#9ca3af"
                        tick={{ fill: '#9ca3af', fontSize: 12 }}
                        axisLine={{ stroke: 'rgba(255, 255, 255, 0.12)' }}
                      />
                      <YAxis
                        stroke="#9ca3af"
                        tick={{ fill: '#9ca3af', fontSize: 12 }}
                        axisLine={{ stroke: 'rgba(255, 255, 255, 0.12)' }}
                        tickFormatter={(val) => `${currencySymbol}${val}`}
                      />
                      <Tooltip
                        cursor={{ fill: 'rgba(59, 130, 246, 0.08)' }}
                        contentStyle={{
                          backgroundColor: '#0f172a',
                          border: '1px solid rgba(255, 255, 255, 0.12)',
                          borderRadius: '8px',
                          color: '#f9fafb',
                          fontSize: '0.825rem',
                        }}
                        formatter={(value) => [formatMoney(value, selectedCurrency), `MRR (${selectedCurrency})`]}
                        labelFormatter={(label, payload) => {
                          const item = payload?.[0]?.payload;
                          return item
                            ? `${label} (${item.activeSubscriptions} active · ${item.percentage.toFixed(1)}%)`
                            : label;
                        }}
                      />
                      <Bar
                        dataKey="mrr"
                        name={`MRR (${selectedCurrency})`}
                        fill="#3b82f6"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={56}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* C. Subscription Status PieChart */}
            <div className="dash-card admin-chart-card">
              <div className="admin-chart-header">
                <div>
                  <span className="dash-card-tag">SUBSCRIPTION STATUS</span>
                  <h3 className="admin-section-heading">Lifecycle Status Distribution</h3>
                </div>
                <span className="admin-currency-badge">
                  Total: {subMetrics?.total_subscriptions ?? 0}
                </span>
              </div>

              {!hasAnySubscriptions ? (
                <div className="admin-empty-chart">
                  <p style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                    No subscriptions recorded yet
                  </p>
                  <p style={{ fontSize: '0.825rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                    Create a subscription to visualize status counts across Active, Trial, Past Due, and Cancelled.
                  </p>
                </div>
              ) : (
                <div className="admin-chart-wrapper">
                  <ResponsiveContainer width="100%" height={280}>
                    <PieChart>
                      <Pie
                        data={statusChartData}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="46%"
                        innerRadius={56}
                        outerRadius={90}
                        paddingAngle={2}
                        isAnimationActive={false}
                      >
                        {statusChartData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} stroke="rgba(17, 24, 39, 0.9)" strokeWidth={2} />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#0f172a',
                          border: '1px solid rgba(255, 255, 255, 0.12)',
                          borderRadius: '8px',
                          color: '#f9fafb',
                          fontSize: '0.825rem',
                        }}
                        formatter={(value, name) => [`${value} subscriptions`, name]}
                      />
                      <Legend
                        verticalAlign="bottom"
                        height={44}
                        formatter={(value) => {
                          const match = statusChartData.find((item) => item.name === value);
                          return (
                            <span style={{ color: '#e5e7eb', fontSize: '0.8rem' }}>
                              {value}: <strong>{match ? match.value : 0}</strong>
                            </span>
                          );
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* E. Recent Activity Feed */}
          <div className="dash-card">
            <div className="admin-chart-header" style={{ marginBottom: '1rem' }}>
              <div>
                <span className="dash-card-tag">RECENT ACTIVITY</span>
                <h3 className="admin-section-heading">Latest Billing & Lifecycle Audit Events</h3>
              </div>
              {onSelectTab && (
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: '0.35rem 0.75rem', fontSize: '0.78rem' }}
                    onClick={() => onSelectTab('subscriptions')}
                  >
                    Subscriptions →
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: '0.35rem 0.75rem', fontSize: '0.78rem' }}
                    onClick={() => onSelectTab('invoices')}
                  >
                    Invoices →
                  </button>
                </div>
              )}
            </div>

            {(!summary?.recent_activity || summary.recent_activity.length === 0) ? (
              <div className="admin-empty-activity">
                No audit activity events recorded yet.
              </div>
            ) : (
              <div className="admin-activity-list">
                {summary.recent_activity.map((event) => (
                  <div key={event.id} className="admin-activity-item">
                    <div className="admin-activity-main">
                      <div className="admin-activity-badges">
                        <span className="admin-entity-badge">{event.entity_type}</span>
                        <span className="admin-action-code">{event.action}</span>
                      </div>
                      <p className="admin-activity-desc">
                        {event.description || `${event.action} on ${event.entity_type} #${event.entity_id}`}
                      </p>
                    </div>
                    <div className="admin-activity-time">
                      {event.created_at ? new Date(event.created_at).toLocaleString() : '—'}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
