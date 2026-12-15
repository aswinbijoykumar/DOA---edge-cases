import React, { useState, useRef, useEffect } from 'react';
import {
  Mail,
  Building2,
  Network,
} from 'lucide-react';
import { getUserProfile } from '../../data/orgHierarchy';
import { api } from '../../services/api';

export default function UserProfilePill({
  currentUser,
  onOpenOrgChart,
  onOpenEmails,
  emailCount = null,
}) {
  const [isHovered, setIsHovered] = useState(false);
  const [liveUnreadCount, setLiveUnreadCount] = useState(0);
  const hoverTimeoutRef = useRef(null);
  const profile = getUserProfile(currentUser);

  useEffect(() => {
    if (typeof emailCount === 'number' || !currentUser?.email) {
      return undefined;
    }

    let active = true;
    const fetchUnread = async () => {
      try {
        const res = await api.getEmails();
        if (active && typeof res?.unread_count === 'number') {
          setLiveUnreadCount(res.unread_count);
        }
      } catch {
        // Silent fallback if backend unreachable
      }
    };

    fetchUnread();
    window.addEventListener('doa-emails-updated', fetchUnread);
    const intervalId = setInterval(fetchUnread, 15000);

    return () => {
      active = false;
      window.removeEventListener('doa-emails-updated', fetchUnread);
      clearInterval(intervalId);
    };
  }, [currentUser?.email, emailCount]);

  const displayEmailCount =
    typeof emailCount === 'number' ? emailCount : liveUnreadCount;

  const handleMouseEnter = () => {
    if (hoverTimeoutRef.current) {
      clearTimeout(hoverTimeoutRef.current);
    }
    hoverTimeoutRef.current = setTimeout(() => {
      setIsHovered(true);
    }, 120);
  };

  const handleMouseLeave = () => {
    if (hoverTimeoutRef.current) {
      clearTimeout(hoverTimeoutRef.current);
    }
    hoverTimeoutRef.current = setTimeout(() => {
      setIsHovered(false);
    }, 200);
  };

  return (
    <div
      className="relative inline-block"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      {/* 1. Main Landing UI Pill: Name, AI Avatar & Unread Count Badge */}
      <div
        className="flex items-center gap-2.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200/80 rounded-xl border border-slate-200/90 text-xs font-semibold text-slate-700 shadow-2xs hover:shadow-xs transition-all cursor-pointer group"
        title="Hover to view profile card"
      >
        <div className="relative shrink-0">
          <img
            src={profile.avatar}
            alt={profile.name}
            className="w-6 h-6 rounded-full object-cover border border-slate-300 shadow-2xs group-hover:scale-105 transition-transform"
          />
          <div className="absolute -bottom-0.5 -right-0.5 w-2 h-2 rounded-full bg-emerald-500 border border-white" />
        </div>

        <span className="font-bold text-slate-800 text-xs group-hover:text-indigo-600 transition-colors">
          {profile.name}
        </span>
        {displayEmailCount > 0 && (
          <span
            title={`${displayEmailCount} unread company email notifications`}
            className="ml-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-indigo-600 text-white text-[10px] font-extrabold flex items-center justify-center leading-none shadow-2xs"
          >
            {displayEmailCount}
          </span>
        )}
      </div>

      {/* 2. Profile Hover Card */}
      {isHovered && (
        <div
          className="absolute right-0 top-full mt-2 w-72 bg-white rounded-2xl shadow-xl border border-slate-200/90 z-50 overflow-hidden animate-fade-in text-slate-900"
          onMouseEnter={handleMouseEnter}
          onMouseLeave={handleMouseLeave}
        >
          <div className="h-12 bg-gradient-to-r from-slate-900 via-indigo-900 to-indigo-950" />

          <div className="px-4 pb-4 pt-0 relative">
            <div className="relative -mt-7 mb-2.5 inline-block">
              <img
                src={profile.avatar}
                alt={profile.name}
                className="w-14 h-14 rounded-full object-cover border-3 border-white shadow-md bg-white"
              />
              <div
                className="absolute bottom-0.5 right-0.5 w-3.5 h-3.5 rounded-full bg-emerald-500 border-2 border-white shadow-2xs"
                title="Active"
              />
            </div>

            <div>
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-black text-slate-900 tracking-tight truncate">
                  {profile.name}
                </h3>

                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setIsHovered(false);
                    if (onOpenOrgChart) onOpenOrgChart();
                  }}
                  title="View Organization Hierarchy"
                  className="p-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-600 border border-indigo-200/70 transition-all shadow-2xs hover:scale-105 shrink-0 cursor-pointer"
                >
                  <Network className="h-3.5 w-3.5" />
                </button>
              </div>

              <p className="text-xs font-semibold text-indigo-600 mt-0.5 truncate">
                {profile.designation}
              </p>

              <div className="mt-1.5">
                <span className="inline-block px-2 py-0.5 rounded text-[10px] font-extrabold uppercase bg-slate-100 text-slate-700 border border-slate-200">
                  {profile.role}
                </span>
              </div>
            </div>

            <div className="mt-3 pt-2.5 border-t border-slate-100 space-y-1.5 text-xs">
              <div className="flex items-center gap-2 text-slate-600">
                <Mail className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                <span className="font-semibold text-slate-800 truncate text-[11px]">
                  {profile.email}
                </span>
              </div>
              <div className="flex items-center gap-2 text-slate-600">
                <Building2 className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                <span className="truncate text-[11px]">{profile.entity}</span>
              </div>
            </div>

            {/* Company Email Inbox Action Button */}
            <div className="mt-3 pt-2.5 border-t border-slate-100">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setIsHovered(false);
                  if (onOpenEmails) onOpenEmails();
                }}
                className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-blue-50 hover:bg-blue-100/80 text-blue-800 border border-blue-200/80 text-xs font-bold transition-all shadow-2xs cursor-pointer group"
              >
                <span className="flex items-center gap-2">
                  <Mail className="h-3.5 w-3.5 text-blue-600 group-hover:scale-110 transition-transform" />
                  <span>Company Emails</span>
                </span>
                {displayEmailCount > 0 && (
                  <span className="px-1.5 py-0.5 rounded-full bg-blue-600 text-white text-[10px] font-extrabold leading-none">
                    {displayEmailCount}
                  </span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
