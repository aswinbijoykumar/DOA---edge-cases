import React, { useState, useMemo } from 'react';
import { LayoutDashboard, RotateCcw } from 'lucide-react';
import { NORMALIZED_DOA_RECORDS } from '../../data/doaAnalyticsData';
import NestedDonutChart from './NestedDonutChart';
import SubprocessScopeChart from './SubprocessScopeChart';
import DecisionAreaDrawer from './DecisionAreaDrawer';

export default function DoaGovernanceDashboard({ className = '' }) {
  const [records] = useState(NORMALIZED_DOA_RECORDS);
  const [selectedFunction, setSelectedFunction] = useState('All'); // 'All' | 'Finance' | 'Risk'
  const [selectedRegulated, setSelectedRegulated] = useState('All'); // 'All' | 'Yes' | 'No'
  const [selectedSubprocess, setSelectedSubprocess] = useState(null); // string | null
  const [drawerOpen, setDrawerOpen] = useState(false);

  const activeFiltersCount = [
    selectedFunction !== 'All',
    selectedRegulated !== 'All',
    Boolean(selectedSubprocess),
  ].filter(Boolean).length;

  const handleResetFilters = () => {
    setSelectedFunction('All');
    setSelectedRegulated('All');
    setSelectedSubprocess(null);
    setDrawerOpen(false);
  };

  const handleSelectFunction = (fn) => {
    setSelectedFunction(fn);
    setSelectedSubprocess(null);
  };

  const handleSelectRegulated = (reg) => {
    setSelectedRegulated(reg);
  };

  const handleSelectSubprocess = (row) => {
    if (selectedFunction === 'All') {
      setSelectedFunction(row.fn);
    } else if (selectedFunction !== row.fn) {
      setSelectedFunction(row.fn);
    }
    setSelectedSubprocess(row.subprocess);
    setDrawerOpen(true);
  };

  const drawerRecords = useMemo(() => {
    return records.filter((r) => {
      if (selectedFunction !== 'All' && r.function !== selectedFunction) return false;
      if (selectedRegulated !== 'All' && r.regulated !== selectedRegulated) return false;
      if (selectedSubprocess && r.subprocess !== selectedSubprocess) return false;
      return true;
    });
  }, [records, selectedFunction, selectedRegulated, selectedSubprocess]);

  return (
    <div
      className={`relative overflow-hidden rounded-2xl border border-[#BAE6FD] shadow-sm flex flex-col ${className}`}
      style={{ background: 'linear-gradient(135deg, #F4F9FF 0%, #E3F1FF 100%)' }}
    >
      {/* Subtle 9% opacity cyan-blue geometric circuit/node-link SVG pattern */}
      <div className="absolute inset-0 pointer-events-none z-0 opacity-[0.09]">
        <svg className="w-full h-full" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <pattern
              id="doa-ice-circuit-pattern"
              x="0"
              y="0"
              width="120"
              height="120"
              patternUnits="userSpaceOnUse"
            >
              <path
                d="M10 20 L48 20 L66 38 L110 38 M24 78 L64 78 L84 98 L115 98 M58 8 L58 48 L86 76 M12 106 L38 106 L56 118"
                fill="none"
                stroke="#0284C7"
                strokeWidth="1.25"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <circle cx="48" cy="20" r="2.5" fill="#38BDF8" />
              <circle cx="66" cy="38" r="3" fill="#0284C7" />
              <circle cx="110" cy="38" r="2" fill="#38BDF8" />
              <circle cx="64" cy="78" r="2.5" fill="#38BDF8" />
              <circle cx="84" cy="98" r="3" fill="#0284C7" />
              <circle cx="58" cy="48" r="2" fill="#38BDF8" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#doa-ice-circuit-pattern)" />
        </svg>
      </div>

      {/* Header Bar (44px): Dark Navy #0F172A + Compact Reset */}
      <div className="relative z-10 h-[44px] px-3.5 bg-[#0F172A] text-white flex items-center justify-between border-b border-slate-800 shrink-0">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-lg bg-teal-500/20 border border-teal-400/30 flex items-center justify-center shrink-0">
            <LayoutDashboard className="h-3.5 w-3.5 text-teal-300" />
          </div>
          <h3 className="font-bold text-xs sm:text-sm tracking-tight text-white">
            Dashboard
          </h3>
        </div>
        <button
          type="button"
          onClick={handleResetFilters}
          disabled={activeFiltersCount === 0}
          className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold transition-all ${
            activeFiltersCount > 0
              ? 'bg-rose-500/20 text-rose-200 border border-rose-400/40 hover:bg-rose-500/30 cursor-pointer'
              : 'bg-white/5 text-slate-400 border border-white/10 cursor-not-allowed opacity-60'
          }`}
          title="Reset all dashboard filters"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Reset</span>
        </button>
      </div>

      {/* Content Area (Stretches to match Pending Actions bottom) */}
      <div className="relative z-10 p-2.5 space-y-2.5 flex-1 flex flex-col">
        {/* Compact Dropdown Filter Bar (Black text) */}
        <div className="bg-white/88 backdrop-blur-md border border-[#BAE6FD] rounded-[14px] px-3 py-2.5 shadow-xs">
          <div className="grid grid-cols-2 gap-2.5">
            {/* Function Dropdown */}
            <div className="space-y-1">
              <label
                htmlFor="doa-filter-function"
                className="block text-[10px] font-extrabold uppercase tracking-wider text-black"
              >
                Function
              </label>
              <select
                id="doa-filter-function"
                value={selectedFunction}
                onChange={(e) => handleSelectFunction(e.target.value)}
                className="w-full text-xs font-semibold text-black bg-white border border-sky-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-sky-500/30 focus:border-sky-500 cursor-pointer"
              >
                <option value="All" className="text-black">All</option>
                <option value="Finance" className="text-black">Finance</option>
                <option value="Risk" className="text-black">Risk</option>
              </select>
            </div>

            {/* Regulated Dropdown */}
            <div className="space-y-1">
              <label
                htmlFor="doa-filter-regulated"
                className="block text-[10px] font-extrabold uppercase tracking-wider text-black"
              >
                Regulated
              </label>
              <select
                id="doa-filter-regulated"
                value={selectedRegulated}
                onChange={(e) => handleSelectRegulated(e.target.value)}
                className="w-full text-xs font-semibold text-black bg-white border border-sky-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500 cursor-pointer"
              >
                <option value="All" className="text-black">All</option>
                <option value="Yes" className="text-black">Yes (Regulated)</option>
                <option value="No" className="text-black">No (Non-Regulated)</option>
              </select>
            </div>
          </div>
        </div>

        {/* Card 1: Unified 2-Ring Nested Donut Chart */}
        <NestedDonutChart
          records={records}
          selectedFunction={selectedFunction}
          selectedRegulated={selectedRegulated}
          onSelectFunction={handleSelectFunction}
          onSelectRegulated={handleSelectRegulated}
        />

        {/* Card 2: Horizontal Stacked Subprocess Scope Breakdown */}
        <SubprocessScopeChart
          records={records}
          selectedFunction={selectedFunction}
          selectedRegulated={selectedRegulated}
          selectedSubprocess={selectedSubprocess}
          onSelectSubprocess={handleSelectSubprocess}
        />
      </div>

      {/* Interactive Decision Area Explorer Drawer */}
      <DecisionAreaDrawer
        isOpen={drawerOpen}
        onClose={() => {
          setDrawerOpen(false);
          setSelectedSubprocess(null);
        }}
        records={drawerRecords}
        selectedFunction={selectedFunction}
        selectedRegulated={selectedRegulated}
        selectedSubprocess={selectedSubprocess}
      />
    </div>
  );
}
