import React, { useMemo, useState } from 'react';

const CX = 130;
const CY = 130;
const INNER_R1 = 54;
const INNER_R2 = 76;
const OUTER_R1 = 80;
const OUTER_R2 = 102;

const FUNCTION_COLORS = {
  Finance: '#1D4ED8',
  Risk: '#6D28D9',
};

const REGULATED_COLORS = {
  Yes: '#0D9488',
  No: '#0284C7',
};

function describeDonutArc(cx, cy, rInner, rOuter, startAngle, endAngle) {
  const span = endAngle - startAngle;
  if (span <= 0.0001) return '';
  const safeEnd = span >= Math.PI * 2 ? startAngle + Math.PI * 1.9999 : endAngle;
  const largeArc = safeEnd - startAngle > Math.PI ? 1 : 0;

  const x1 = cx + rOuter * Math.cos(startAngle);
  const y1 = cy + rOuter * Math.sin(startAngle);
  const x2 = cx + rOuter * Math.cos(safeEnd);
  const y2 = cy + rOuter * Math.sin(safeEnd);

  const x3 = cx + rInner * Math.cos(safeEnd);
  const y3 = cy + rInner * Math.sin(safeEnd);
  const x4 = cx + rInner * Math.cos(startAngle);
  const y4 = cy + rInner * Math.sin(startAngle);

  return [
    `M ${x1.toFixed(2)} ${y1.toFixed(2)}`,
    `A ${rOuter} ${rOuter} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`,
    `L ${x3.toFixed(2)} ${y3.toFixed(2)}`,
    `A ${rInner} ${rInner} 0 ${largeArc} 0 ${x4.toFixed(2)} ${y4.toFixed(2)}`,
    'Z',
  ].join(' ');
}

