import React, { useMemo } from 'react';

const FUNCTION_DOT = {
  Finance: 'bg-[#1D4ED8]',
  Risk: 'bg-[#6D28D9]',
};

export default function SubprocessScopeChart({
  records,
  selectedFunction,
  selectedRegulated,
  selectedSubprocess,
  onSelectSubprocess,
}) {
  // Always keep all 8 subprocesses visible in equalized rows
  const rows = useMemo(() => {
    const map = new Map();
    for (const r of records) {
      const key = `${r.function}::${r.subprocess}`;
      if (!map.has(key)) {
        map.set(key, {
          key,
          fn: r.function,
          subprocess: r.subprocess,
          yesCount: 0,
          noCount: 0,
          total: 0,
        });
      }
      const entry = map.get(key);
      if (r.regulated === 'Yes') entry.yesCount += 1;
      else entry.noCount += 1;
      entry.total += 1;
    }
    return Array.from(map.values());
  }, [records]);

  const maxTotal = useMemo(
    () => Math.max(1, ...rows.map((r) => r.total)),
    [rows]
  );

  return (
    <div className="bg-white/88 backdrop-blur-md border border-[#BAE6FD] rounded-[14px] p-3 shadow-xs flex-1 flex flex-col justify-between">
      {/* Header */}
      <div className="flex items-center justify-between gap-2 mb-2">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-800">
          Subprocess
        </span>
        <div className="flex items-center gap-3 text-[11px] font-semibold text-slate-700">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[2px] bg-[#0D9488]" /> Yes
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[2px] bg-[#0284C7]" /> No
          </span>
        </div>
      </div>

      {/* All 8 Subprocesses with Equalized Vertical Spacing */}
      <div className="flex-1 flex flex-col justify-between gap-1">
        {rows.map((row) => {
          const fnInScope = selectedFunction === 'All' || row.fn === selectedFunction;
          const inScopeCount =
            !fnInScope
              ? 0
              : selectedRegulated === 'Yes'
              ? row.yesCount
              : selectedRegulated === 'No'
              ? row.noCount
              : row.total;

          const rowOpacity = fnInScope ? 1 : 0.25;
          const isSelected = selectedSubprocess === row.subprocess;
          const barWidthPct = Math.max(18, Math.round((row.total / maxTotal) * 84));
          const yesShare = row.total > 0 ? (row.yesCount / row.total) * 100 : 0;
          const noShare = row.total > 0 ? (row.noCount / row.total) * 100 : 0;

          const yesOpacity = selectedRegulated === 'No' ? 0.22 : 1;
          const noOpacity = selectedRegulated === 'Yes' ? 0.22 : 1;

          return (
            <button
              key={row.key}
              type="button"
              onClick={() => onSelectSubprocess(row)}
              style={{ opacity: rowOpacity }}
              className={`w-full grid grid-cols-12 items-center gap-2 text-left rounded-lg px-2 py-1.5 transition-all duration-200 cursor-pointer ${
                isSelected
                  ? 'bg-sky-50 ring-1 ring-sky-400'
                  : fnInScope
                  ? 'hover:bg-sky-50/70'
                  : 'hover:bg-slate-50/40'
              }`}
            >
              {/* Left Category Label */}
              <div className="col-span-5 flex items-center gap-2 min-w-0 pr-1">
                <span
                  className={`w-2 h-2 rounded-full shrink-0 ${
                    FUNCTION_DOT[row.fn] || 'bg-slate-400'
                  }`}
                />
                <span className="text-xs font-semibold text-[#0F172A] leading-snug">
                  {row.subprocess}
                </span>
              </div>

              {/* Right Power BI Dimension Stacked Bar (No gray background grid) */}
              <div className="col-span-7 flex items-center min-w-0">
                <div
                  style={{ width: `${barWidthPct}%` }}
                  className="h-[22px] min-w-[28px] flex rounded-[3px] overflow-hidden transition-all duration-300 shadow-2xs"
                >
                  {row.yesCount > 0 && (
                    <div
                      style={{ width: `${yesShare}%`, opacity: yesOpacity }}
                      className={`h-full bg-[#0D9488] transition-all duration-250 flex items-center justify-center text-[10px] font-bold text-white ${
                        selectedRegulated === 'Yes' && fnInScope
                          ? 'ring-1 ring-inset ring-white/80 brightness-110'
                          : ''
                      }`}
                    >
                      {row.yesCount >= 2 ? row.yesCount : ''}
                    </div>
                  )}
                  {row.noCount > 0 && (
                    <div
                      style={{ width: `${noShare}%`, opacity: noOpacity }}
                      className={`h-full bg-[#0284C7] transition-all duration-250 flex items-center justify-center text-[10px] font-bold text-white ${
                        selectedRegulated === 'No' && fnInScope
                          ? 'ring-1 ring-inset ring-white/80 brightness-110'
                          : ''
                      }`}
                    >
                      {row.noCount >= 2 ? row.noCount : ''}
                    </div>
                  )}
                </div>

                <span className="ml-2 text-[11px] font-bold text-slate-700 font-mono shrink-0">
                  {inScopeCount} / {row.total}
                </span>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
