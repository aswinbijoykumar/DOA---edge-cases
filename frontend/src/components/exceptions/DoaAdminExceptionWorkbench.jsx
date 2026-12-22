import React, { useState, useEffect, useMemo } from 'react';
import {
  AlertOctagon,
  Clock,
  FileCheck2,
  Lock,
  Plus,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  AlertTriangle,
  CheckCircle2,
  ArrowRight,
} from 'lucide-react';
import { api } from '../../services/api';

const BREACH_REASONS = [
  { value: 'THRESHOLD_EXCEEDED', label: 'THRESHOLD_EXCEEDED — Monetary Cap Breach' },
  { value: 'APPROVER_UNAVAILABLE', label: 'APPROVER_UNAVAILABLE — Approver OOO / Vacant' },
  { value: 'EMERGENCY_CONTINGENCY', label: 'EMERGENCY_CONTINGENCY — Emergency Contingency' },
  { value: 'ENTITY_CARVEOUT', label: 'ENTITY_CARVEOUT — Cross-Entity Carveout' },
];

const AUTHORITY_CODES = [
  { code: 'P', label: 'P — Propose' },
  { code: 'R', label: 'R — Review / Recommend' },
  { code: 'E', label: 'E — Endorse' },
  { code: 'A', label: 'A — Approve (Final)' },
  { code: 'Y', label: 'Y — Ratify (Post-Facto)' },
  { code: 'N', label: 'N — Notify (Statutory)' },
];

