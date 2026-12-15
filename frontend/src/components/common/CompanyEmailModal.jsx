import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Mail,
  X,
  ArrowRight,
  Clock,
  CheckCircle2,
  Send,
  FileCheck2,
  UserCheck,
  XCircle,
  RefreshCw,
  CheckCheck,
  Search,
  Inbox,
} from 'lucide-react';
import { getUserProfile } from '../../data/orgHierarchy';
import { api } from '../../services/api';

function formatShortTime(isoStr) {
  if (!isoStr) return 'Just now';
  try {
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return 'Just now';
    const now = new Date();
    if (dt.toDateString() === now.toDateString()) {
      return dt.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    }
    return dt.toLocaleDateString([], { month: 'short', day: 'numeric' });
  } catch {
    return 'Just now';
  }
}

function formatFullTimestamp(isoStr) {
  if (!isoStr) return 'Just now';
  try {
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return 'Just now';
    const now = new Date();
    const timeStr = dt.toLocaleTimeString([], {
      hour: 'numeric',
      minute: '2-digit',
    });
    if (dt.toDateString() === now.toDateString()) return `Today, ${timeStr}`;
    const dateStr = dt.toLocaleDateString([], {
      month: 'short',
      day: 'numeric',
    });
    return `${dateStr}, ${timeStr}`;
  } catch {
    return 'Just now';
  }
}

function getInitials(name = 'DOA') {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'DW';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
}

function getStageMeta(email) {
  const stage = String(email?.stage || '').toUpperCase();
  const label = String(email?.stage_label || '').toLowerCase();
  const msg = String(email?.message || '').toLowerCase();

  if (stage === 'STAGE_4_PUBLISHED') {
    return {
      badgeClass: 'bg-teal-50 text-teal-700 border-teal-200',
      avatarClass: 'bg-teal-600 text-white',
      Icon: FileCheck2,
      iconClass: 'text-teal-600',
    };
  }
  if (stage === 'STAGE_3_ALL_APPROVED') {
    return {
      badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      avatarClass: 'bg-emerald-600 text-white',
      Icon: CheckCircle2,
      iconClass: 'text-emerald-600',
    };
  }
  if (stage === 'STAGE_2_CHAIN_UPDATE') {
    if (label.includes('reject') || msg.includes('rejected')) {
      return {
        badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
        avatarClass: 'bg-rose-600 text-white',
        Icon: XCircle,
        iconClass: 'text-rose-600',
      };
    }
    return {
      badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
      avatarClass: 'bg-sky-600 text-white',
      Icon: UserCheck,
      iconClass: 'text-sky-600',
    };
  }
  return {
    badgeClass: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    avatarClass: 'bg-indigo-600 text-white',
    Icon: Send,
    iconClass: 'text-indigo-600',
  };
}

