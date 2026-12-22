import React, { useState, useEffect } from 'react';
import {
  AlertOctagon,
  CheckCircle2,
  Clock,
  FileCheck2,
  PlayCircle,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Upload,
  AlertTriangle,
  ArrowRight,
  Lock,
} from 'lucide-react';
import { api } from '../../services/api';

function formatCountdown(seconds) {
  if (seconds === null || seconds === undefined) return '--';
  if (seconds <= 0) return '00h 00m 00s (EXPIRED)';
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return `${String(h).padStart(2, '0')}h ${String(m).padStart(2, '0')}m ${String(s).padStart(2, '0')}s`;
}

export default function CaseExecutionWorkspace({ currentUser, doaRecords = [] }) {
  const [casesQueue, setCasesQueue] = useState([]);
  const [selectedExc, setSelectedExc] = useState(null);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState({ type: '', text: '' });
  const [stepComment, setStepComment] = useState('');
  const [executing, setExecuting] = useState(false);

  // Stage 1: Case Rule Evaluator & Intake Form
  const [evalForm, setEvalForm] = useState({
    case_id: `CASE-2026-${Math.floor(200 + Math.random() * 799)}`,
    decision_area_id: doaRecords[0]?.id || '225',
    requested_amount: 750000,
    currency: 'USD',
    policy_conflict_reason: '',
  });
  const [evalResult, setEvalResult] = useState(null);
  const [intakeJustification, setIntakeJustification] = useState('');
  const [intakeFilename, setIntakeFilename] = useState('');
  const [intakeSha256, setIntakeSha256] = useState('');
  const [slaPriority, setSlaPriority] = useState('HIGH');

  // Live 1-second TTL ticker
  const [tickNow, setTickNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setTickNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const loadCases = async () => {
    setLoading(true);
    try {
      const data = await api.getCaseExceptionsQueue();
      setCasesQueue(data || []);
      if (data?.length > 0) {
        const nextSel = selectedExc
          ? data.find((x) => x.id === selectedExc.id) || data.find((x) => x.status === 'EXCEPTION_ACTIVE' || x.status === 'IN_APPROVAL') || data[0]
          : data.find((x) => x.status === 'EXCEPTION_ACTIVE' || x.status === 'IN_APPROVAL') || data[0];
        setSelectedExc(nextSel);
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to load exception cases.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCases();
  }, []);

  const handleEvaluateCase = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    try {
      const res = await api.evaluateCaseRules({
        case_id: evalForm.case_id,
        decision_area_id: String(evalForm.decision_area_id),
        requested_amount: evalForm.requested_amount ? Number(evalForm.requested_amount) : null,
        currency: evalForm.currency,
        policy_conflict_reason: evalForm.policy_conflict_reason || null,
      });
      setEvalResult(res);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Rule evaluation failed.' });
    }
  };

  const handleEvidenceUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.uploadExceptionEvidence(file);
      setIntakeFilename(res.filename);
      setIntakeSha256(res.evidence_sha256);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Upload failed.' });
    }
  };

  const handleSubmitIntake = async (e) => {
    e.preventDefault();
    if (!evalResult?.primary_breach_reason) return;
    setFeedback({ type: '', text: '' });
    try {
      const created = await api.intakeCaseException({
        case_id: evalResult.case_id,
        decision_area_id: evalResult.decision_area_id,
        breach_reason: evalResult.primary_breach_reason,
        breach_details: evalResult.breach_details,
        requested_amount: evalForm.requested_amount ? Number(evalForm.requested_amount) : null,
        currency: evalForm.currency,
        justification: intakeJustification,
        evidence_filename: intakeFilename || null,
        evidence_sha256: intakeSha256 || null,
        sla_priority: slaPriority,
      });
      setFeedback({ type: 'success', text: `Exception ${created.id} submitted to DOA Admin Triage Queue (${created.status}).` });
      setEvalResult(null);
      setIntakeJustification('');
      await loadCases();
      setSelectedExc(created);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to submit exception intake.' });
    }
  };

  const handleExecuteNextStep = async () => {
    if (!selectedExc) return;
    setExecuting(true);
    setFeedback({ type: '', text: '' });
    try {
      const updated = await api.executeCaseExceptionStep(selectedExc.id, stepComment);
      setStepComment('');
      setFeedback({
        type: 'success',
        text:
          updated.status === 'CONSUMED'
            ? `Final Approval completed! Exception ${updated.id} is now CONSUMED.`
            : `Step completed. Next step index: ${updated.current_step_index + 1}.`,
      });
      await loadCases();
      setSelectedExc(updated);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Step execution failed.' });
    } finally {
      setExecuting(false);
    }
  };

  const liveRemainingSeconds = selectedExc?.ttl_expires_at
    ? Math.max(0, Math.floor((new Date(selectedExc.ttl_expires_at).getTime() - tickNow) / 1000))
    : null;

  const isRouteActive = selectedExc && ['EXCEPTION_ACTIVE', 'IN_APPROVAL'].includes(selectedExc.status);
  const currentStep =
    isRouteActive && selectedExc.override_chain?.[selectedExc.current_step_index]
      ? selectedExc.override_chain[selectedExc.current_step_index]
      : null;

  const canCurrentUserExecuteStep =
    currentStep &&
    currentUser &&
    ((currentStep.user_id && currentStep.user_id === currentUser.id) ||
      (currentStep.user_email && currentStep.user_email.toLowerCase() === currentUser.email?.toLowerCase()));

  return (
    <div className="space-y-6">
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

      {/* Stage 1: Case Rule Evaluator & Intake */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-sm font-black text-slate-900">
              Stage 1: Case Rule Evaluation &amp; Exception Intake
            </h3>
            <p className="text-xs text-slate-500">
              Evaluate an out-of-policy request against the Master DOA Matrix and raise a single-case Exception Ticket when halted.
            </p>
          </div>
          <button
            type="button"
            onClick={loadCases}
            className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-bold flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Cases
          </button>
        </div>

        <form onSubmit={handleEvaluateCase} className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end text-xs">
          <div>
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Case ID</label>
            <input
              type="text"
              value={evalForm.case_id}
              onChange={(e) => setEvalForm((p) => ({ ...p, case_id: e.target.value }))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 font-mono font-bold"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Target DOA Decision Area</label>
            <select
              value={evalForm.decision_area_id}
              onChange={(e) => setEvalForm((p) => ({ ...p, decision_area_id: e.target.value }))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            >
              {(doaRecords.length > 0 ? doaRecords.slice(0, 30) : [{ id: '225', decisionArea: 'Approve increase or reduction of share capital' }]).map((d) => (
                <option key={d.id} value={d.id}>
                  #{d.id} — {d.decisionArea || d.decision_area} ({d.regulatory === 'Y' ? 'Reg Y' : 'Reg N'})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Amount ({evalForm.currency})</label>
            <input
              type="number"
              value={evalForm.requested_amount}
              onChange={(e) => setEvalForm((p) => ({ ...p, requested_amount: e.target.value }))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 font-bold"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-bold flex items-center justify-center gap-1.5"
          >
            <PlayCircle className="h-3.5 w-3.5" /> Evaluate Rule
          </button>
        </form>

        {evalResult && (
          <div
            className={`p-4 rounded-xl border space-y-3 text-xs ${
              evalResult.breach_detected ? 'bg-amber-50 border-amber-200' : 'bg-emerald-50 border-emerald-200'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-black text-slate-900 flex items-center gap-2">
                {evalResult.breach_detected ? (
                  <>
                    <AlertOctagon className="h-4 w-4 text-amber-600" />
                    <span>Standard DOA Halted: {evalResult.breach_reasons.join(', ')}</span>
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    <span>Within Baseline DOA Thresholds — Standard Route Permitted</span>
                  </>
                )}
              </div>
              <span className="font-bold text-slate-600">
                Regulatory Lock: {evalResult.regulatory_mandated}
              </span>
            </div>

            {evalResult.breach_detected && !evalResult.active_exception_id && (
              <form onSubmit={handleSubmitIntake} className="space-y-3 pt-2 border-t border-amber-200">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <select
                    value={slaPriority}
                    onChange={(e) => setSlaPriority(e.target.value)}
                    className="px-3 py-2 rounded-lg border border-amber-300 bg-white font-bold"
                  >
                    <option value="CRITICAL">SLA Priority: CRITICAL</option>
                    <option value="HIGH">SLA Priority: HIGH</option>
                    <option value="NORMAL">SLA Priority: NORMAL</option>
                  </select>
                  <label className="px-3 py-2 bg-white border border-amber-300 rounded-lg cursor-pointer flex items-center gap-2 font-semibold">
                    <Upload className="h-3.5 w-3.5 text-amber-600" />
                    <span className="truncate">{intakeFilename || 'Attach Evidence (SHA-256)'}</span>
                    <input type="file" className="hidden" onChange={handleEvidenceUpload} />
                  </label>
                  <span className="text-[10px] font-mono text-slate-500 self-center truncate">
                    {intakeSha256 ? `SHA-256: ${intakeSha256}` : 'Optional file hash at intake'}
                  </span>
                </div>
                <textarea
                  required
                  rows={2}
                  value={intakeJustification}
                  onChange={(e) => setIntakeJustification(e.target.value)}
                  placeholder="Provide business justification for single-case DOA exception intake..."
                  className="w-full p-2.5 rounded-lg border border-amber-300 bg-white"
                />
                <button
                  type="submit"
                  className="px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-lg font-black flex items-center gap-1.5"
                >
                  <Send className="h-3.5 w-3.5" /> Submit Exception Request to DOA Admin Triage
                </button>
              </form>
            )}
          </div>
        )}
      </div>

      {/* Stage 5 & 6: Runtime Case Execution & "EXCEPTION ROUTE ACTIVE" Banner */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl shadow-sm flex flex-col h-[500px] overflow-hidden">
          <div className="p-4 border-b border-slate-200 bg-slate-50 text-xs font-black uppercase tracking-wider text-slate-800">
            Single-Case Exception Tracker ({casesQueue.length})
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
            {casesQueue.map((c) => (
              <div
                key={c.id}
                onClick={() => setSelectedExc(c)}
                className={`p-4 cursor-pointer transition-colors ${
                  selectedExc?.id === c.id ? 'bg-indigo-50/70 border-l-4 border-indigo-600' : 'hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between text-xs mb-1">
                  <span className="font-mono font-black text-indigo-800">{c.case_id} ({c.id})</span>
                  <span className="px-2 py-0.5 rounded-full text-[9px] font-extrabold bg-slate-100 text-slate-800">
                    {c.status.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="text-xs font-bold text-slate-800 line-clamp-1">
                  {c.decision_area_title || `DOA #${c.decision_area_id}`}
                </div>
                <div className="text-[10px] text-slate-500 mt-1">{c.breach_reason}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl shadow-sm p-6 h-[500px] overflow-y-auto space-y-5">
          {!selectedExc ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-400">
              Select an exception case to inspect runtime resolution and sequential sign-off.
            </div>
          ) : (
            <>
              {/* Prominent EXCEPTION ROUTE ACTIVE Banner */}
              {isRouteActive && (
                <div className="p-4 rounded-2xl bg-gradient-to-r from-amber-500 via-orange-500 to-rose-600 text-white shadow-md space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-black text-sm tracking-wide uppercase">
                      <ShieldAlert className="h-5 w-5" />
                      <span>EXCEPTION ROUTE ACTIVE</span>
                    </div>
                    <div className="px-3 py-1 bg-black/25 rounded-lg font-mono text-xs font-black flex items-center gap-1.5">
                      <Clock className="h-3.5 w-3.5" />
                      <span>TTL: {formatCountdown(liveRemainingSeconds)}</span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-amber-50">
                    <span>
                      Checker Stamp: <strong>{selectedExc.checker_email}</strong> &bull; {selectedExc.breach_reason}
                    </span>
                    <span className="font-mono text-[11px]">Case {selectedExc.case_id} / {selectedExc.id}</span>
                  </div>
                </div>
              )}

              {selectedExc.status === 'EXPIRED' && (
                <div className="p-4 rounded-xl bg-rose-50 border border-rose-300 text-rose-900 text-xs font-bold flex items-center gap-2">
                  <Clock className="h-4 w-4 text-rose-600" />
                  <span>EXCEPTION EXPIRED — TTL elapsed. Approval progression halted.</span>
                </div>
              )}

              {selectedExc.status === 'CONSUMED' && (
                <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-300 text-emerald-950 text-xs space-y-2">
                  <div className="font-black flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-600" />
                    <span>EXCEPTION CONSUMED — Final Approver (A) Sign-Off Completed</span>
                  </div>
                  {selectedExc.post_audit_tasks?.length > 0 && (
                    <div className="text-[11px] bg-white p-2.5 rounded-lg border border-emerald-200">
                      Post-Facto Tasks Queued: {selectedExc.post_audit_tasks.map((t) => `${t.task_type} (${t.code})`).join(', ')}
                    </div>
                  )}
                </div>
              )}

              {/* Sequential Execution Steps */}
              <div className="space-y-2.5">
                <h4 className="text-xs font-black uppercase tracking-wider text-slate-700">
                  Sequential Execution Progress (P &rarr; R &rarr; E &rarr; A &rarr; Y/N)
                </h4>
                {(selectedExc.override_chain || []).length === 0 ? (
                  <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-500">
                    Awaiting DOA Admin (Maker) route configuration in Admin Triage Queue.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {selectedExc.override_chain.map((st, idx) => {
                      const isCurrent = isRouteActive && idx === selectedExc.current_step_index;
                      return (
                        <div
                          key={idx}
                          className={`p-3 rounded-xl border flex items-center justify-between text-xs ${
                            st.completed
                              ? 'bg-emerald-50 border-emerald-200'
                              : isCurrent
                              ? 'bg-amber-50 border-amber-300 ring-2 ring-amber-400/30'
                              : 'bg-slate-50 border-slate-200'
                          }`}
                        >
                          <div className="flex items-center gap-3">
                            <span className="h-7 w-7 rounded-lg bg-slate-900 text-white font-black flex items-center justify-center">
                              {st.code}
                            </span>
                            <div>
                              <div className="font-bold text-slate-900">
                                {st.user_name || st.body} ({st.tier_name})
                              </div>
                              <div className="text-[11px] text-slate-500">{st.user_email || st.body}</div>
                            </div>
                          </div>
                          <div>
                            {st.completed ? (
                              <span className="px-2.5 py-1 bg-emerald-100 text-emerald-800 rounded-lg font-bold text-[10px]">
                                SIGNED OFF
                              </span>
                            ) : isCurrent ? (
                              <span className="px-2.5 py-1 bg-amber-200 text-amber-950 rounded-lg font-black text-[10px]">
                                AWAITING ACTION
                              </span>
                            ) : (
                              <span className="text-[10px] font-semibold text-slate-400">QUEUED</span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Active Step Sign-off Box */}
              {isRouteActive && currentStep && (
                <div className="pt-3 border-t border-slate-200 space-y-2.5">
                  {canCurrentUserExecuteStep ? (
                    <>
                      <input
                        type="text"
                        value={stepComment}
                        onChange={(e) => setStepComment(e.target.value)}
                        placeholder={`Add ${currentStep.code} sign-off comment for ${selectedExc.case_id}...`}
                        className="w-full text-xs px-3 py-2 rounded-lg border border-slate-300"
                      />
                      <button
                        type="button"
                        disabled={executing}
                        onClick={handleExecuteNextStep}
                        className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-black flex items-center gap-2"
                      >
                        <CheckCircle2 className="h-4 w-4" />
                        <span>Complete Step {currentStep.step} ({currentStep.code}) Sign-Off</span>
                      </button>
                    </>
                  ) : (
                    <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-600 flex items-center gap-2">
                      <Lock className="h-4 w-4 text-slate-400" />
                      <span>
                        Next sequential step ({currentStep.code}) is assigned exclusively to <strong>{currentStep.user_email}</strong>.
                      </span>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
