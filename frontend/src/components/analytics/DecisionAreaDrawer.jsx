import React from 'react';
import { X, ShieldCheck, ArrowRight, FileText } from 'lucide-react';
import { getRoleBadgeStyle } from '../../data/doaAnalyticsData';

export default function DecisionAreaDrawer({
  isOpen,
  onClose,
  records,
  selectedFunction,
  selectedRegulated,
  selectedSubprocess,
}) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/45 backdrop-blur-xs animate-fade-in">
      <div className="w-full max-w-xl bg-white h-full shadow-2xl border-l border-sky-200 flex flex-col">
        {/* Drawer Header */}
        <div className="px-5 py-4 bg-[#0F172A] text-white flex items-start justify-between gap-3">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wider text-cyan-300">
              Decision Area Explorer • {selectedFunction === 'All' ? 'All Functions' : selectedFunction}
              {selectedRegulated !== 'All' ? ` • Regulated: ${selectedRegulated}` : ''}
            </div>
            <h3 className="text-sm sm:text-base font-bold mt-0.5">
              {selectedSubprocess || 'All Subprocesses'} ({records.length})
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
            title="Close drawer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-slate-50/70">
          {records.length === 0 ? (
            <div className="text-center py-12 text-xs text-slate-500">
              No Decision Areas match this filter scope.
            </div>
          ) : (
            records.map((rec) => {
              // Display authority chain in governance flow order: P -> R -> E -> A -> Y/N
              const orderedChain = [...(rec.authorities || [])].reverse();
              return (
                <div
                  key={rec.id}
                  className="bg-white border border-sky-100 rounded-xl p-3.5 shadow-2xs space-y-2.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                        DOA #{rec.id}
                      </span>
                      <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200">
                        {rec.function} • {rec.keyStatus}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded border ${
                          rec.regulated === 'Yes'
                            ? 'bg-teal-50 text-teal-700 border-teal-200'
                            : 'bg-slate-50 text-slate-600 border-slate-200'
                        }`}
                      >
                        <ShieldCheck className="w-3 h-3" />
                        Regulated: {rec.regulated}
                      </span>
                    </div>
                  </div>

                  <p className="text-xs sm:text-sm font-semibold text-slate-900 leading-snug">
                    {rec.decisionArea}
                  </p>

                  {/* Authority Chain (P -> R -> E -> A) */}
                  {orderedChain.length > 0 && (
                    <div className="pt-1">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-1.5">
                        Governance Authority Chain (P → R → E → A)
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {orderedChain.map((step, idx) => {
                          const badge = getRoleBadgeStyle(step.code);
                          return (
                            <React.Fragment key={`${rec.id}-${idx}`}>
                              <span
                                title={`${step.bodyFull} — ${step.roleLabel}`}
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold border ${badge.bg} ${badge.text} ${badge.border}`}
                              >
                                <span>{step.body}</span>
                                <span className="opacity-75">({step.code})</span>
                              </span>
                              {idx < orderedChain.length - 1 && (
                                <ArrowRight className="w-3 h-3 text-slate-400 shrink-0" />
                              )}
                            </React.Fragment>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Regulatory Comments / Footnotes */}
                  {rec.comments && (
                    <div className="pt-2 border-t border-slate-100 flex items-start gap-1.5 text-[11px] text-slate-600 leading-relaxed">
                      <FileText className="w-3.5 h-3.5 text-teal-600 shrink-0 mt-0.5" />
                      <span>{rec.comments}</span>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