export default function CompanyEmailModal({
  isOpen,
  onClose,
  currentUser,
  onNavigateTab,
}) {
  const profile = getUserProfile(currentUser);
  const [emails, setEmails] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [selectedId, setSelectedId] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterMode, setFilterMode] = useState('all'); // 'all' | 'unread'
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [error, setError] = useState(null);

  const loadEmails = useCallback(async () => {
    try {
      const res = await api.getEmails();
      const list = Array.isArray(res?.emails) ? res.emails : [];
      setEmails(list);
      setUnreadCount(
        typeof res?.unread_count === 'number'
          ? res.unread_count
          : list.filter((e) => !e.is_read).length
      );
      setSelectedId((prev) => {
        if (prev && list.some((e) => e.id === prev)) return prev;
        return list[0]?.id || null;
      });
      setError(null);
    } catch (err) {
      setError(err?.message || 'Unable to load Company Mail notifications.');
    } finally {
      setHasLoaded(true);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return undefined;

    let active = true;
    const sync = async () => {
      if (!active) return;
      await loadEmails();
    };
    sync();

    const handleUpdated = () => {
      if (active) loadEmails();
    };
    window.addEventListener('doa-emails-updated', handleUpdated);

    return () => {
      active = false;
      window.removeEventListener('doa-emails-updated', handleUpdated);
    };
  }, [isOpen, loadEmails]);

  const filteredEmails = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return emails.filter((item) => {
      if (filterMode === 'unread' && item.is_read) return false;
      if (!q) return true;
      const haystack = [
        item.subject,
        item.sender_name,
        item.message,
        item.body,
        item.stage_label,
        item.cr_id,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [emails, filterMode, searchQuery]);

  if (!isOpen) return null;

  const selectedEmail =
    filteredEmails.find((e) => e.id === selectedId) ||
    filteredEmails[0] ||
    emails.find((e) => e.id === selectedId) ||
    emails[0] ||
    null;
  const selectedMeta = selectedEmail ? getStageMeta(selectedEmail) : null;
  const SelectedIcon = selectedMeta?.Icon || Send;

  const handleRefresh = async () => {
    setIsRefreshing(true);
    await loadEmails();
    setIsRefreshing(false);
  };

  const handleSelect = async (item) => {
    setSelectedId(item.id);
    if (!item.is_read) {
      setEmails((prev) =>
        prev.map((e) => (e.id === item.id ? { ...e, is_read: true } : e))
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
      try {
        await api.markEmailRead(item.id);
      } catch {
        // Non-blocking fallback
      }
    }
  };

  const handleMarkAllRead = async () => {
    setEmails((prev) => prev.map((e) => ({ ...e, is_read: true })));
    setUnreadCount(0);
    try {
      await api.markAllEmailsRead();
    } catch {
      // Non-blocking fallback
    }
  };

  const handleAction = (targetTab) => {
    onClose();
    if (onNavigateTab && targetTab) {
      onNavigateTab(targetTab);
    }
  };

  const bodyLines = selectedEmail?.body
    ? String(selectedEmail.body)
        .split(/\n+/)
        .map((s) => s.trim())
        .filter(Boolean)
    : [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-slate-900/55 backdrop-blur-xs animate-fade-in"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-6xl h-[680px] max-h-[90vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Gmail-Style Top Header & Search Toolbar */}
        <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex flex-wrap lg:flex-nowrap items-center justify-between gap-3 shrink-0">
          {/* Left: Brand + Account */}
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center shrink-0 shadow-xs">
              <Mail className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h2 className="text-sm sm:text-base font-extrabold tracking-tight text-slate-900 truncate">
                Company Mail
              </h2>
              <p className="text-[11px] text-slate-500 truncate">
                {profile.email}
              </p>
            </div>
          </div>

          {/* Center: Pill Search Input */}
          <div className="order-3 lg:order-2 w-full lg:max-w-md flex items-center gap-2 bg-slate-100 focus-within:bg-white focus-within:ring-2 focus-within:ring-indigo-500/20 border border-transparent focus-within:border-indigo-300 rounded-full px-3.5 py-2 transition-all">
            <Search className="h-4 w-4 text-slate-400 shrink-0" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search mail, decision areas, CR references..."
              className="w-full bg-transparent text-xs sm:text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="p-0.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 cursor-pointer"
                title="Clear search"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {/* Right: Filter Pills & Toolbar Actions */}
          <div className="order-2 lg:order-3 flex items-center gap-2 shrink-0">
            <div className="inline-flex p-0.5 bg-slate-100 border border-slate-200 rounded-lg">
              {[
                { id: 'all', label: 'All' },
                {
                  id: 'unread',
                  label: unreadCount > 0 ? `Unread (${unreadCount})` : 'Unread',
                },
              ].map((tab) => {
                const active = filterMode === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setFilterMode(tab.id)}
                    className={`px-2.5 py-1 rounded-md text-xs font-bold transition-all cursor-pointer ${
                      active
                        ? 'bg-white text-slate-900 shadow-2xs'
                        : 'text-slate-500 hover:text-slate-900'
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {unreadCount > 0 && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200/80 text-slate-700 text-xs font-semibold transition-colors cursor-pointer"
                title="Mark all notifications as read"
              >
                <CheckCheck className="h-3.5 w-3.5 text-indigo-600" />
                <span className="hidden sm:inline">Mark all read</span>
              </button>
            )}

            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer disabled:opacity-50"
              title="Refresh Inbox"
            >
              <RefreshCw
                className={`h-4 w-4 ${isRefreshing ? 'animate-spin' : ''}`}
              />
            </button>

            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
              title="Close"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Main Split Pane */}
        {!hasLoaded && emails.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-slate-500 text-xs gap-2">
            <RefreshCw className="h-5 w-5 animate-spin text-indigo-600" />
            <span>Loading your Company Mail notifications...</span>
          </div>
        ) : error && emails.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center space-y-3">
            <p className="text-xs font-semibold text-rose-600">{error}</p>
            <button
              type="button"
              onClick={handleRefresh}
              className="px-3.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-bold cursor-pointer"
            >
              Retry
            </button>
          </div>
        ) : emails.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center space-y-2.5 bg-slate-50/40">
            <div className="w-12 h-12 rounded-2xl bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600">
              <Inbox className="h-6 w-6" />
            </div>
            <h3 className="text-sm font-bold text-slate-800">
              No notifications yet
            </h3>
            <p className="text-xs text-slate-500 max-w-sm leading-relaxed">
              Your inbox stays synchronized with live DOA workflow actions. When proposals are submitted, endorsed, approved, rejected, or published for your role or requests, notifications will appear here automatically.
            </p>
          </div>
        ) : (
          <div className="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-12">
            {/* Left Pane: Gmail-Style Message Thread List */}
            <div className="md:col-span-5 border-b md:border-b-0 md:border-r border-slate-200 bg-slate-50/40 flex flex-col min-h-0">
              <div className="px-4 py-2.5 border-b border-slate-200/80 bg-white flex items-center justify-between text-xs">
                <span className="font-bold text-slate-700 inline-flex items-center gap-1.5">
                  <Inbox className="h-3.5 w-3.5 text-indigo-600" />
                  Inbox ({filteredEmails.length})
                </span>
                <span className="text-[11px] font-semibold text-slate-400">
                  {unreadCount > 0 ? `${unreadCount} unread` : 'All caught up'}
                </span>
              </div>

              {filteredEmails.length === 0 ? (
                <div className="flex-1 flex flex-col items-center justify-center p-6 text-center space-y-2.5">
                  <p className="text-xs font-semibold text-slate-600">
                    No matching emails
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      setSearchQuery('');
                      setFilterMode('all');
                    }}
                    className="px-3 py-1 rounded-lg bg-slate-900 text-white text-xs font-bold cursor-pointer"
                  >
                    Clear search
                  </button>
                </div>
              ) : (
                <div className="flex-1 overflow-y-auto divide-y divide-slate-200/70">
                  {filteredEmails.map((item) => {
                    const meta = getStageMeta(item);
                    const isSelected =
                      selectedEmail && item.id === selectedEmail.id;
                    const isUnread = !item.is_read;

                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleSelect(item)}
                        className={`w-full text-left px-4 py-3.5 transition-colors cursor-pointer border-l-3 flex items-start gap-3 ${
                          isSelected
                            ? 'bg-indigo-50/70 border-l-indigo-600'
                            : isUnread
                            ? 'bg-white border-l-transparent hover:bg-slate-50'
                            : 'bg-slate-50/70 border-l-transparent hover:bg-white'
                        }`}
                      >
                        {/* Sender Avatar Initials */}
                        <div
                          className={`w-8 h-8 rounded-full text-[11px] font-extrabold flex items-center justify-center shrink-0 mt-0.5 ${meta.avatarClass}`}
                        >
                          {getInitials(item.sender_name)}
                        </div>

                        <div className="min-w-0 flex-1 space-y-1">
                          {/* Row 1: Sender + Unread Dot + Short Time */}
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-1.5 min-w-0">
                              {isUnread && (
                                <span className="w-2 h-2 rounded-full bg-indigo-600 shrink-0" />
                              )}
                              <span
                                className={`text-xs truncate ${
                                  isUnread
                                    ? 'font-extrabold text-slate-900'
                                    : 'font-medium text-slate-700'
                                }`}
                              >
                                {item.sender_name}
                              </span>
                            </div>
                            <span
                              className={`text-[11px] shrink-0 ${
                                isUnread
                                  ? 'font-bold text-slate-800'
                                  : 'text-slate-400'
                              }`}
                            >
                              {formatShortTime(item.created_at)}
                            </span>
                          </div>

                          {/* Row 2: Subject + Gmail Stage Tag */}
                          <div className="flex items-center justify-between gap-2">
                            <p
                              className={`text-xs truncate ${
                                isUnread
                                  ? 'font-bold text-slate-900'
                                  : 'font-medium text-slate-700'
                              }`}
                            >
                              {item.subject}
                            </p>
                            <span
                              className={`text-[9px] font-bold px-1.5 py-0.5 rounded border shrink-0 ${meta.badgeClass}`}
                            >
                              {item.stage_label}
                            </span>
                          </div>

                          {/* Row 3: Snippet */}
                          <p className="text-[11px] text-slate-500 line-clamp-1 leading-snug">
                            {item.message}
                          </p>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Right Pane: Realistic Gmail Reading Canvas */}
            {selectedEmail && selectedMeta && (
              <div className="md:col-span-7 bg-white flex flex-col justify-between min-h-0 overflow-y-auto p-6 sm:p-7">
                <div className="space-y-5">
                  {/* Subject Header + Label Chip */}
                  <div className="space-y-3 border-b border-slate-100 pb-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <h3 className="text-lg sm:text-xl font-bold text-slate-900 leading-snug">
                        {selectedEmail.subject}
                      </h3>
                      <div className="flex items-center gap-1.5 shrink-0 pt-0.5">
                        <span
                          className={`text-[10px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full border ${selectedMeta.badgeClass}`}
                        >
                          {selectedEmail.stage_label}
                        </span>
                        {selectedEmail.cr_id && (
                          <span className="font-mono text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                            {selectedEmail.cr_id}
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Classic Gmail Sender Row */}
                    <div className="flex items-start justify-between gap-3 pt-1">
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`w-10 h-10 rounded-full text-xs font-extrabold flex items-center justify-center shrink-0 shadow-2xs ${selectedMeta.avatarClass}`}
                        >
                          {getInitials(selectedEmail.sender_name)}
                        </div>
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-baseline gap-x-1.5 text-xs sm:text-sm">
                            <span className="font-bold text-slate-900">
                              {selectedEmail.sender_name}
                            </span>
                            <span className="text-xs text-slate-400 truncate">
                              &lt;{selectedEmail.sender_email}&gt;
                            </span>
                          </div>
                          <div className="text-xs text-slate-500 truncate">
                            to me ({profile.email})
                          </div>
                        </div>
                      </div>

                      <span className="text-xs text-slate-400 inline-flex items-center gap-1 shrink-0 pt-1">
                        <Clock className="h-3.5 w-3.5" />
                        {formatFullTimestamp(selectedEmail.created_at)}
                      </span>
                    </div>
                  </div>

                  {/* Email Prose Body */}
                  {bodyLines.length > 0 && (
                    <div className="space-y-3 text-sm text-slate-700 leading-relaxed">
                      {bodyLines.map((line, idx) => (
                        <p key={idx}>{line}</p>
                      ))}
                    </div>
                  )}

                  {/* Notification Callout & Primary CTA */}
                  <div className="p-4 sm:p-5 rounded-2xl border bg-slate-50/90 border-slate-200/90 space-y-3.5">
                    <div className="flex items-start gap-3">
                      <div className="p-2 rounded-xl bg-white border border-slate-200/80 shrink-0 shadow-2xs">
                        <SelectedIcon
                          className={`h-4 w-4 ${selectedMeta.iconClass}`}
                        />
                      </div>
                      <p className="text-sm font-semibold text-slate-900 leading-relaxed pt-0.5">
                        &ldquo;{selectedEmail.message}&rdquo;
                      </p>
                    </div>

                    <div>
                      <button
                        type="button"
                        onClick={() => handleAction(selectedEmail.target_tab)}
                        className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
                      >
                        <span>{selectedEmail.cta_label}</span>
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>

                {/* Webmail Signature Footer */}
                <div className="pt-5 mt-6 border-t border-slate-100 text-[11px] text-slate-400 flex items-center justify-between">
                  <span>Pro Nexus DOA Governance &middot; Automated notification</span>
                  <span>Internal Company Mail</span>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