export default function DoaAdminExceptionWorkbench({ currentUser, onRefreshStats }) {
  const [queue, setQueue] = useState([]);
  const [candidates, setCandidates] = useState([]);
  const [tiers, setTiers] = useState([]);
  const [selectedExc, setSelectedExc] = useState(null);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState({ type: '', text: '' });

  // Maker Draft Builder State
  const [breachReason, setBreachReason] = useState('THRESHOLD_EXCEEDED');
  const [justification, setJustification] = useState('');
  const [ttlHours, setTtlHours] = useState(48);
  const [evidenceFilename, setEvidenceFilename] = useState('');
  const [evidenceSha256, setEvidenceSha256] = useState('');
  const [overrideSteps, setOverrideSteps] = useState([]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [qData, cData, tData] = await Promise.all([
        api.getCaseExceptionsQueue(),
        api.getEligibleCandidates(),
        api.getGovernanceTiers(),
      ]);
      setQueue(qData || []);
      setCandidates(cData || []);
      setTiers(tData || []);
      if (qData?.length > 0) {
        const nextSel = selectedExc ? qData.find((x) => x.id === selectedExc.id) || qData[0] : qData[0];
        selectExceptionItem(nextSel, cData || []);
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to load exception triage queue.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const selectExceptionItem = (item, candList = candidates) => {
    setSelectedExc(item);
    if (!item) return;
    setBreachReason(item.breach_reason || 'THRESHOLD_EXCEEDED');
    setJustification(item.justification || '');
    setTtlHours(item.ttl_hours || 48);
    setEvidenceFilename(item.evidence_filename || '');
    setEvidenceSha256(item.evidence_sha256 || '');

    if (item.override_chain && item.override_chain.length > 0) {
      setOverrideSteps(
        item.override_chain.map((s, idx) => ({
          step: idx + 1,
          code: s.code,
          user_id: s.user_id || '',
          user_email: s.user_email || '',
          body: s.body || '',
          tier_code: s.tier_code || 'C_LEVEL',
        }))
      );
    } else if (item.baseline_chain && item.baseline_chain.length > 0) {
      // Pre-populate editable override steps from baseline chain using eligible business candidates
      const pCand = candList.find((u) => u.persona_type === 'PROCESS_OWNER' || u.persona_type === 'FRONTEND_USER') || candList[0];
      const rCand = candList.find((u) => u.persona_type === 'REVIEWER') || candList[0];
      const eCand = candList.find((u) => u.persona_type === 'DEPT_OWNER' || u.persona_type === 'AUTHORITY_OWNER') || candList[0];
      const aCand = candList.find((u) => u.persona_type === 'APPROVER') || candList[0];

      setOverrideSteps(
        item.baseline_chain.map((b, idx) => {
          const picked =
            b.code === 'P' ? pCand :
            b.code === 'R' ? rCand :
            b.code === 'E' ? eCand :
            b.code === 'A' ? aCand : null;
          return {
            step: idx + 1,
            code: b.code,
            user_id: picked ? picked.id : '',
            user_email: picked ? picked.email : '',
            body: b.body || (picked ? picked.designation : ''),
            tier_code: b.tier_code || 'C_LEVEL',
          };
        })
      );
    } else {
      setOverrideSteps([]);
    }
  };

  const baselineMaxARank = useMemo(() => {
    if (!selectedExc?.baseline_chain) return 0;
    const aSteps = selectedExc.baseline_chain.filter((s) => s.code === 'A');
    return aSteps.reduce((max, s) => Math.max(max, s.tier_rank || 0), 0);
  }, [selectedExc]);

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFeedback({ type: '', text: '' });
    try {
      const res = await api.uploadExceptionEvidence(file);
      setEvidenceFilename(res.filename);
      setEvidenceSha256(res.evidence_sha256);
      setFeedback({ type: 'success', text: `Uploaded "${res.filename}" • SHA-256 verified (${res.evidence_sha256.slice(0, 16)}...)` });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Evidence upload failed.' });
    }
  };

  const handleAddStep = () => {
    setOverrideSteps((prev) => [
      ...prev,
      {
        step: prev.length + 1,
        code: 'E',
        user_id: candidates[0]?.id || '',
        user_email: candidates[0]?.email || '',
        body: 'Executive Committee (ExCom)',
        tier_code: 'EXCOM',
      },
    ]);
  };

  const handleUpdateStep = (index, field, val) => {
    setOverrideSteps((prev) =>
      prev.map((st, idx) => {
        if (idx !== index) return st;
        if (field === 'user_id') {
          const cand = candidates.find((c) => String(c.id) === String(val));
          return {
            ...st,
            user_id: cand ? cand.id : val,
            user_email: cand ? cand.email : '',
          };
        }
        if (field === 'tier_code') {
          const t = tiers.find((tr) => tr.tier_code === val);
          return {
            ...st,
            tier_code: val,
            body: t ? t.tier_name : st.body,
          };
        }
        return { ...st, [field]: val };
      })
    );
  };

  const handleRemoveStep = (index) => {
    setOverrideSteps((prev) => prev.filter((_, idx) => idx !== index).map((s, idx) => ({ ...s, step: idx + 1 })));
  };

  const handleSubmitDraft = async (e) => {
    e.preventDefault();
    if (!selectedExc) return;
    setSubmitting(true);
    setFeedback({ type: '', text: '' });
    try {
      const payload = {
        breach_reason: breachReason,
        justification,
        evidence_filename: evidenceFilename || 'Supporting_Exception_Evidence.pdf',
        evidence_sha256: evidenceSha256,
        ttl_hours: Number(ttlHours),
        override_chain: overrideSteps.map((s, idx) => ({
          step: idx + 1,
          code: s.code,
          user_id: s.user_id ? Number(s.user_id) : null,
          user_email: s.user_email || null,
          body: s.body,
          tier_code: s.tier_code,
        })),
      };
      const updated = await api.submitMakerDraft(selectedExc.id, payload);
      setFeedback({ type: 'success', text: `Exception ${updated.id} drafted and routed to Governance Admin (PENDING_CHECKER).` });
      await loadData();
      if (onRefreshStats) onRefreshStats();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Guardrail validation rejected this draft.' });
    } finally {
      setSubmitting(false);
    }
  };

  const filteredQueue = queue.filter((q) => {
    if (statusFilter === 'ALL') return true;
    return q.status === statusFilter;
  });

  const canMakerDraft = selectedExc && ['ADMIN_TRIAGE', 'EXCEPTION_REQUESTED', 'REJECTED'].includes(selectedExc.status);

  return (
    <div className="space-y-4">
      {/* Top Action Bar */}
      <div className="flex items-center justify-end">
        <button
          type="button"
          onClick={loadData}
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

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Triage Queue sorted by SLA Urgency */}
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl shadow-sm flex flex-col h-[700px] overflow-hidden">
          <div className="p-4 border-b border-slate-200 bg-slate-50 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-black text-slate-800 uppercase tracking-wider">
                SLA Exception Queue ({filteredQueue.length})
              </span>
            </div>
            <div className="flex flex-wrap gap-1">
              {['ALL', 'ADMIN_TRIAGE', 'PENDING_CHECKER', 'EXCEPTION_ACTIVE', 'EXPIRED'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`px-2 py-1 rounded-md text-[10px] font-bold transition-colors ${
                    statusFilter === st ? 'bg-teal-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {st.replace(/_/g, ' ')}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
            {loading ? (
              <div className="p-8 text-center text-xs text-slate-400">Loading SLA queue...</div>
            ) : filteredQueue.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">No case exceptions in queue.</div>
            ) : (
              filteredQueue.map((item) => {
                const isSel = selectedExc?.id === item.id;
                return (
                  <div
                    key={item.id}
                    onClick={() => selectExceptionItem(item)}
                    className={`p-4 cursor-pointer transition-colors ${
                      isSel ? 'bg-teal-50/70 border-l-4 border-teal-600' : 'hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-xs font-black text-teal-800">{item.id}</span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[9px] font-black uppercase ${
                            item.sla_priority === 'CRITICAL'
                              ? 'bg-rose-100 text-rose-800 border border-rose-200'
                              : item.sla_priority === 'HIGH'
                              ? 'bg-amber-100 text-amber-800 border border-amber-200'
                              : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {item.sla_priority}
                        </span>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[9px] font-extrabold uppercase ${
                          item.status === 'EXCEPTION_ACTIVE' || item.status === 'IN_APPROVAL'
                            ? 'bg-emerald-100 text-emerald-800'
                            : item.status === 'PENDING_CHECKER'
                            ? 'bg-indigo-100 text-indigo-800'
                            : item.status === 'ADMIN_TRIAGE'
                            ? 'bg-amber-100 text-amber-800'
                            : item.status === 'CONSUMED'
                            ? 'bg-blue-100 text-blue-800'
                            : 'bg-rose-100 text-rose-800'
                        }`}
                      >
                        {item.status.replace(/_/g, ' ')}
                      </span>
                    </div>

                    <div className="text-xs font-bold text-slate-900 line-clamp-1">
                      {item.decision_area_title || `DOA #${item.decision_area_id}`}
                    </div>
                    <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                      <span>Case: <strong>{item.case_id}</strong></span>
                      <span>{item.requester_email}</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right: Baseline vs Override Route Configurator */}
        <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl shadow-sm p-6 h-[700px] overflow-y-auto">
          {!selectedExc ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-400">
              Select an exception ticket from the triage queue.
            </div>
          ) : (
            <form onSubmit={handleSubmitDraft} className="space-y-5">
              {/* Top Summary */}
              <div className="border-b border-slate-100 pb-4">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-black text-teal-700">{selectedExc.id}</span>
                  <span className="text-xs text-slate-400">&bull;</span>
                  <span className="text-xs font-bold text-slate-700">Case {selectedExc.case_id}</span>
                  <span className="text-xs text-slate-400">&bull;</span>
                  <span className="text-xs text-slate-500">Rule #{selectedExc.decision_area_id}</span>
                </div>
                <h3 className="text-base font-black text-slate-900 mt-1">
                  {selectedExc.decision_area_title || `Decision Area #${selectedExc.decision_area_id}`}
                </h3>
              </div>

              {/* Baseline DOA Chain Reference */}
              <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-2">
                <span className="block text-[11px] font-black uppercase tracking-wider text-slate-700">
                  Baseline Master DOA Chain
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  {(selectedExc.baseline_chain || []).map((b, i) => (
                    <React.Fragment key={i}>
                      <span
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border ${
                          b.locked_by_regulation
                            ? 'bg-rose-50 border-rose-200 text-rose-800'
                            : 'bg-white border-slate-200 text-slate-700'
                        }`}
                      >
                        {b.locked_by_regulation && <Lock className="inline h-3 w-3 mr-1 text-rose-500" />}
                        {b.body} ({b.raw_code || b.code})
                      </span>
                      {i < selectedExc.baseline_chain.length - 1 && <ArrowRight className="h-3 w-3 text-slate-400" />}
                    </React.Fragment>
                  ))}
                </div>
              </div>

              {/* Guardrail 4: Breach Tag, Justification & Evidence SHA-256 + TTL */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1">
                    Structured Breach Tag *
                  </label>
                  <select
                    disabled={!canMakerDraft}
                    value={breachReason}
                    onChange={(e) => setBreachReason(e.target.value)}
                    className="w-full text-xs font-semibold px-3 py-2 rounded-lg border border-slate-300 bg-white disabled:bg-slate-100"
                  >
                    {BREACH_REASONS.map((br) => (
                      <option key={br.value} value={br.value}>{br.label}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1">
                    TTL Expiry Window (1–72 Hours, Default 48h) *
                  </label>
                  <div className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-teal-600 shrink-0" />
                    <input
                      type="number"
                      min={1}
                      max={72}
                      disabled={!canMakerDraft}
                      value={ttlHours}
                      onChange={(e) => setTtlHours(e.target.value)}
                      className="w-24 text-xs font-bold px-3 py-2 rounded-lg border border-slate-300 disabled:bg-slate-100"
                    />
                    <span className="text-xs text-slate-500">hours from Checker activation</span>
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1">
                  Business Justification *
                </label>
                <textarea
                  rows={2}
                  disabled={!canMakerDraft}
                  value={justification}
                  onChange={(e) => setJustification(e.target.value)}
                  className="w-full text-xs p-3 rounded-lg border border-slate-300 disabled:bg-slate-100"
                  placeholder="Document business necessity and why baseline DOA cannot accommodate this single case..."
                />
              </div>

              {/* Supporting Evidence Upload */}
              <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                    <FileCheck2 className="h-3.5 w-3.5 text-teal-600" />
                    Supporting Evidence Document
                  </span>
                  {canMakerDraft && (
                    <label className="px-3 py-1 bg-white hover:bg-slate-100 border border-slate-300 rounded-lg text-[11px] font-bold text-slate-700 cursor-pointer flex items-center gap-1.5">
                      <Upload className="h-3.5 w-3.5 text-teal-600" />
                      <span>Upload Supporting File</span>
                      <input type="file" className="hidden" onChange={handleFileUpload} />
                    </label>
                  )}
                </div>
                <input
                  type="text"
                  disabled={!canMakerDraft}
                  value={evidenceFilename}
                  onChange={(e) => setEvidenceFilename(e.target.value)}
                  placeholder="Filename (e.g. Executive_Waiver.pdf)"
                  className="w-full text-xs px-2.5 py-1.5 rounded border border-slate-300 bg-white disabled:bg-slate-100"
                />
              </div>

              {/* Single-Case Override Route Builder (Business Candidates Only) */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-black uppercase tracking-wider text-slate-800">
                    Single-Case Override Chain
                  </span>
                  {canMakerDraft && (
                    <button
                      type="button"
                      onClick={handleAddStep}
                      className="px-2.5 py-1 bg-teal-50 hover:bg-teal-100 text-teal-700 border border-teal-200 rounded-lg text-[11px] font-bold flex items-center gap-1"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Step
                    </button>
                  )}
                </div>

                <div className="space-y-2">
                  {overrideSteps.map((st, idx) => {
                    const selectedTier = tiers.find((t) => t.tier_code === st.tier_code);
                    const isDownwardBlocked =
                      selectedExc.regulatory_mandated === 'Y' &&
                      st.code === 'A' &&
                      selectedTier &&
                      selectedTier.rank_order < baselineMaxARank;

                    return (
                      <div
                        key={idx}
                        className={`p-3 rounded-xl border grid grid-cols-12 gap-2 items-center ${
                          isDownwardBlocked ? 'bg-rose-50 border-rose-300' : 'bg-slate-50/70 border-slate-200'
                        }`}
                      >
                        <div className="col-span-2">
                          <select
                            disabled={!canMakerDraft}
                            value={st.code}
                            onChange={(e) => handleUpdateStep(idx, 'code', e.target.value)}
                            className="w-full text-xs font-bold px-2 py-1.5 rounded border border-slate-300 bg-white"
                          >
                            {AUTHORITY_CODES.map((ac) => (
                              <option key={ac.code} value={ac.code}>{ac.label}</option>
                            ))}
                          </select>
                        </div>

                        <div className="col-span-4">
                          <select
                            disabled={!canMakerDraft}
                            value={st.tier_code}
                            onChange={(e) => handleUpdateStep(idx, 'tier_code', e.target.value)}
                            className="w-full text-xs font-semibold px-2 py-1.5 rounded border border-slate-300 bg-white"
                          >
                            {tiers.map((t) => {
                              const lockDisable =
                                selectedExc.regulatory_mandated === 'Y' &&
                                st.code === 'A' &&
                                t.rank_order < baselineMaxARank;
                              return (
                                <option key={t.tier_code} value={t.tier_code} disabled={lockDisable}>
                                  {t.tier_name}{lockDisable ? ' [LOCKED]' : ''}
                                </option>
                              );
                            })}
                          </select>
                        </div>

                        <div className="col-span-5">
                          <select
                            disabled={!canMakerDraft}
                            value={st.user_id}
                            onChange={(e) => handleUpdateStep(idx, 'user_id', e.target.value)}
                            className="w-full text-xs font-medium px-2 py-1.5 rounded border border-slate-300 bg-white"
                          >
                            <option value="">-- External Regulator / Body --</option>
                            {candidates.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.full_name} ({c.persona_type})
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="col-span-1 flex justify-end">
                          {canMakerDraft && overrideSteps.length > 1 && (
                            <button
                              type="button"
                              onClick={() => handleRemoveStep(idx)}
                              className="p-1.5 text-slate-400 hover:text-rose-600 rounded"
                              title="Remove step"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Maker Footer */}
              <div className="pt-3 border-t border-slate-200 flex items-center justify-end gap-3">
                {canMakerDraft ? (
                  <button
                    type="submit"
                    disabled={submitting}
                    className="px-5 py-2.5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-black flex items-center gap-2 shadow-sm disabled:opacity-50"
                  >
                    <Send className="h-3.5 w-3.5" />
                    <span>{submitting ? 'Validating Guardrails...' : 'Submit Draft to Checker'}</span>
                  </button>
                ) : (
                  <span className="px-3 py-1.5 bg-indigo-50 border border-indigo-200 text-indigo-800 rounded-lg text-xs font-bold">
                    Current Status: {selectedExc.status}
                  </span>
                )}
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
