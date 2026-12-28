import React, { useState, useEffect } from 'react';
import {
  Activity,
  Clock,
  KeyRound,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  UserPlus,
  Users,
  CalendarOff,
  CheckCircle2,
  AlertTriangle,
  Sliders,
} from 'lucide-react';
import { api } from '../../services/api';

export default function SysAdminPlatformWorkbench({ currentUser, onRefresh, viewMode = 'full' }) {
  const [users, setUsers] = useState([]);
  const [iamRequests, setIamRequests] = useState([]);
  const [hrList, setHrList] = useState([]);
  const [exceptionQueue, setExceptionQueue] = useState([]);
  const [scheduler, setScheduler] = useState(null);
  const [sysParams, setSysParams] = useState({});
  const [ledgerReport, setLedgerReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState({ type: '', text: '' });

  // Provision user form
  const [newUserForm, setNewUserForm] = useState({
    email: '',
    full_name: '',
    role: 'NORMAL_USER',
    persona_type: 'FRONTEND_USER',
    department: 'Finance',
  });

  // Privileged Role Request form
  const [roleReqForm, setRoleReqForm] = useState({
    target_user_id: '',
    requested_role: 'DOA_ADMIN',
    justification: '',
  });

  const loadAll = async () => {
    setLoading(true);
    try {
      const [uData, rData, hData, sData, pData, qData] = await Promise.all([
        api.getIamUsers(),
        api.getIamRoleRequests(),
        api.getHrOooDirectory(),
        api.getTtlSchedulerStatus(),
        api.getSystemParameters(),
        api.getCaseExceptionsQueue().catch(() => []),
      ]);
      setUsers(uData || []);
      setIamRequests(rData || []);
      setHrList(hData || []);
      setScheduler(sData || null);
      setSysParams(pData || {});
      setExceptionQueue(qData || []);
      if (uData?.length > 0 && !roleReqForm.target_user_id) {
        setRoleReqForm((prev) => ({ ...prev, target_user_id: String(uData[0].id) }));
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to load Sys Admin console.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleProvisionUser = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    try {
      const res = await api.provisionIamUser(newUserForm);
      setFeedback({ type: 'success', text: `User ${res.email} provisioned (${res.role}).` });
      setNewUserForm({ email: '', full_name: '', role: 'NORMAL_USER', persona_type: 'FRONTEND_USER', department: 'Finance' });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'User provisioning failed.' });
    }
  };

  const handleRequestRoleChange = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    try {
      const res = await api.createIamRoleRequest({
        target_user_id: Number(roleReqForm.target_user_id),
        requested_role: roleReqForm.requested_role,
        justification: roleReqForm.justification,
      });
      setFeedback({
        type: 'success',
        text: res.requires_governance_signoff
          ? `Dual-Control Ticket ${res.id} created (awaiting Governance Admin co-signature).`
          : `Role updated to ${res.new_role} and logged to audit ledger.`,
      });
      setRoleReqForm((prev) => ({ ...prev, justification: '' }));
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Role assignment request failed.' });
    }
  };

  const handleToggleOoo = async (emp) => {
    setFeedback({ type: '', text: '' });
    try {
      const nextOoo = !emp.is_ooo;
      await api.syncHrOooStatus({
        emp_code: emp.emp_code,
        is_ooo: nextOoo,
        ooo_reason: nextOoo ? 'AD/HR Out-of-Office Synced by Sys Admin' : null,
        acting_authority_name: nextOoo ? null : emp.acting_authority_name,
        acting_authority_email: nextOoo ? null : emp.acting_authority_email,
        acting_valid_until: emp.acting_valid_until,
      });
      setFeedback({ type: 'success', text: `Synced OOO status for ${emp.full_name} (${emp.emp_code}): is_ooo=${nextOoo}.` });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'HR OOO sync failed.' });
    }
  };

  const handleSaveParams = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    try {
      const updated = await api.updateSystemParameters({
        default_ttl_hours: Number(sysParams.default_ttl_hours || 48),
        sla_critical_hours: Number(sysParams.sla_critical_hours || 4),
        sla_high_hours: Number(sysParams.sla_high_hours || 12),
        sla_normal_hours: Number(sysParams.sla_normal_hours || 24),
        ttl_sweep_interval_seconds: Number(sysParams.ttl_sweep_interval_seconds || 30),
      });
      setSysParams(updated);
      setFeedback({ type: 'success', text: 'System SLA & TTL parameters updated and audit-logged.' });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to save system parameters.' });
    }
  };

  const handleManualSweep = async () => {
    setFeedback({ type: '', text: '' });
    try {
      const res = await api.triggerTtlSweep();
      setScheduler(res.health);
      setFeedback({ type: 'success', text: `Manual TTL sweep completed. Expired ${res.expired_count} stale exception(s).` });
      if (onRefresh) onRefresh();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'TTL sweep failed.' });
    }
  };

  const handleVerifyLedger = async () => {
    try {
      const report = await api.verifyAuditLedger();
      setLedgerReport(report);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Ledger verification failed.' });
    }
  };

  return (
    <div className="space-y-4">
      {/* Top Action Bar */}
      <div className="flex items-center justify-end gap-2">
        <button
          type="button"
          onClick={handleVerifyLedger}
          className="px-3 py-1.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer transition-all"
        >
          <KeyRound className="h-3.5 w-3.5" /> Verify Hash Ledger
        </button>
        <button
          type="button"
          onClick={loadAll}
          disabled={loading}
          className="px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer transition-all disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {feedback.text && (
        <div
          className={`p-3.5 rounded-xl border text-xs font-semibold flex items-center gap-2 ${
            feedback.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {feedback.type === 'success' ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertTriangle className="h-4 w-4 shrink-0" />}
          <span>{feedback.text}</span>
        </div>
      )}

      {ledgerReport && (
        <div
          className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-4 ${
            ledgerReport.valid ? 'bg-emerald-50 border-emerald-200 text-emerald-950' : 'bg-rose-50 border-rose-300 text-rose-950'
          }`}
        >
          <div className="flex items-center gap-3">
            {ledgerReport.valid ? <ShieldCheck className="h-5 w-5 text-emerald-600" /> : <ShieldAlert className="h-5 w-5 text-rose-600" />}
            <div className="text-xs">
              <div className="font-black">
                {ledgerReport.valid
                  ? `Cryptographic Ledger Verified (${ledgerReport.verified_records}/${ledgerReport.total_records} intact)`
                  : `TAMPER DETECTED at Log #${ledgerReport.tampered_log_id}`}
              </div>
              <div className="font-mono text-[11px] opacity-80">
                {ledgerReport.valid ? `HEAD: ${ledgerReport.head_hash}` : ledgerReport.tamper_reason}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Row 1: TTL Scheduler Health & Global SLA Config */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <Activity className="h-4 w-4 text-teal-600" /> Background TTL Expiration Scheduler
            </h3>
            <button
              type="button"
              onClick={handleManualSweep}
              className="px-3 py-1.5 bg-teal-600 hover:bg-teal-700 text-white rounded-lg text-xs font-bold flex items-center gap-1.5"
            >
              <Clock className="h-3.5 w-3.5" /> Run TTL Sweep Now
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
              <span className="text-[10px] font-bold text-slate-400 uppercase block">Worker</span>
              <span className="font-black text-emerald-600">{scheduler?.scheduler_running ? 'RUNNING' : 'READY'}</span>
            </div>
            <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
              <span className="text-[10px] font-bold text-slate-400 uppercase block">Active Routes</span>
              <span className="font-black text-slate-900">{scheduler?.queue_counts?.active_exceptions ?? 0}</span>
            </div>
            <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
              <span className="text-[10px] font-bold text-slate-400 uppercase block">Expired</span>
              <span className="font-black text-rose-700">{scheduler?.queue_counts?.expired_exceptions ?? 0}</span>
            </div>
            <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
              <span className="text-[10px] font-bold text-slate-400 uppercase block">Consumed</span>
              <span className="font-black text-blue-700">{scheduler?.queue_counts?.consumed_exceptions ?? 0}</span>
            </div>
          </div>
          <div className="text-[11px] font-mono text-slate-500">
            Last Sweep: {scheduler?.last_sweep_at || 'Pending'} &bull; Sweeps: {scheduler?.total_sweeps ?? 0}
          </div>
        </div>

        {/* SLA & TTL System Parameters */}
        <form onSubmit={handleSaveParams} className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <Sliders className="h-4 w-4 text-purple-600" /> System TTL &amp; SLA Thresholds
            </h3>
            <button type="submit" className="px-3 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-xs font-bold">
              Save Parameters
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
            {[
              { key: 'default_ttl_hours', label: 'Default TTL (h)' },
              { key: 'ttl_sweep_interval_seconds', label: 'Sweep Interval (s)' },
              { key: 'sla_critical_hours', label: 'CRITICAL SLA (h)' },
              { key: 'sla_high_hours', label: 'HIGH SLA (h)' },
              { key: 'sla_normal_hours', label: 'NORMAL SLA (h)' },
            ].map((p) => (
              <div key={p.key}>
                <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">{p.label}</label>
                <input
                  type="number"
                  value={sysParams[p.key] || ''}
                  onChange={(e) => setSysParams((prev) => ({ ...prev, [p.key]: e.target.value }))}
                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 font-bold text-slate-800"
                />
              </div>
            ))}
          </div>
        </form>
      </div>

      {/* Read-Only Exception Queue Oversight (shown prominently in Exception Workflow tab) */}
      {viewMode === 'exceptions' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <Lock className="h-4 w-4 text-purple-600" /> Exception Queue Infrastructure &amp; TTL Monitor (Read-Only)
            </h3>
            <span className="px-2.5 py-0.5 bg-purple-50 text-purple-800 border border-purple-200 rounded-full text-[10px] font-extrabold uppercase">
              Read-Only Oversight ({exceptionQueue.length} Cases)
            </span>
          </div>
          {exceptionQueue.length === 0 ? (
            <div className="text-xs text-slate-400 py-4 text-center">No single-case exceptions recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] font-black uppercase text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3">Exception / Case</th>
                    <th className="py-2 px-3">Decision Area</th>
                    <th className="py-2 px-3">Breach Tag</th>
                    <th className="py-2 px-3">Maker / Checker</th>
                    <th className="py-2 px-3">TTL</th>
                    <th className="py-2 px-3 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {exceptionQueue.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50">
                      <td className="py-2.5 px-3 font-mono font-bold text-slate-800">{item.id} / {item.case_id}</td>
                      <td className="py-2.5 px-3 text-slate-700">{item.decision_area_title || `DOA #${item.decision_area_id}`}</td>
                      <td className="py-2.5 px-3 font-mono text-[11px] text-amber-700">{item.breach_reason}</td>
                      <td className="py-2.5 px-3 text-[11px] text-slate-500">
                        {item.maker_email || 'Pending Maker'} &rarr; {item.checker_email || 'Pending Checker'}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-700">{item.ttl_hours}h</td>
                      <td className="py-2.5 px-3 text-right">
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-800">
                          {item.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Row 2: IAM Provisioning & Privileged Role Dual-Control */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleProvisionUser} className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <UserPlus className="h-4 w-4 text-blue-600" /> IAM User Provisioning (Business / Standard Accounts)
          </h3>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <input
              type="email"
              required
              placeholder="work.email@doa.local"
              value={newUserForm.email}
              onChange={(e) => setNewUserForm((p) => ({ ...p, email: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-300"
            />
            <input
              type="text"
              required
              placeholder="Full Name"
              value={newUserForm.full_name}
              onChange={(e) => setNewUserForm((p) => ({ ...p, full_name: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-300"
            />
            <select
              value={newUserForm.persona_type}
              onChange={(e) => setNewUserForm((p) => ({ ...p, persona_type: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-300"
            >
              <option value="FRONTEND_USER">FRONTEND_USER (Requestor)</option>
              <option value="PROCESS_OWNER">PROCESS_OWNER</option>
              <option value="DEPT_OWNER">DEPT_OWNER</option>
              <option value="AUTHORITY_OWNER">AUTHORITY_OWNER</option>
              <option value="REVIEWER">REVIEWER (2LoD)</option>
              <option value="APPROVER">APPROVER (Executive)</option>
              <option value="AUDIT_READONLY">AUDIT_READONLY</option>
            </select>
            <input
              type="text"
              placeholder="Department"
              value={newUserForm.department}
              onChange={(e) => setNewUserForm((p) => ({ ...p, department: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <button type="submit" className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold">
            Provision User Account
          </button>
        </form>

        <form onSubmit={handleRequestRoleChange} className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2 border-b border-slate-100 pb-2.5">
            <Users className="h-4 w-4 text-indigo-600" /> Privileged RBAC Role Grant (Requires Governance Sign-Off)
          </h3>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <select
              value={roleReqForm.target_user_id}
              onChange={(e) => setRoleReqForm((p) => ({ ...p, target_user_id: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-300"
            >
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({u.canonical_role})
                </option>
              ))}
            </select>
            <select
              value={roleReqForm.requested_role}
              onChange={(e) => setRoleReqForm((p) => ({ ...p, requested_role: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-300"
            >
              <option value="DOA_ADMIN">DOA_ADMIN (Maker — Dual Sign-Off)</option>
              <option value="GOVERNANCE_ADMIN">GOVERNANCE_ADMIN (Checker — Dual Sign-Off)</option>
              <option value="NORMAL_USER">NORMAL_USER</option>
            </select>
          </div>
          <input
            type="text"
            required
            placeholder="IAM justification for role grant / revocation..."
            value={roleReqForm.justification}
            onChange={(e) => setRoleReqForm((p) => ({ ...p, justification: e.target.value }))}
            className="w-full text-xs px-3 py-2 rounded-lg border border-slate-300"
          />
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-slate-500">
              Pending Dual-Control Tickets: <strong>{iamRequests.filter((r) => r.status === 'PENDING_GOVERNANCE_SIGNOFF').length}</strong>
            </span>
            <button type="submit" className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-bold">
              Submit Role Grant Request
            </button>
          </div>
        </form>
      </div>

      {/* Row 3: HR / Active Directory OOO Directory Sync */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
        <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
            <CalendarOff className="h-4 w-4 text-amber-600" /> HR / Active Directory Out-of-Office (OOO) Sync
          </h3>
          <span className="text-[11px] text-slate-500">
            Marking an executive OOO without an active delegate triggers Stage 1 APPROVER_UNAVAILABLE flags.
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[10px] font-black uppercase text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-2 px-3">Emp Code</th>
                <th className="py-2 px-3">Executive</th>
                <th className="py-2 px-3">DOA Key</th>
                <th className="py-2 px-3">OOO / Vacant</th>
                <th className="py-2 px-3">Acting Delegate</th>
                <th className="py-2 px-3 text-right">Sync Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {hrList.map((emp) => (
                <tr key={emp.emp_code} className="hover:bg-slate-50">
                  <td className="py-2.5 px-3 font-mono font-bold text-slate-700">{emp.emp_code}</td>
                  <td className="py-2.5 px-3">
                    <div className="font-bold text-slate-900">{emp.full_name}</div>
                    <div className="text-[10px] text-slate-500">{emp.designation}</div>
                  </td>
                  <td className="py-2.5 px-3 font-mono text-slate-600">{emp.doa_designation_key}</td>
                  <td className="py-2.5 px-3">
                    {emp.is_ooo || emp.is_vacant ? (
                      <span className="px-2 py-0.5 bg-rose-100 text-rose-800 rounded-full text-[10px] font-bold">
                        {emp.is_ooo ? 'OOO' : 'VACANT'}
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 rounded-full text-[10px] font-bold">ACTIVE</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-slate-600">{emp.acting_authority_email || 'None'}</td>
                  <td className="py-2.5 px-3 text-right">
                    <button
                      type="button"
                      onClick={() => handleToggleOoo(emp)}
                      className="px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-lg text-[11px] font-bold"
                    >
                      {emp.is_ooo ? 'Clear OOO' : 'Mark OOO'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
