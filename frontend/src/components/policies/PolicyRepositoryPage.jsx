import React, { useState, useEffect, useMemo } from 'react';
import {
  BookOpen,
  Search,
  Eye,
  Upload,
  RefreshCw,
  Trash2,
  FileSpreadsheet,
  Download,
  ArrowLeft,
  LogOut,
  X,
  CheckCircle2,
  AlertTriangle,
  Plus,
} from 'lucide-react';
import { api } from '../../services/api';
import proNexusBrandDark from '../../assets/pro-nexus-brand-dark.png';

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.jpg', '.jpeg'];

function cleanPolicyDisplayName(name) {
  return (name || '')
    .replace(/_/g, ' ')
    .replace(/^(?:sample[\s_-]*)+/i, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function titleFromFilename(filename) {
  return cleanPolicyDisplayName((filename || '').replace(/\.(pdf|docx|jpe?g)$/i, ''));
}

function formatDate(isoStr) {
  if (!isoStr) return '—';
  try {
    return new Date(isoStr).toLocaleDateString(undefined, {
      year: 'numeric',
      month: 'short',
      day: '2-digit',
    });
  } catch {
    return isoStr;
  }
}

export default function PolicyRepositoryPage({
  currentUser,
  isGovernanceView,
  onBackToWorkspace,
  onLogout,
}) {
  const [policies, setPolicies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [feedback, setFeedback] = useState({ type: '', text: '' });

  // Preview Modal State
  const [previewPolicy, setPreviewPolicy] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [previewContentType, setPreviewContentType] = useState('');
  const [previewParagraphs, setPreviewParagraphs] = useState([]);
  const [previewLoading, setPreviewLoading] = useState(false);

  // Upload / Update Modal State
  const [uploadMode, setUploadMode] = useState(null); // 'create' | 'update' | null
  const [targetPolicy, setTargetPolicy] = useState(null);
  const [formTitle, setFormTitle] = useState('');
  const [selectedFile, setSelectedFile] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  // Delete Confirmation Modal State
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadPolicies = async () => {
    setLoading(true);
    try {
      const data = await api.getPolicies();
      setPolicies(data || []);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to load Policy Repository.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPolicies();
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const closePreview = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewPolicy(null);
    setPreviewUrl(null);
    setPreviewContentType('');
    setPreviewParagraphs([]);
  };

  const handleViewPolicy = async (policy) => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }
    setPreviewPolicy(policy);
    setPreviewLoading(true);
    setPreviewParagraphs([]);
    setFeedback({ type: '', text: '' });
    try {
      const { blob, contentType } = await api.fetchPolicyFileBlob(policy.id);
      setPreviewUrl(URL.createObjectURL(blob));
      const resolvedType = contentType || policy.content_type || '';
      setPreviewContentType(resolvedType);

      if (policy.file_extension === 'docx' || resolvedType.includes('wordprocessingml')) {
        const previewData = await api.getPolicyDocxPreview(policy.id).catch(() => null);
        if (previewData?.paragraphs) {
          setPreviewParagraphs(previewData.paragraphs);
        }
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Could not open policy document.' });
      setPreviewPolicy(null);
    } finally {
      setPreviewLoading(false);
    }
  };

  const openCreateModal = () => {
    setUploadMode('create');
    setTargetPolicy(null);
    setFormTitle('');
    setSelectedFile(null);
    setFeedback({ type: '', text: '' });
  };

  const openUpdateModal = (policy) => {
    setUploadMode('update');
    setTargetPolicy(policy);
    setFormTitle(policy.title || '');
    setSelectedFile(null);
    setFeedback({ type: '', text: '' });
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
      setFeedback({
        type: 'error',
        text: 'Only .pdf, .docx, or .jpg/.jpeg files are allowed.',
      });
      e.target.value = '';
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
    if (uploadMode === 'create' && !formTitle.trim()) {
      setFormTitle(titleFromFilename(file.name));
    }
  };

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setFeedback({ type: 'error', text: 'Please select a .pdf, .docx, or .jpg file.' });
      return;
    }
    if (uploadMode === 'create' && !formTitle.trim()) {
      setFeedback({ type: 'error', text: 'Policy name is required.' });
      return;
    }

    setSubmitting(true);
    setFeedback({ type: '', text: '' });
    try {
      const fd = new FormData();
      fd.append('file', selectedFile);
      if (formTitle.trim()) fd.append('title', formTitle.trim());

      if (uploadMode === 'create') {
        const created = await api.uploadNewPolicy(fd);
        setFeedback({ type: 'success', text: `Uploaded "${created.title}".` });
      } else if (uploadMode === 'update' && targetPolicy) {
        const updated = await api.uploadUpdatedPolicy(targetPolicy.id, fd);
        setFeedback({ type: 'success', text: `Updated "${updated.title}".` });
      }

      setUploadMode(null);
      setTargetPolicy(null);
      setSelectedFile(null);
      await loadPolicies();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Policy upload failed.' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setFeedback({ type: '', text: '' });
    try {
      await api.deletePolicy(deleteTarget.id);
      setFeedback({ type: 'success', text: `Deleted "${deleteTarget.title}".` });
      setDeleteTarget(null);
      await loadPolicies();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Failed to delete policy.' });
    } finally {
      setDeleting(false);
    }
  };

  const filteredPolicies = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return policies;
    return policies.filter((p) => cleanPolicyDisplayName(p.title).toLowerCase().includes(q));
  }, [policies, searchQuery]);

  const isPreviewPdf =
    previewContentType.includes('pdf') || previewPolicy?.file_extension === 'pdf';
  const isPreviewImage =
    previewContentType.includes('image/') ||
    ['jpg', 'jpeg'].includes((previewPolicy?.file_extension || '').toLowerCase());

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      {/* Top Portal Header */}
      <header className="sticky top-0 z-30 bg-[#0b2240] text-white border-b border-cyan-500/20 shadow-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <img src={proNexusBrandDark} alt="Pro Nexus" className="h-9 w-auto object-contain" />
            <span className="hidden sm:inline-flex items-center gap-1.5 pl-3 border-l border-white/15 text-sm font-bold text-slate-100">
              <BookOpen className="h-4 w-4 text-cyan-300" />
              Policy Repository
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="hidden md:inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-white/10 border border-white/15 text-xs font-bold text-white">
              {currentUser?.full_name}
            </span>

            <button
              type="button"
              onClick={onBackToWorkspace}
              className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-xs font-bold text-white flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Workspace</span>
            </button>

            <button
              type="button"
              onClick={onLogout}
              className="px-3 py-1.5 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 border border-rose-400/30 text-xs font-bold text-rose-100 flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 space-y-4">
        {/* Repository Toolbar */}
        <div className="bg-white border border-slate-200 rounded-2xl px-5 py-4 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-3">
            <span
              className={`p-2 rounded-xl border ${
                isGovernanceView
                  ? 'bg-blue-50 border-blue-200 text-blue-700'
                  : 'bg-red-50 border-red-200 text-red-700'
              }`}
            >
              <BookOpen className="h-5 w-5" />
            </span>
            <h1 className="text-xl font-black text-slate-900 tracking-tight">Repository</h1>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search policies..."
                className="pl-8 pr-3 py-1.5 w-56 bg-slate-50 border border-slate-200 rounded-xl text-xs font-semibold text-slate-800 focus:bg-white focus:border-blue-500 outline-none"
              />
            </div>

            <button
              type="button"
              onClick={loadPolicies}
              disabled={loading}
              className="px-3 py-1.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-bold flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>

            {isGovernanceView && (
              <button
                type="button"
                onClick={openCreateModal}
                className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-black flex items-center gap-1.5 shadow-sm cursor-pointer transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Upload New Policy</span>
              </button>
            )}
          </div>
        </div>

        {/* Feedback Banner */}
        {feedback.text && (
          <div
            className={`px-4 py-3 rounded-xl border text-xs font-semibold flex items-center justify-between gap-2 ${
              feedback.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-rose-50 border-rose-200 text-rose-800'
            }`}
          >
            <span className="flex items-center gap-2">
              {feedback.type === 'success' ? (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              ) : (
                <AlertTriangle className="h-4 w-4 shrink-0" />
              )}
              {feedback.text}
            </span>
            <button
              type="button"
              onClick={() => setFeedback({ type: '', text: '' })}
              className="text-slate-400 hover:text-slate-700 cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Policy Table */}
        <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-black uppercase tracking-wider text-slate-500">
                <th className="py-3 px-5 w-16">#</th>
                <th className="py-3 px-4">Policy Name</th>
                <th className="py-3 px-4 w-40">Last Updated</th>
                <th className="py-3 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {loading ? (
                <tr>
                  <td colSpan={4} className="py-10 text-center text-slate-400 font-medium">
                    Loading...
                  </td>
                </tr>
              ) : filteredPolicies.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-10 text-center text-slate-400 font-medium">
                    No policies found.
                  </td>
                </tr>
              ) : (
                filteredPolicies.map((policy, idx) => (
                  <tr key={policy.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-5 font-mono font-bold text-slate-500">{idx + 1}</td>
                    <td className="py-3.5 px-4 font-bold text-slate-900 text-sm">
                      {cleanPolicyDisplayName(policy.title)}
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-slate-600">
                      {formatDate(policy.updated_at)}
                    </td>
                    <td className="py-3.5 px-5">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => handleViewPolicy(policy)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 border cursor-pointer transition-colors ${
                            isGovernanceView
                              ? 'bg-blue-50 hover:bg-blue-100 text-blue-800 border-blue-200'
                              : 'bg-red-50 hover:bg-red-100 text-red-800 border-red-300'
                          }`}
                        >
                          <Eye className="h-3.5 w-3.5" />
                          <span>View</span>
                        </button>

                        {isGovernanceView && (
                          <>
                            <button
                              type="button"
                              onClick={() => openUpdateModal(policy)}
                              className="px-3 py-1.5 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
                            >
                              <Upload className="h-3.5 w-3.5" />
                              <span>Upload Updated Policy</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => setDeleteTarget(policy)}
                              className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                              <span>Delete</span>
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </main>

      {/* ==================== MODAL 1: VIEW POLICY DOCUMENT ==================== */}
      {previewPolicy && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-4xl w-full h-[85vh] flex flex-col shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-5 py-3.5 bg-[#0b2240] text-white flex items-center justify-between gap-4 shrink-0">
              <h3 className="text-sm font-black truncate">{previewPolicy.title}</h3>
              <div className="flex items-center gap-2 shrink-0">
                {previewUrl && (
                  <a
                    href={previewUrl}
                    download={previewPolicy.file_name}
                    className="px-3 py-1.5 bg-cyan-500 hover:bg-cyan-400 text-slate-950 rounded-lg text-xs font-black inline-flex items-center gap-1.5"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Download</span>
                  </a>
                )}
                <button
                  type="button"
                  onClick={closePreview}
                  className="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 bg-slate-100 overflow-auto flex items-center justify-center p-4">
              {previewLoading ? (
                <span className="text-xs font-semibold text-slate-500">Loading document...</span>
              ) : !previewUrl ? (
                <span className="text-xs font-semibold text-rose-600">Preview unavailable.</span>
              ) : isPreviewPdf ? (
                <iframe
                  title={previewPolicy.title}
                  src={previewUrl}
                  className="w-full h-full rounded-xl border border-slate-200 bg-white"
                />
              ) : isPreviewImage ? (
                <img
                  src={previewUrl}
                  alt={cleanPolicyDisplayName(previewPolicy.title)}
                  className="max-h-full max-w-full rounded-xl border border-slate-200 shadow-sm object-contain bg-white"
                />
              ) : previewParagraphs.length > 0 ? (
                <div className="w-full h-full bg-white border border-slate-200 rounded-xl p-6 overflow-y-auto space-y-2.5 text-xs text-slate-800 leading-relaxed">
                  {previewParagraphs.map((para, i) => (
                    <p key={i} className={i === 0 ? 'text-base font-black text-slate-900 pb-2 border-b border-slate-100' : ''}>
                      {para}
                    </p>
                  ))}
                </div>
              ) : (
                <div className="bg-white border border-slate-200 rounded-2xl p-8 max-w-sm text-center space-y-4 shadow-sm">
                  <FileSpreadsheet className="h-8 w-8 text-blue-600 mx-auto" />
                  <h4 className="text-sm font-black text-slate-900">{previewPolicy.file_name}</h4>
                  <a
                    href={previewUrl}
                    download={previewPolicy.file_name}
                    className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-black"
                  >
                    <Download className="h-4 w-4" />
                    <span>Download File</span>
                  </a>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ==================== MODAL 2: UPLOAD NEW / UPDATED POLICY ==================== */}
      {uploadMode && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <form
            onSubmit={handleUploadSubmit}
            className="bg-white rounded-2xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden"
          >
            <div className="px-5 py-3.5 bg-[#0b2240] text-white flex items-center justify-between">
              <h3 className="text-sm font-black">
                {uploadMode === 'create'
                  ? 'Upload New Policy'
                  : `Upload Updated Policy — ${targetPolicy?.title}`}
              </h3>
              <button
                type="button"
                onClick={() => setUploadMode(null)}
                className="p-1 rounded-lg bg-white/10 hover:bg-white/20 text-white cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="p-5 space-y-4 text-xs">
              <div>
                <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1">
                  Policy Name *
                </label>
                <input
                  type="text"
                  required
                  value={formTitle}
                  onChange={(e) => setFormTitle(e.target.value)}
                  placeholder="Enter policy name"
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 font-semibold text-slate-900 focus:border-blue-600 outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1">
                  Policy File *
                </label>
                <label className="flex flex-col items-center justify-center p-4 border-2 border-dashed border-slate-300 hover:border-blue-500 rounded-xl bg-slate-50 cursor-pointer transition-colors">
                  <Upload className="h-5 w-5 text-blue-600 mb-1" />
                  <span className="font-bold text-slate-700">
                    {selectedFile ? selectedFile.name : 'Choose .pdf, .docx, or .jpg'}
                  </span>
                  <input
                    type="file"
                    accept=".pdf,.docx,.jpg,.jpeg"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                </label>
              </div>
            </div>

            <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setUploadMode(null)}
                className="px-4 py-2 bg-white hover:bg-slate-100 border border-slate-300 rounded-xl text-xs font-bold text-slate-700 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-black shadow-sm cursor-pointer disabled:opacity-50"
              >
                {submitting
                  ? 'Uploading...'
                  : uploadMode === 'create'
                  ? 'Upload Policy'
                  : 'Update Policy'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ==================== MODAL 3: DELETE CONFIRMATION ==================== */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-sm w-full shadow-2xl border border-slate-200 p-6 space-y-4">
            <h3 className="text-sm font-black text-slate-900">Delete {deleteTarget.title}?</h3>
            <div className="flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="px-4 py-2 bg-white hover:bg-slate-100 border border-slate-300 rounded-xl text-xs font-bold text-slate-700 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={handleConfirmDelete}
                className="px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-black shadow-sm cursor-pointer disabled:opacity-50"
              >
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