export default function NestedDonutChart({
  records,
  selectedFunction,
  selectedRegulated,
  onSelectFunction,
  onSelectRegulated,
}) {
  const [hoveredSlice, setHoveredSlice] = useState(null);

  const { innerSlices, outerSlices, totalCount, centerMetric, centerLabel } = useMemo(() => {
    const total = records.length || 1;
    const gapRad = 0.025;
    let cursor = -Math.PI / 2;

    const functions = ['Finance', 'Risk'];
    const inner = [];
    const outer = [];

    for (const fn of functions) {
      const fnRecords = records.filter((r) => r.function === fn);
      if (fnRecords.length === 0) continue;

      const fnSpan = (fnRecords.length / total) * Math.PI * 2;
      const fnStart = cursor + gapRad / 2;
      const fnEnd = cursor + fnSpan - gapRad / 2;
      const fnMid = (fnStart + fnEnd) / 2;

      inner.push({
        id: fn,
        label: fn,
        count: fnRecords.length,
        pct: Math.round((fnRecords.length / total) * 100),
        color: FUNCTION_COLORS[fn] || '#1D4ED8',
        start: fnStart,
        end: fnEnd,
        mid: fnMid,
      });

      let outerCursor = fnStart;
      const innerSpan = fnEnd - fnStart;
      const subGap = 0.018;

      for (const reg of ['Yes', 'No']) {
        const regRecords = fnRecords.filter((r) => r.regulated === reg);
        if (regRecords.length === 0) continue;

        const segSpan = (regRecords.length / fnRecords.length) * innerSpan;
        const segStart = outerCursor + subGap / 2;
        const segEnd = outerCursor + segSpan - subGap / 2;
        const segMid = (segStart + segEnd) / 2;

        outer.push({
          id: `${fn}-${reg}`,
          fn,
          regulated: reg,
          label: `${fn} • ${reg === 'Yes' ? 'Regulated' : 'Non-Regulated'}`,
          count: regRecords.length,
          pct: Math.round((regRecords.length / total) * 100),
          fnPct: Math.round((regRecords.length / fnRecords.length) * 100),
          color: REGULATED_COLORS[reg],
          start: segStart,
          end: segEnd,
          mid: segMid,
          fnMid,
        });

        outerCursor += segSpan;
      }

      cursor += fnSpan;
    }

    // Dynamic Center KPI Readout
    let metric = records.length;
    let label = 'TOTAL DAs';

    if (selectedFunction !== 'All' && selectedRegulated === 'All') {
      const fnList = records.filter((r) => r.function === selectedFunction);
      metric = fnList.length;
      label = `${selectedFunction.toUpperCase()} DAs`;
    } else if (selectedFunction === 'All' && selectedRegulated !== 'All') {
      const regList = records.filter((r) => r.regulated === selectedRegulated);
      const pct = records.length > 0 ? Math.round((regList.length / records.length) * 100) : 0;
      metric = regList.length;
      label = `${selectedRegulated === 'Yes' ? 'REGULATED' : 'NON-REG'} (${pct}%)`;
    } else if (selectedFunction !== 'All' && selectedRegulated !== 'All') {
      const fnList = records.filter((r) => r.function === selectedFunction);
      const bothList = fnList.filter((r) => r.regulated === selectedRegulated);
      const pct = fnList.length > 0 ? Math.round((bothList.length / fnList.length) * 100) : 0;
      metric = bothList.length;
      label = `${selectedRegulated === 'Yes' ? 'REGULATED' : 'NON-REG'} (${pct}%)`;
    }

    return {
      innerSlices: inner,
      outerSlices: outer,
      totalCount: records.length,
      centerMetric: metric,
      centerLabel: label,
    };
  }, [records, selectedFunction, selectedRegulated]);

  const hasFn = selectedFunction !== 'All';
  const hasReg = selectedRegulated !== 'All';

  const getInnerTransformAndOpacity = (slice) => {
    let offset = 0;
    let opacity = 1;

    if (hasFn && !hasReg) {
      if (slice.id === selectedFunction) offset = 13;
      else opacity = 0.42;
    } else if (!hasFn && hasReg) {
      opacity = 0.72;
    } else if (hasFn && hasReg) {
      if (slice.id === selectedFunction) offset = 6;
      else opacity = 0.38;
    }

    const dx = offset * Math.cos(slice.mid);
    const dy = offset * Math.sin(slice.mid);
    return {
      transform: `translate(${dx.toFixed(2)}px, ${dy.toFixed(2)}px)`,
      opacity,
    };
  };

  const getOuterTransformAndOpacity = (slice) => {
    let offset = 0;
    let angle = slice.mid;
    let opacity = 1;
    let glow = false;

    if (hasFn && !hasReg) {
      if (slice.fn === selectedFunction) {
        offset = 13;
        angle = slice.fnMid;
      } else {
        opacity = 0.42;
      }
    } else if (!hasFn && hasReg) {
      if (slice.regulated === selectedRegulated) {
        offset = 13;
        angle = slice.mid;
      } else {
        opacity = 0.38;
      }
    } else if (hasFn && hasReg) {
      if (slice.fn === selectedFunction && slice.regulated === selectedRegulated) {
        offset = 15;
        angle = slice.mid;
        glow = true;
      } else {
        opacity = 0.38;
      }
    }

    const dx = offset * Math.cos(angle);
    const dy = offset * Math.sin(angle);
    return {
      transform: `translate(${dx.toFixed(2)}px, ${dy.toFixed(2)}px)`,
      opacity,
      filter: glow
        ? `drop-shadow(0 4px 10px ${slice.regulated === 'Yes' ? 'rgba(13,148,136,0.45)' : 'rgba(2,132,199,0.45)'})`
        : 'none',
    };
  };

  const handleOuterClick = (slice) => {
    if (selectedFunction === slice.fn && selectedRegulated === slice.regulated) {
      onSelectFunction('All');
      onSelectRegulated('All');
    } else {
      onSelectFunction(slice.fn);
      onSelectRegulated(slice.regulated);
    }
  };

  return (
    <div className="relative bg-white/88 backdrop-blur-md border border-[#BAE6FD] rounded-[14px] p-2.5 shadow-xs">
      <div className="h-5 flex items-center justify-end">
        {hoveredSlice && (
          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-900 text-white shadow-xs truncate max-w-[220px] leading-none">
            {hoveredSlice.label}: {hoveredSlice.count} ({hoveredSlice.pct}%)
          </span>
        )}
      </div>

      {/* Custom SVG sized to fill the card cleanly with minimal whitespace */}
      <div className="flex items-center justify-center -mt-2">
        <svg
          viewBox="6 6 248 248"
          className="w-full max-w-[264px] aspect-square overflow-visible select-none"
          role="img"
          aria-label="Unified 2-Ring Nested DOA Donut Chart"
        >
          {/* Outer Ring: Regulated (Yes) vs Non-Regulated (No) */}
          {outerSlices.map((slice) => {
            const style = getOuterTransformAndOpacity(slice);
            return (
              <path
                key={slice.id}
                d={describeDonutArc(CX, CY, OUTER_R1, OUTER_R2, slice.start, slice.end)}
                fill={slice.color}
                stroke="#F4F9FF"
                strokeWidth="1.5"
                onClick={() => handleOuterClick(slice)}
                onMouseEnter={() => setHoveredSlice(slice)}
                onMouseLeave={() => setHoveredSlice(null)}
                style={{
                  ...style,
                  transition: 'transform 320ms cubic-bezier(0.22, 1, 0.36, 1), opacity 260ms ease',
                }}
                className="cursor-pointer hover:brightness-110"
              />
            );
          })}

          {/* Inner Ring: Function (Finance vs Risk) */}
          {innerSlices.map((slice) => {
            const style = getInnerTransformAndOpacity(slice);
            return (
              <path
                key={slice.id}
                d={describeDonutArc(CX, CY, INNER_R1, INNER_R2, slice.start, slice.end)}
                fill={slice.color}
                stroke="#F4F9FF"
                strokeWidth="2"
                onClick={() => onSelectFunction(selectedFunction === slice.id ? 'All' : slice.id)}
                onMouseEnter={() => setHoveredSlice(slice)}
                onMouseLeave={() => setHoveredSlice(null)}
                style={{
                  ...style,
                  transition: 'transform 320ms cubic-bezier(0.22, 1, 0.36, 1), opacity 260ms ease',
                }}
                className="cursor-pointer hover:brightness-110"
              />
            );
          })}

          {/* Dynamic Center KPI Readout */}
          <text
            x={CX}
            y={CY - 2}
            textAnchor="middle"
            className="fill-slate-900 font-extrabold text-[32px]"
          >
            {centerMetric}
          </text>
          <text
            x={CX}
            y={CY + 16}
            textAnchor="middle"
            className="fill-slate-600 font-extrabold text-[10.5px] tracking-wider"
          >
            {centerLabel}
          </text>
        </svg>
      </div>

      {/* Compact Inline Legend */}
      <div className="flex flex-wrap items-center justify-center gap-x-3.5 gap-y-1 pt-1.5 border-t border-sky-100 text-[11px] font-semibold text-slate-700">
        <span className="inline-flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-[#1D4ED8]" /> Finance
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-[#6D28D9]" /> Risk
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-[#0D9488]" /> Regulated: Yes
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-[#0284C7]" /> Non-Regulated: No
        </span>
      </div>
    </div>
  );
}
