// Delegation of Authority (DOA) Analytics Dataset parsed from 'Data - DOA Tool.xlsx'
// Contains parsed records from 'Sample Department DOA' + comprehensive 'ToC' acronyms & authority codes + structured Risk records
import dataset from './doaAnalyticsData.json';

export const DOA_ANALYTICS_DATASET = dataset.records;
export const TOC_ACRONYMS = dataset.acronyms;
export const TOC_AUTHORITY_ROLES = dataset.roles;
export const TOC_TECHNICAL_TERMS = dataset.technical_terms;

/**
 * Normalize a raw DOA record into the structured schema used by the
 * Nested Donut, Subprocess Scope Chart, and Authority Chain Drawer.
 */
export function normalizeDoaRecord(r) {
  const regulatedFlag =
    r.regulated === 'Yes' || String(r.regulated || '').trim().toUpperCase() === 'Y'
      ? 'Yes'
      : 'No';

  const rawChain = Array.isArray(r.authority_chain) ? r.authority_chain : [];
  const authorities = rawChain.map((step) => ({
    body: step.body || '',
    bodyFull: step.body_full || decodeAcronym(step.body) || step.body || '',
    code: step.op || '',
    roleLabel: step.op_label || decodeOperator(step.op) || step.op || '',
  }));

  return {
    id: Number(r.unique_no ?? r.id ?? 0),
    function: r.function || 'Finance',
    subprocess: r.subprocess || 'General',
    keyStatus: r.key_status || r.keyStatus || 'Key',
    decisionArea: r.decision_area || r.decisionArea || '',
    regulated: regulatedFlag,
    authorities,
    compositeAuthority: r.composite_authority || '',
    comments: r.comments || '',
  };
}

export const NORMALIZED_DOA_RECORDS = DOA_ANALYTICS_DATASET.map(normalizeDoaRecord);

/**
 * Parse a `Sample Department DOA` sheet array (from xlsx) using section-header
 * grouping (rows where Unique No. is empty and Decision Area is populated).
 */
export function parseSampleDepartmentDoaRows(rows = []) {
  let currentSubprocess = 'General';
  const parsed = [];

  for (const row of rows) {
    const uniqueNo = row['Unique No.'];
    const decisionArea = String(row['Decision Area'] || '').trim();
    const isEmptyId = uniqueNo === null || uniqueNo === undefined || String(uniqueNo).trim() === '';

    if (isEmptyId && decisionArea) {
      currentSubprocess = decisionArea;
      continue;
    }
    if (!isEmptyId && decisionArea) {
      const regRaw = String(row['Regulatory Mandated '] ?? row['Regulatory Mandated'] ?? 'N').trim().toUpperCase();
      parsed.push({
        id: Number(uniqueNo),
        function: String(row['Function / Business Line Name'] || 'Finance').trim(),
        subprocess: currentSubprocess,
        keyStatus: String(row['Key/Non-Key'] || 'Key').trim(),
        decisionArea,
        regulated: regRaw === 'Y' ? 'Yes' : 'No',
        authorities: [],
        comments: String(row['Comments'] || '').trim(),
      });
    }
  }
  return parsed;
}

// Helper to decode acronym to full human-readable title
export function decodeAcronym(acr) {
  if (!acr) return '';
  const clean = String(acr).trim();
  return TOC_ACRONYMS[clean] || TOC_TECHNICAL_TERMS[clean] || clean;
}

// Helper to decode authority operator code (e.g., 'E1', 'P', 'A') to readable label
export function decodeOperator(op) {
  if (!op) return '';
  const clean = String(op).trim();
  return TOC_AUTHORITY_ROLES[clean] || (
    clean.startsWith('P') ? 'Propose' :
    clean.startsWith('R') ? 'Review and/or Recommend' :
    clean.startsWith('E') ? 'Endorse' :
    clean.startsWith('A') ? 'Approve' :
    clean.startsWith('Y') ? 'Ratify' :
    clean.startsWith('N') ? 'Notify' : clean
  );
}

// Role color badges for visual authority chain
export const ROLE_BADGE_COLORS = {
  P: { bg: 'bg-blue-50', text: 'text-blue-700', border: 'border-blue-200', dot: 'bg-blue-500' },
  R: { bg: 'bg-purple-50', text: 'text-purple-700', border: 'border-purple-200', dot: 'bg-purple-500' },
  E: { bg: 'bg-amber-50', text: 'text-amber-800', border: 'border-amber-200', dot: 'bg-amber-500' },
  A: { bg: 'bg-emerald-50', text: 'text-emerald-800', border: 'border-emerald-200', dot: 'bg-emerald-500' },
  Y: { bg: 'bg-indigo-50', text: 'text-indigo-700', border: 'border-indigo-200', dot: 'bg-indigo-500' },
  N: { bg: 'bg-slate-100', text: 'text-slate-700', border: 'border-slate-200', dot: 'bg-slate-500' }
};

export function getRoleBadgeStyle(op) {
  if (!op) return ROLE_BADGE_COLORS.N;
  const prefix = String(op).trim().charAt(0).toUpperCase();
  return ROLE_BADGE_COLORS[prefix] || ROLE_BADGE_COLORS.N;
}
