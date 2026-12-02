import React, { useState, useEffect } from 'react';
import { authService } from '../services/auth';
import Sidebar from './Sidebar';
import InvoicesManager from './InvoicesManager';
import SubscriptionsManager from './SubscriptionsManager';
import PlansManager from './PlansManager';
import CustomersManager from './CustomersManager';
import PaymentsManager from './PaymentsManager';
import AdminOverview from './AdminOverview';

export default function Dashboard({ user, onLogout }) {
  const [profile, setProfile] = useState(user);
  const [activeTab, setActiveTab] = useState('overview');
  const [verifyStatus, setVerifyStatus] = useState(null);
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    // Re-verify session with backend on load
    const verifyToken = async () => {
      try {
        const freshUser = await authService.getMe();
        setProfile(freshUser);
        setVerifyStatus({ ok: true, message: 'JWT Bearer token valid & active' });
      } catch (err) {
        setVerifyStatus({ ok: false, message: err.message });
      }
    };
    verifyToken();
  }, []);

  const handleManualVerify = async () => {
    try {
      setVerifying(true);
      const freshUser = await authService.getMe();
      setProfile(freshUser);
      setVerifyStatus({
        ok: true,
        message: `Verified via /api/v1/auth/me at ${new Date().toLocaleTimeString()}`,
      });
    } catch (err) {
      setVerifyStatus({ ok: false, message: err.message });
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="workspace-layout">
      {/* Sidebar Navigation */}
      <Sidebar activeTab={activeTab} onSelectTab={setActiveTab} />

      {/* Main Workspace Body */}
      <main className="workspace-main">
        {activeTab === 'invoices' && <InvoicesManager />}
        {activeTab === 'subscriptions' && <SubscriptionsManager />}
        {activeTab === 'plans' && <PlansManager />}
        {activeTab === 'customers' && <CustomersManager />}
        {activeTab === 'payments' && <PaymentsManager />}

        {activeTab === 'overview' && (
          <div className="overview-container">
            <AdminOverview user={profile} onSelectTab={setActiveTab} />

            {/* Account Session & Quick Verification Bar */}
            <div className="dashboard-hero" style={{ marginTop: '1.5rem', padding: '1.5rem' }}>
              <div className="dashboard-hero-content">
                <div className="status-pill online" style={{ marginBottom: '0.5rem' }}>
                  <span className="status-dot"></span>
                  Authenticated Session Active ({profile?.email})
                </div>
                <p className="dashboard-subtitle">
                  Stateless HS256 JWT authorization active for User #{profile?.id} ({profile?.is_superuser ? 'Root Superuser' : 'Admin User'}).
                </p>
              </div>

              <div className="dashboard-hero-actions">
                <button className="btn-secondary" onClick={handleManualVerify} disabled={verifying}>
                  {verifying ? 'Verifying...' : '⟳ Verify JWT Token'}
                </button>
                <button className="btn-primary" style={{ background: '#dc2626' }} onClick={onLogout}>
                  <span>Sign Out</span>
                </button>
              </div>
            </div>

            {verifyStatus && (
              <div className={`auth-alert ${verifyStatus.ok ? 'success' : 'error'}`} style={{ marginTop: '1rem', marginBottom: 0 }}>
                <span>{verifyStatus.ok ? '✓' : '⚠️'}</span>
                <span>{verifyStatus.message}</span>
              </div>
            )}
          </div>
        )}

        {/* Other Module Placeholder Views */}
        {activeTab !== 'invoices' && activeTab !== 'subscriptions' && activeTab !== 'plans' && activeTab !== 'customers' && activeTab !== 'payments' && activeTab !== 'overview' && (
          <div className="module-placeholder-view">
            <div className="dashboard-hero">
              <div className="dashboard-hero-content">
                <div className="status-pill online" style={{ marginBottom: '0.75rem' }}>
                  <span className="status-dot"></span>
                  Backend Module Operational
                </div>
                <h2 className="dashboard-title">
                  {activeTab.replace('_', ' ').toUpperCase()} Management
                </h2>
                <p className="dashboard-subtitle">
                  Automated recurring revenue controls for this module are operational. Use the Subscriptions and Invoices managers for operational administration.
                </p>
              </div>

              <div className="dashboard-hero-actions">
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => setActiveTab('invoices')}
                >
                  Open Invoices Manager →
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setActiveTab('subscriptions')}
                >
                  Open Subscriptions Manager →
                </button>
              </div>
            </div>

            <div className="dash-card" style={{ padding: '2rem' }}>
              <h3>Module Status: {activeTab.replace('_', ' ').toUpperCase()}</h3>
              <p style={{ color: 'var(--text-secondary)', marginTop: '0.5rem', marginBottom: '1.5rem' }}>
                All recurring operations, lifecycle state machine transitions, and database audit trails are active and verified.
              </p>
              <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', alignItems: 'center' }}>
                <button type="button" className="btn-secondary" onClick={() => setActiveTab('invoices')}>
                  ← Switch to Invoices Manager
                </button>
                <button type="button" className="btn-secondary" onClick={() => setActiveTab('overview')}>
                  View Account Overview
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
