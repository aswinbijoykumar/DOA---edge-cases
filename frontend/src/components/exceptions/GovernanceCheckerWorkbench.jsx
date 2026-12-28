import React, { useState, useEffect } from 'react';
import {
  CheckCircle2,
  XCircle,
  ShieldCheck,
  ShieldAlert,
  Lock,
  RefreshCw,
  ArrowRight,
  FileCheck2,
  KeyRound,
  UserCheck,
  AlertTriangle,
} from 'lucide-react';
import { api } from '../../services/api';

export default function GovernanceCheckerWorkbench({ currentUser, onRefreshStats }) {
  const [queue, setQueue] = useState([]);
  const [selectedDiff, setSelectedDiff] = useState(null);
  const [iamRequests, setIamRequests] = useState([]);
  const [ledgerReport, setLedgerReport] = useState(null);
  const [checkerNotes, setCheckerNotes] = useState('');
  const [iamNotes, setIamNotes] = useState('');
  const [loading, setLoading] = useState(true);
  const [verifyingLedger, setVerifyingLedger] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [feedback, setFeedback] = useState({ type: '', text: '' });

  const loadAll = async () => {
    setLoading(true);
    try {
      const [qData, iamData] = await Promise.all([
        api.getCaseExceptionsQueue(),
        api.getIamRoleRequests().catch(() => []),
      ]);
      setQueue(qData || []);
      setIamRequests(iamData || []);

      if (qData?.length > 0) {
        const target =
          qData.find((x) => x.status === 'PENDING_CHECKER') || qData[0];
        await loadDiff(target.id);
      } else {
        setSelectedDiff(null);
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to load Checker workbench.' });
    } finally {
      setLoading(false);
    }
  };

  const loadDiff = async (excId) => {
    try {
      const diff = await api.getCaseExceptionDiff(excId);
      setSelectedDiff(diff);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to compute side-by-side diff.' });
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleCheckerDecision = async (decision) => {
    if (!selectedDiff?.exception) return;
    if (!checkerNotes.trim()) {
      setFeedback({ type: 'error', text: 'Mandatory Checker review notes are required before approving or rejecting.' });
      return;
    }
    setActionLoading(true);
    setFeedback({ type: '', text: '' });
    try {
      const res = await api.reviewCheckerDecision(selectedDiff.exception.id, decision, checkerNotes);
      setCheckerNotes('');
      setFeedback({
        type: 'success',
        text:
          decision === 'APPROVE'
            ? `Exception ${res.id} ACTIVATED (${res.ttl_hours}h TTL countdown started).`
            : `Exception ${res.id} REJECTED and logged to cryptographic ledger.`,
      });
      await loadAll();
      if (onRefreshStats) onRefreshStats();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Checker decision failed.' });
    } finally {
      setActionLoading(false);
    }
  };

  const handleVerifyLedger = async () => {
    setVerifyingLedger(true);
    try {
      const report = await api.verifyAuditLedger();
      setLedgerReport(report);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Ledger verification failed.' });
    } finally {
      setVerifyingLedger(false);
    }
  };

  const handleIamSignoff = async (reqId, decision) => {
    if (!iamNotes.trim()) {
      setFeedback({ type: 'error', text: 'Please provide dual-control sign-off notes before deciding an IAM privilege grant.' });
      return;
    }
    try {
      await api.signoffIamRoleRequest(reqId, decision, iamNotes);
      setIamNotes('');
      setFeedback({ type: 'success', text: `IAM Role Request ${reqId} ${decision === 'APPROVE' ? 'approved' : 'rejected'}.` });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'IAM sign-off failed.' });
    }
  };

  const exc = selectedDiff?.exception;
  const isSelfMaker = exc && exc.maker_id && currentUser?.id && exc.maker_id === currentUser.id;
  const canCheckerAct = exc && exc.status === 'PENDING_CHECKER' && !isSelfMaker;
  const pendingIam = iamRequests.filter((r) => r.status === 'PENDING_GOVERNANCE_SIGNOFF');

  return (
    <div className="space-y-4">
      {/* Top Action Bar */}
      <div className="flex items-center justify-end gap-2">
        <button
          type="button"
          onClick={handleVerifyLedger}
          disabled={verifyingLedger}
          className="px-3 py-1.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer transition-all disabled:opacity-60"
        >
          <KeyRound className="h-3.5 w-3.5" />
          <span>{verifyingLedger ? 'Verifying...' : 'Verify Audit Ledger'}</span>
        </button>
        <button
          type="button"
          onClick={loadAll}
          disabled={loading}
          className="px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs cursor-pointer transition-all disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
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

      {/* Cryptographic Ledger Verification Result Banner */}
      {ledgerReport && (
        <div
          className={`p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-4 ${
            ledgerReport.valid
              ? 'bg-emerald-50 border-emerald-200 text-emerald-950'
              : 'bg-rose-50 border-rose-300 text-rose-950'
          }`}
        >
          <div className="flex items-center gap-3">
            {ledgerReport.valid ? (
              <ShieldCheck className="h-6 w-6 text-emerald-600 shrink-0" />
            ) : (
              <ShieldAlert className="h-6 w-6 text-rose-600 shrink-0" />
            )}
            <div>
              <div className="text-xs font-black uppercase tracking-wider">
                {ledgerReport.valid
                  ? `Cryptographic Ledger Verified (${ledgerReport.verified_records} / ${ledgerReport.total_records} Records Intact)`
                  : `TAMPER DETECTED AT LOG #${ledgerReport.tampered_log_id}`}
              </div>
              <div className="text-[11px] font-mono mt-0.5 opacity-80">
                {ledgerReport.valid
                  ? `HEAD SHA-256: ${ledgerReport.head_hash}`
                  : ledgerReport.tamper_reason}
              </div>
            </div>
          </div>
          <span className="text-[10px] font-mono opacity-75">Checked: {ledgerReport.verified_at}</span>
        </div>
      )}

      {/* Main Grid: Exception Queue + Side-by-Side Diff */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Exceptions List */}
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl shadow-sm flex flex-col h-[620px] overflow-hidden">
          <div className="p-4 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
            <span className="text-xs font-black uppercase tracking-wider text-slate-800">
              Checker Review Queue ({queue.length})
            </span>
            <span className="px-2 py-0.5 bg-indigo-100 text-indigo-800 rounded-full text-[10px] font-black">
              {queue.filter((q) => q.status === 'PENDING_CHECKER').length} Pending
            </span>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
            {queue.map((item) => {
              const isSel = exc?.id === item.id;
              return (
                <div
                  key={item.id}
                  onClick={() => loadDiff(item.id)}
                  className={`p-4 cursor-pointer transition-colors ${
                    isSel ? 'bg-indigo-50/70 border-l-4 border-indigo-600' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-mono text-xs font-black text-indigo-800">{item.id}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[9px] font-extrabold uppercase ${
                        item.status === 'PENDING_CHECKER'
                          ? 'bg-indigo-100 text-indigo-800'
                          : item.status === 'EXCEPTION_ACTIVE'
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {item.status.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <div className="text-xs font-bold text-slate-900 line-clamp-1">
                    {item.decision_area_title || `DOA #${item.decision_area_id}`}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">
                    Maker: <strong>{item.maker_email || 'Unassigned'}</strong> &bull; {item.ttl_hours}h TTL
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Baseline vs Override Side-by-Side Diff */}
        <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl shadow-sm p-6 h-[620px] overflow-y-auto space-y-5">
          {!exc ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-400">
              Select an exception draft to inspect its side-by-side baseline vs. override diff.
            </div>
          ) : (
            <>
              <div className="border-b border-slate-100 pb-4">
                <span className="font-mono text-xs font-black text-indigo-700">
                  {exc.id} &bull; Case {exc.case_id} &bull; Rule #{exc.decision_area_id}
                </span>
                <h3 className="text-base font-black text-slate-900 mt-0.5">
                  {selectedDiff.decision_area_title}
                </h3>
              </div>

              {/* Side-by-Side Baseline vs Override Diff */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                  <div className="text-[11px] font-black uppercase tracking-wider text-slate-600">
                    Baseline DOA Matrix
                  </div>
                  <div className="space-y-1.5">
                    {(selectedDiff.baseline_steps || []).map((s, idx) => (
                      <div key={idx} className="p-2 bg-white border border-slate-200 rounded-lg text-xs flex items-center justify-between">
                        <span className="font-semibold text-slate-800">{s.body}</span>
                        <span className="font-mono font-bold text-slate-600">{s.raw_code || s.code}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-indigo-50/50 border border-indigo-200 space-y-2">
                  <div className="text-[11px] font-black uppercase tracking-wider text-indigo-800">
                    Proposed Override Route
                  </div>
                  {(selectedDiff.override_steps || []).length === 0 ? (
                    <div className="text-xs text-slate-400 italic py-4">Not yet drafted by DOA Admin (Maker).</div>
                  ) : (
                    <div className="space-y-1.5">
                      {selectedDiff.override_steps.map((s, idx) => (
                        <div key={idx} className="p-2 bg-white border border-indigo-200 rounded-lg text-xs flex items-center justify-between">
                          <div>
                            <span className="font-bold text-indigo-950 block">{s.user_name || s.body}</span>
                            <span className="text-[10px] text-slate-500">{s.user_email || s.tier_name}</span>
                          </div>
                          <span className="font-mono font-black text-indigo-700">{s.code}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Breach Tag & Justification */}
              <div className="p-4 rounded-xl bg-amber-50/50 border border-amber-200 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-black text-amber-900">Breach Tag: {exc.breach_reason}</span>
                  {exc.evidence_filename && (
                    <span className="text-[11px] text-slate-600 flex items-center gap-1">
                      <FileCheck2 className="h-3.5 w-3.5 text-emerald-600" />
                      {exc.evidence_filename}
                    </span>
                  )}
                </div>
                <p className="text-slate-700 bg-white p-2.5 rounded-lg border border-amber-100">{exc.justification}</p>
              </div>

              {/* Checker Decision Box */}
              {canCheckerAct ? (
                <div className="pt-3 border-t border-slate-200 space-y-3">
                  <label className="block text-xs font-black uppercase tracking-wider text-slate-700">
                    Checker Governance Review Notes (Mandatory) *
                  </label>
                  <textarea
                    rows={2}
                    value={checkerNotes}
                    onChange={(e) => setCheckerNotes(e.target.value)}
                    placeholder="Confirm bylaw compliance, Regulatory Mandate compliance, and evidence verification..."
                    className="w-full text-xs p-3 rounded-xl border border-slate-300"
                  />
                  <div className="flex items-center justify-end gap-3">
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleCheckerDecision('REJECT')}
                      className="px-4 py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-xl text-xs font-bold flex items-center gap-1.5"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Reject Draft
                    </button>
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleCheckerDecision('APPROVE')}
                      className="px-5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-black flex items-center gap-1.5 shadow-sm"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; Activate ({exc.ttl_hours}h TTL)
                    </button>
                  </div>
                </div>
              ) : (
                <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-600 flex items-center gap-2">
                  <Lock className="h-4 w-4 text-slate-400 shrink-0" />
                  <span>
                    {isSelfMaker
                      ? 'Maker-Checker Dual Control: You drafted this route and cannot approve it as Checker.'
                      : `Checker decision locked (Current status: ${exc.status}).`}
                  </span>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Dual-Control Privileged IAM Sign-Off Panel */}
      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <UserCheck className="h-4 w-4 text-indigo-600" />
            <h3 className="text-sm font-black text-slate-900">
              Dual-Control Privileged IAM Role Sign-Off Queue ({pendingIam.length} Pending)
            </h3>
          </div>
          <span className="text-[11px] text-slate-500">
            Sys Admin grants of DOA_ADMIN / GOVERNANCE_ADMIN require Governance Admin co-signature.
          </span>
        </div>

        {pendingIam.length === 0 ? (
          <div className="text-xs text-slate-400 py-4 text-center">No pending privileged IAM role requests.</div>
        ) : (
          <div className="space-y-3">
            <input
              type="text"
              value={iamNotes}
              onChange={(e) => setIamNotes(e.target.value)}
              placeholder="Enter Governance Admin dual-sign-off rationale before approving/rejecting below..."
              className="w-full text-xs px-3 py-2 rounded-lg border border-slate-300"
            />
            {pendingIam.map((req) => (
              <div key={req.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-bold text-slate-900">
                    {req.id}: {req.target_email} ({req.current_role} <ArrowRight className="inline h-3 w-3" /> {req.requested_role})
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Requested by {req.requested_by_email} &bull; Justification: {req.justification}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleIamSignoff(req.id, 'REJECT')}
                    className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg font-bold"
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    onClick={() => handleIamSignoff(req.id, 'APPROVE')}
                    className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg font-bold"
                  >
                    Co-Sign &amp; Grant
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
