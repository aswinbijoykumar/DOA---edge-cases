import React, { useState, useMemo, useRef, useEffect } from 'react';
import { 
  mockDoaData as initialDoaData,
  functionTaxonomy,
  authorityTaxonomy
} from './data/doaData';
import { formatDateDDMMYY, parseRecordDate, matchesLastUpdatedFilter } from './utils/dateUtils';
import { api, getStoredUser, setStoredUser, removeStoredToken, getStoredToken } from './services/api';
import LoginPage from './components/LoginPage';
import NormalUserDashboard from './components/dashboards/NormalUserDashboard';
import GovernanceTeamDashboard from './components/dashboards/GovernanceTeamDashboard';
import DoaAdminDashboard from './components/dashboards/DoaAdminDashboard';
import SystemAdminDashboard from './components/dashboards/SystemAdminDashboard';
import ChatbotWidget from './components/ChatbotWidget';
import ExceptionWorkflowInbox from './components/supplementary/ExceptionWorkflowInbox';
import SysAdminPlatformWorkbench from './components/exceptions/SysAdminPlatformWorkbench';
import PolicyRepositoryPage from './components/policies/PolicyRepositoryPage';
import AuthorityChainBuilder from './components/AuthorityChainBuilder';
import UserProfilePill from './components/common/UserProfilePill';
import OrgChartModal from './components/common/OrgChartModal';
import CompanyEmailModal from './components/common/CompanyEmailModal';
import { ProposalWorkflowTracker } from './components/common/ProposalWorkflowTracker';
import nexusLogo from './assets/nexus-logo.jpg';
import proNexusBrand from './assets/pro-nexus-brand.png';
import { 
  FileSpreadsheet,
  Search, 
  Plus, 
  Trash2, 
  Edit3, 
  CheckCircle, 
  X, 
  ChevronRight, 
  ChevronDown,
  Info, 
  SlidersHorizontal, 
  Filter, 
  Database, 
  AlertCircle,
  FileText,
  Briefcase,
  Layers,
  Sparkles,
  ShieldAlert,
  Coins,
  ArrowRight,
  ShieldCheck,
  Check,
  HelpCircle,
  GitPullRequest,
  History,
  User,
  LogOut,
  RefreshCw,
  Clock,
  CheckCheck,
  XCircle,
  Send,
  Eye,
  ArrowUpRight,
  Paperclip,
  BookOpen,
  AlertOctagon,
  Download,
  ArrowUp,
  CheckCircle2
} from 'lucide-react';


// Helper to format authority chains with leftward flow arrows
function formatAuthorityFlow(str) {
  if (!str) return 'A';
  return str.replace(/[➔→]|->/g, '←');
}

// Custom Dropdown with Radio Buttons inside each option
function RadioDropdown({
  selectedValue,
  options = [],
  onChange,
  placeholder = 'Select...',
  disabled = false,
  disabledPlaceholder = 'Not Applicable',
  accentColor = 'teal'
}) {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    function handleClickOutside(event) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const selectedOption = options.find(o => o.value === selectedValue);

  if (disabled) {
    return (
      <div className="w-full text-xs border border-slate-200 rounded-xl p-2.5 bg-slate-100 text-slate-500 font-medium truncate h-[38px] flex items-center shadow-2xs">
        {disabledPlaceholder}
      </div>
    );
  }

  const borderClass = 
    accentColor === 'indigo' ? 'border-indigo-200/90 hover:border-indigo-400' :
    accentColor === 'amber' ? 'border-amber-200/90 hover:border-amber-400' :
    'border-slate-200 hover:border-teal-400';

  const radioAccent = 
    accentColor === 'indigo' ? 'text-indigo-600 accent-indigo-600' :
    accentColor === 'amber' ? 'text-amber-600 accent-amber-600' :
    'text-teal-600 accent-teal-600';

  const activeOptionBg = 
    accentColor === 'indigo' ? 'bg-indigo-50/90 text-indigo-900 border-indigo-200' :
    accentColor === 'amber' ? 'bg-amber-50/90 text-amber-900 border-amber-200' :
    'bg-teal-50/90 text-teal-900 border-teal-200';

  return (
    <div className="relative w-full" ref={dropdownRef}>
      {/* Dropdown Trigger Box */}
      <button
        type="button"
        onClick={() => setIsOpen(prev => !prev)}
        className={`w-full text-xs font-semibold border ${borderClass} rounded-xl p-2.5 bg-white text-slate-800 flex items-center justify-between shadow-2xs transition-all text-left h-[38px] focus:outline-none focus:ring-2 focus:ring-teal-500/20`}
      >
        <span className="truncate pr-2">
          {selectedOption ? selectedOption.label : placeholder}
        </span>
        <ChevronDown className={`h-4 w-4 text-slate-400 flex-shrink-0 transition-transform duration-200 ${isOpen ? 'transform rotate-180 text-teal-600' : ''}`} />
      </button>

      {/* Floating Menu with Radio Buttons on each item */}
      {isOpen && (
        <div className="absolute top-full left-0 right-0 mt-1.5 bg-white border border-slate-200 rounded-xl shadow-xl z-50 max-h-60 overflow-y-auto p-1.5 space-y-1 animate-fade-in divide-y divide-slate-50">
          {options.map((opt) => {
            const isChecked = selectedValue === opt.value;
            return (
              <label
                key={opt.value}
                onClick={() => {
                  onChange(opt.value);
                  setIsOpen(false);
                }}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs cursor-pointer transition-all ${
                  isChecked 
                    ? `${activeOptionBg} font-bold shadow-2xs border` 
                    : 'text-slate-700 hover:bg-slate-50 hover:text-slate-900 border border-transparent'
                }`}
              >
                <input
                  type="radio"
                  name={`radio_dropdown_${accentColor}`}
                  value={opt.value}
                  checked={isChecked}
                  onChange={() => {
                    onChange(opt.value);
                    setIsOpen(false);
                  }}
                  className={`h-3.5 w-3.5 ${radioAccent} border-slate-300`}
                />
                <div className="flex flex-col min-w-0 flex-1">
                  <span className="truncate">{opt.label}</span>
                  {opt.subtext && (
                    <span className="text-[10px] text-slate-400 font-normal truncate">{opt.subtext}</span>
                  )}
                </div>
              </label>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function App() {
  // Navigation State

  const [activeTab, setActiveTab] = useState('overview');
  const [showOrgChartModal, setShowOrgChartModal] = useState(false); // 'overview' | 'search' | 'request' | 'queue' | 'audit'
  const [showEmailModal, setShowEmailModal] = useState(false);
  
  // Authentication State (starts from stored user session or null, requiring manual login)
  const [currentUser, setCurrentUser] = useState(() => {
    return getStoredUser() || null;
  });

  // Role Route Definitions according to requirements:
  // Dedicated routes for all 7 user personas + enterprise admins:
  // 1. Requestor: /login/requestor
  // 2. Process Owner: /login/process-owner
  // 3. Department Owner: /login/dept-owner
  // 4. Authority Owner: /login/authority-owner
  // 5. Reviewer: /login/reviewer
  // 6. Approver: /login/approver
  // 7. Audit Read-Only: /login/audit
  // 8. Governance Team: /login/governance
  // 9. DOA Administrator: /login/doa-admin
  // 10. System Administrator: /login/system-admin
  const ROLE_ROUTES = {
    // 7 Personas
    FRONTEND_USER: '/login/requestor',
    PROCESS_OWNER: '/login/process-owner',
    DEPT_OWNER: '/login/dept-owner',
    AUTHORITY_OWNER: '/login/authority-owner',
    REVIEWER: '/login/reviewer',
    APPROVER: '/login/approver',
    AUDIT_READONLY: '/login/audit',
    // Fallback role keys
    NORMAL_USER: '/login/requestor',
    GOVERNANCE_TEAM: '/login/governance',
    GOVERNANCE_ADMIN: '/login/governance',
    DOA_ADMINISTRATOR: '/login/doa-admin',
    DOA_ADMIN: '/login/doa-admin',
    SYSTEM_ADMINISTRATOR: '/login/system-admin',
    SYS_ADMIN: '/login/system-admin',
    ADMIN: '/login/system-admin'
  };

  const ROUTE_TO_ROLE = {
    '/login/requestor': 'FRONTEND_USER',
    '/login/process-owner': 'PROCESS_OWNER',
    '/login/dept-owner': 'DEPT_OWNER',
    '/login/authority-owner': 'AUTHORITY_OWNER',
    '/login/reviewer': 'REVIEWER',
    '/login/approver': 'APPROVER',
    '/login/audit': 'AUDIT_READONLY',
    '/login/normaluser': 'FRONTEND_USER',
    '/login/governance': 'GOVERNANCE_TEAM',
    '/login/doa-admin': 'DOA_ADMINISTRATOR',
    '/login/system-admin': 'SYSTEM_ADMINISTRATOR'
  };

  // Current URL path tracking
  const [currentPath, setCurrentPath] = useState(() => {
    const p = window.location.pathname.replace(/\/+$/, '') || '/';
    return p;
  });

  // Keep currentPath in sync with browser forward/back buttons
  useEffect(() => {
    const handlePopState = () => {
      const p = window.location.pathname.replace(/\/+$/, '') || '/';
      setCurrentPath(p);
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const navigateTo = (path) => {
    if (window.location.pathname !== path) {
      window.history.pushState({}, '', path);
    }
    setCurrentPath(path);
  };

  const isPolicyAdminUser = (userObj) => {
    if (!userObj) return false;
    return [
      'GOVERNANCE_TEAM',
      'GOVERNANCE_ADMIN',
      'DOA_ADMINISTRATOR',
      'DOA_ADMIN',
      'SYSTEM_ADMINISTRATOR',
      'SYS_ADMIN',
      'ADMIN'
    ].includes(userObj.role);
  };

  const getPolicyViewRoute = (userObj) =>
    isPolicyAdminUser(userObj) ? '/policy-view/governance' : '/policy-view/user';

  const getWorkspaceRoute = (userObj) => {
    const userKey = userObj.persona_type || (userObj.role === 'ADMIN' ? 'SYSTEM_ADMINISTRATOR' : userObj.role);
    return ROLE_ROUTES[userKey] || (userObj.role === 'ADMIN' ? '/login/system-admin' : ROLE_ROUTES[userObj.role] || '/login/requestor');
  };

  // Route Protection & Synchronization Guard
  // 1. If unauthenticated and not on /login, redirect to /login
  // 2. If authenticated:
  //    - If on /login or root (/), redirect to dedicated role landing page
  //    - If on /policy-view/*, enforce Normal User vs Governance/DOA/Sys Admin route isolation
  //    - If attempting to access another role's landing route, redirect to user's assigned role route with a warning toast
  //    - If user is on their role's route or tab, keep in sync
  useEffect(() => {
    if (!currentUser) {
      if (currentPath !== '/login') {
        navigateTo('/login');
      }
    } else {
      const userKey = currentUser.persona_type || (currentUser.role === 'ADMIN' ? 'SYSTEM_ADMINISTRATOR' : currentUser.role);
      const expectedRoute = getWorkspaceRoute(currentUser);

      // If user is at /login or /
      if (currentPath === '/login' || currentPath === '/') {
        navigateTo(expectedRoute);
        return;
      }

      // If user is accessing a Policy View route
      if (currentPath.startsWith('/policy-view')) {
        const expectedPolicyRoute = getPolicyViewRoute(currentUser);
        if (currentPath !== expectedPolicyRoute) {
          addToast(`Access restricted: Redirected to your authorized Policy View (${expectedPolicyRoute}).`, 'error');
          navigateTo(expectedPolicyRoute);
        }
        return;
      }

      // If user accesses one of the role routes
      const targetRoleForPath = ROUTE_TO_ROLE[currentPath];
      if (targetRoleForPath) {
        const matchesPersona = currentUser.persona_type && currentUser.persona_type === targetRoleForPath;
        const matchesRole = currentUser.role === targetRoleForPath || (currentUser.role === 'ADMIN' && targetRoleForPath === 'SYSTEM_ADMINISTRATOR');
        if (!matchesPersona && !matchesRole) {
          addToast(`Access restricted: Redirected to your authorized ${ROLE_CONFIGS[currentUser.role]?.label || userKey} landing route (${expectedRoute}).`, 'error');
          navigateTo(expectedRoute);
        }
      }
    }
  }, [currentUser, currentPath]);

  // Handle successful manual login from LoginPage:
  // Detects the user's backend role and persona to route directly to their specific task view or Policy View
  const handleLoginSuccess = (userObj, redirectMode = 'workspace') => {
    setCurrentUser(userObj);
    setStoredUser(userObj);
    addToast(`Logged in successfully as ${userObj.full_name} (${userObj.designation || userObj.role})`, 'success');
    
    // First landing page on login for all personas must be 'overview'
    setActiveTab('overview');

    if (redirectMode === 'policy_view') {
      navigateTo(getPolicyViewRoute(userObj));
      return;
    }

    // Redirect to role/persona-specific landing route
    navigateTo(getWorkspaceRoute(userObj));
  };

  // Handle explicit manual logout:
  // Clears tokens and redirects back to /login
  const handleLogout = () => {
    removeStoredToken();
    setCurrentUser(null);
    setActiveTab('overview');
    setSelectedRecord(null);
    setChangeRequests([]);
    setAuditLogs([]);
    navigateTo('/login');
    addToast('Logged out of session', 'info');
  };

  // Backend Loading & Error States
  const [isAuthSwitching, setIsAuthSwitching] = useState(false);
  const [isLoadingDoa, setIsLoadingDoa] = useState(false);
  const [isLoadingQueue, setIsLoadingQueue] = useState(false);
  const [isLoadingAudit, setIsLoadingAudit] = useState(false);
  const [backendError, setBackendError] = useState(null);

  // Data State (populated strictly from RBAC-scoped backend API)
  const [doaRecords, setDoaRecords] = useState([]);
  const [backendSummary, setBackendSummary] = useState(null);
  const [userDashboardStats, setUserDashboardStats] = useState(null);
  const [govDashboardStats, setGovDashboardStats] = useState(null);
  const [doaAdminStats, setDoaAdminStats] = useState(null);
  const [sysAdminStats, setSysAdminStats] = useState(null);
  const [changeRequests, setChangeRequests] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [recordVersions, setRecordVersions] = useState([]);

  // Diff Modal State
  const [activeDiffCR, setActiveDiffCR] = useState(null);
  const [diffDetails, setDiffDetails] = useState(null);
  const [isLoadingDiff, setIsLoadingDiff] = useState(false);
  const [diffRejectBoxOpen, setDiffRejectBoxOpen] = useState(false);
  const [diffRejectComment, setDiffRejectComment] = useState('');

  // Search & Filtering State (Parent / Child Function Filters)
  const [filterParentFunction, setFilterParentFunction] = useState('All'); // 'All' | 'Finance' | 'Risk'
  const [filterChildBusinessLine, setFilterChildBusinessLine] = useState('');
  const [filterKeyNonKey, setFilterKeyNonKey] = useState('All'); // 'All' | 'Key' | 'Non-Key'
  const [filterRegulatory, setFilterRegulatory] = useState('All'); // 'All' | 'Y' | 'N'
  const [filterFinancial, setFilterFinancial] = useState('All'); // 'All' | 'Financial' | 'Non-Financial'
  const [filterLastUpdated, setFilterLastUpdated] = useState('All'); // 'All' | 'yesterday' | '7days' | '15days' | '30days'
  const [searchQuery, setSearchQuery] = useState('');
  const searchTableBodyRef = useRef(null);
  const searchTableWrapperRef = useRef(null);
  const searchTableScrollContainerRef = useRef(null);
  const stickyHeaderScrollRef = useRef(null);
  const mainHeaderRef = useRef(null);
  const [searchTableScrolled, setSearchTableScrolled] = useState(false);
  const [isOuterHeaderSticky, setIsOuterHeaderSticky] = useState(false);
  const [stickyHeaderMetrics, setStickyHeaderMetrics] = useState({ width: 0, left: 0, top: 0 });

  // Outer Page Scroll Listener to keep Search DOA table header sticky when scrolling page
  useEffect(() => {
    if (activeTab !== 'search') {
      setIsOuterHeaderSticky(false);
      return;
    }

    const updateStickyMetrics = () => {
      if (!searchTableWrapperRef.current) return;
      const rect = searchTableWrapperRef.current.getBoundingClientRect();
      const navbarHeight = mainHeaderRef.current ? mainHeaderRef.current.offsetHeight : 88;
      
      const shouldStick = (rect.top + 56) <= navbarHeight && rect.bottom > (navbarHeight + 60);
      setIsOuterHeaderSticky(shouldStick);
      
      if (shouldStick) {
        setStickyHeaderMetrics({
          width: rect.width,
          left: rect.left,
          top: navbarHeight
        });

        if (searchTableScrollContainerRef.current && stickyHeaderScrollRef.current) {
          if (stickyHeaderScrollRef.current.scrollLeft !== searchTableScrollContainerRef.current.scrollLeft) {
            stickyHeaderScrollRef.current.scrollLeft = searchTableScrollContainerRef.current.scrollLeft;
          }
        }
      }
    };

    window.addEventListener('scroll', updateStickyMetrics, { passive: true });
    window.addEventListener('resize', updateStickyMetrics, { passive: true });
    updateStickyMetrics();

    return () => {
      window.removeEventListener('scroll', updateStickyMetrics);
      window.removeEventListener('resize', updateStickyMetrics);
    };
  }, [activeTab]);

  const handleTableHorizontalScroll = (e) => {
    if (stickyHeaderScrollRef.current && stickyHeaderScrollRef.current.scrollLeft !== e.currentTarget.scrollLeft) {
      stickyHeaderScrollRef.current.scrollLeft = e.currentTarget.scrollLeft;
    }
  };

  const handleStickyHorizontalScroll = (e) => {
    if (searchTableScrollContainerRef.current && searchTableScrollContainerRef.current.scrollLeft !== e.currentTarget.scrollLeft) {
      searchTableScrollContainerRef.current.scrollLeft = e.currentTarget.scrollLeft;
    }
  };

  // Executive Decision Modal State (Obligatory Rationale Dialog)
  const [decisionModal, setDecisionModal] = useState({
    isOpen: false,
    crId: null,
    action: 'APPROVE', // 'APPROVE' or 'REJECT'
    rationale: ''
  });
  
  // Inspector State (Detail drawer)
  const [selectedRecord, setSelectedRecord] = useState(null);
  
  // Delete Confirmation Modal State
  const [deleteModalRecord, setDeleteModalRecord] = useState(null);
  
  // New Request Form State
  const [actionMode, setActionMode] = useState('Add'); // 'Add' | 'Modify' | 'Delete'
  const [selectedModifyId, setSelectedModifyId] = useState('');
  
  const [formData, setFormData] = useState({
    parentFunction: 'Finance',
    businessLine: 'Bank Capital and Capital Management',
    decisionArea: '',
    keyNonKey: 'Key',
    regulatory: 'N',
    authority: '',
    rationale: '',
    attachPolicyDoc: '',
    attachedFile: null,
    noAttachmentReason: ''
  });

  // Proposed Authority Interactive Builder State
  const [selectedAuthParent, setSelectedAuthParent] = useState('boardCommittees'); // default parent
  const [selectedAuthChild, setSelectedAuthChild] = useState('AC'); // child 1 (e.g. Committee or Executive)
  const [selectedAuthOperator, setSelectedAuthOperator] = useState('E1'); // child 2 (operator code)
  const [isChildOpen, setIsChildOpen] = useState(true); // round button expands child dropdowns
  const [authorityChain, setAuthorityChain] = useState([]);

  // Toasts Notification State
  const [toasts, setToasts] = useState([]);

  const addToast = (message, type = 'success') => {
    const id = Date.now();
    setToasts(prev => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id));
    }, 4500);
  };

  // Supported 4 Prototype Roles
  const ROLE_CONFIGS = {
    NORMAL_USER: {
      role: 'NORMAL_USER',
      label: 'Normal User',
      email: 'user@doa.local',
      password: 'User@123',
      badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
      description: 'Search & filter published DOA, submit change requests, track own request status.'
    },
    GOVERNANCE_TEAM: {
      role: 'GOVERNANCE_TEAM',
      label: 'Governance Team',
      email: 'governance@doa.local',
      password: 'GovTeam@123',
      badgeClass: 'bg-blue-50 text-blue-700 border-blue-200',
      description: 'Review change requests, inspect Current vs Proposed diffs, audit trail oversight.'
    },
    DOA_ADMINISTRATOR: {
      role: 'DOA_ADMINISTRATOR',
      label: 'DOA Administrator',
      email: 'doaadmin@doa.local',
      password: 'DoaAdmin@123',
      badgeClass: 'bg-teal-50 text-teal-700 border-teal-200',
      description: 'Approve, reject, publish changes (create new DOA versions), archive master records.'
    },
    SYSTEM_ADMINISTRATOR: {
      role: 'SYSTEM_ADMINISTRATOR',
      label: 'System Administrator',
      email: 'sysadmin@doa.local',
      password: 'SysAdmin@123',
      badgeClass: 'bg-purple-50 text-purple-700 border-purple-200',
      description: 'System-level administration, database/ETL status, API health, audit ledger inspection.'
    }
  };

  // Switch User Profile / Role
  const handleSwitchUser = async (targetRoleKey) => {
    setIsAuthSwitching(true);
    const targetConfig = ROLE_CONFIGS[targetRoleKey] || ROLE_CONFIGS.NORMAL_USER;
    try {
      const res = await api.login(targetConfig.email, targetConfig.password);
      const userObj = {
        id: res.user_id,
        email: res.email,
        full_name: res.full_name,
        role: res.role,
        persona_type: res.persona_type || 'FRONTEND_USER',
        designation: res.designation || '',
        department: res.department || '',
        entity_id: res.entity_id || 'ENT-BH-01',
        allowed_domains: res.allowed_domains || '',
        permissions: res.permissions || null
      };
      setCurrentUser(userObj);
      addToast(`Switched account to ${userObj.full_name} (${targetConfig.label})`, 'success');
      
      // First landing page on account switch is 'overview'
      setActiveTab('overview');

      // Refresh active datasets with new credentials
      loadDoaRecords();
      loadDashboardSummary();
      loadChangeRequests();
      if (
        ['ADMIN', 'DOA_ADMINISTRATOR', 'SYSTEM_ADMINISTRATOR', 'GOVERNANCE_TEAM'].includes(userObj.role) ||
        ['AUDIT_READONLY', 'REVIEWER'].includes(userObj.persona_type)
      ) {
        loadAuditLogs();
      }
    } catch (err) {
      console.error("Login failed:", err);
      addToast(`Failed to switch to ${targetConfig.label}: ${err.message}`, 'error');
    } finally {
      setIsAuthSwitching(false);
    }
  };


  // Initial Auth verification: check if stored token & user exists
  useEffect(() => {
    const initAuth = async () => {
      const storedToken = getStoredToken();
      const storedUser = getStoredUser();
      if (storedToken && storedUser) {
        try {
          const profile = await api.getMe();
          setCurrentUser({
            id: profile.id,
            email: profile.email,
            full_name: profile.full_name,
            role: profile.role,
            persona_type: profile.persona_type || storedUser.persona_type || 'FRONTEND_USER',
            designation: profile.designation || storedUser.designation || '',
            department: profile.department || storedUser.department || '',
            entity_id: profile.entity_id || storedUser.entity_id || 'ENT-BH-01',
            allowed_domains: profile.allowed_domains || storedUser.allowed_domains || '',
            permissions: profile.permissions || storedUser.permissions || null
          });
        } catch (e) {
          console.warn("Session expired or invalid token:", e);
          removeStoredToken();
          setCurrentUser(null);
        }
      }
    };
    initAuth();
  }, []);

  // Fetch DOA Master Records from Backend API
  const loadDoaRecords = async () => {
    if (!currentUser) return;
    setIsLoadingDoa(true);
    try {
      const records = await api.getDoaRecords({ status: 'PUBLISHED' });
      if (Array.isArray(records)) {
        // Map backend snake_case to frontend camelCase while preserving all UI fields
        const mapped = records.map(r => ({
          ...r,
          parentFunction: r.parent_function || r.function,
          businessLine: r.business_line || r.category,
          keyNonKey: r.key_non_key,
          decisionArea: r.decision_area,
          boardOfDirectors: r.board_of_directors,
          subsidiaryBoard: r.subsidiary_board,
          boardCommittees: r.board_committees,
          boardCommitteesOp: r.board_committees_op,
          boardCommittees2: r.board_committees2,
          boardCommittees2Op: r.board_committees2_op,
          mgmtCommittees: r.mgmt_committees,
          mgmtCommitteesOp: r.mgmt_committees_op,
          mgmtCommittees2: r.mgmt_committees2,
          mgmtCommittees2Op: r.mgmt_committees2_op,
          cLevel1: r.c_level1,
          cLevel1Op: r.c_level1_op,
          cLevel2: r.c_level2,
          cLevel2Op: r.c_level2_op,
          compositeAuthority: r.composite_authority,
          currentVersion: r.current_version,
          lastUpdateDate: r.last_update_date || r.modified_at || (r.created_at ? (typeof r.created_at === 'string' ? r.created_at.slice(0, 10) : new Date(r.created_at).toISOString().slice(0, 10)) : r.effective_date) || '2026-02-15'
        }));
        setDoaRecords(mapped);
      }
      setBackendError(null);
    } catch (err) {
      console.warn("Using cached DOA records, backend unreachable:", err);
      setBackendError("FastAPI backend is offline or loading. Using local governance cache.");
    } finally {
      setIsLoadingDoa(false);
    }
  };

  // Fetch Dashboard Summary KPIs from Backend
  const loadDashboardSummary = async () => {
    if (!currentUser) return;
    try {
      const summary = await api.getDashboardSummary();
      setBackendSummary(summary);
    } catch (e) {
      // Graceful fallback to client calculation
    }
  };

  // Fetch Change Requests from Backend
  const loadChangeRequests = async () => {
    if (!currentUser) return;
    setIsLoadingQueue(true);
    const start = Date.now();
    try {
      const list = await api.getChangeRequests();
      setChangeRequests(list || []);
    } catch (e) {
      console.warn("Could not fetch change requests:", e);
    } finally {
      const elapsed = Date.now() - start;
      const minDuration = 600;
      if (elapsed < minDuration) {
        setTimeout(() => setIsLoadingQueue(false), minDuration - elapsed);
      } else {
        setIsLoadingQueue(false);
      }
    }
  };

  // Fetch Audit Logs from Backend (Elevated roles, Audit Read-Only, & 2LoD Reviewer)
  const isAuditRole = Boolean(currentUser && (
    ['ADMIN', 'SYSTEM_ADMINISTRATOR', 'DOA_ADMINISTRATOR', 'GOVERNANCE_TEAM'].includes(currentUser.role) ||
    ['AUDIT_READONLY', 'REVIEWER'].includes(currentUser.persona_type)
  ));

  // Centralized Frontend RBAC & ABAC Authority Helpers
  const allowedDomains = useMemo(() => {
    if (currentUser?.permissions?.allowed_domains?.length) {
      return currentUser.permissions.allowed_domains;
    }
    const raw = (currentUser?.allowed_domains || '').trim();
    if (raw && raw.toUpperCase() !== 'ALL') {
      return raw.split(',').map(s => s.trim()).filter(Boolean);
    }
    return ['Finance', 'Risk'];
  }, [currentUser]);

  const userEntityId = currentUser?.permissions?.entity_id || currentUser?.entity_id || 'ENT-BH-01';

  const canPropose = Boolean(
    currentUser && (
      currentUser.permissions
        ? currentUser.permissions.can_propose
        : (
          ['ADMIN', 'DOA_ADMINISTRATOR'].includes(currentUser.role) ||
          (currentUser.role === 'NORMAL_USER' && ['FRONTEND_USER', 'PROCESS_OWNER', 'DEPT_OWNER', 'AUTHORITY_OWNER'].includes(currentUser.persona_type))
        )
    )
  );

  const canMutateRecord = (rec) => {
    if (!canPropose || !rec) return false;
    const recDomain = rec.parentFunction || rec.parent_function || rec.function || 'Finance';
    if (!allowedDomains.some(d => recDomain.toLowerCase().includes(d.toLowerCase()))) {
      return false;
    }
    const canWriteAll = Boolean(
      currentUser?.permissions?.can_write_all_entities ||
      ['ADMIN', 'DOA_ADMINISTRATOR'].includes(currentUser?.role) ||
      userEntityId === 'ALL'
    );
    if (canWriteAll) return true;
    const recEntity = (rec.entity_id || 'ENT-BH-01').toUpperCase();
    return recEntity === userEntityId.toUpperCase();
  };

  const isOwnChangeRequest = (cr) => {
    if (!cr || !currentUser) return false;
    return (
      (cr.requester_email && currentUser.email && cr.requester_email.toLowerCase() === currentUser.email.toLowerCase()) ||
      (cr.requester_id && currentUser.id && cr.requester_id === currentUser.id)
    );
  };

  const loadAuditLogs = async () => {
    if (!isAuditRole) return;
    setIsLoadingAudit(true);
    const start = Date.now();
    try {
      const logs = await api.getAuditLogs();
      setAuditLogs(logs || []);
    } catch (e) {
      console.warn("Could not fetch audit logs:", e);
    } finally {
      const elapsed = Date.now() - start;
      const minDuration = 600;
      if (elapsed < minDuration) {
        setTimeout(() => setIsLoadingAudit(false), minDuration - elapsed);
      } else {
        setIsLoadingAudit(false);
      }
    }
  };

  // Fetch Role-Dedicated Dashboard Data from Backend
  const loadRoleDashboardData = async () => {
    if (!currentUser) return;
    try {
      if (currentUser.role === 'NORMAL_USER') {
        const stats = await api.getUserDashboard();
        setUserDashboardStats(stats);
      } else if (['GOVERNANCE_TEAM', 'GOVERNANCE_ADMIN'].includes(currentUser.role)) {
        const stats = await api.getGovernanceDashboard();
        setGovDashboardStats(stats);
      } else if (['DOA_ADMINISTRATOR', 'DOA_ADMIN'].includes(currentUser.role)) {
        const stats = await api.getDoaAdminDashboard();
        setDoaAdminStats(stats);
      } else if (['SYSTEM_ADMINISTRATOR', 'SYS_ADMIN', 'ADMIN'].includes(currentUser.role)) {
        const stats = await api.getSystemAdminDashboard();
        setSysAdminStats(stats);
      }
    } catch (e) {
      console.warn("Could not fetch role-specific dashboard data:", e);
    }
  };

  // Refresh active datasets on mount and role change
  useEffect(() => {
    if (currentUser) {
      // Explorer tab provides read-only view of all rules across all functions
      setFilterParentFunction('All');
      const formDomain = allowedDomains[0] || 'Finance';
      setFormData(prev => ({
        ...prev,
        parentFunction: formDomain,
        businessLine: (functionTaxonomy[formDomain] || [])[0] || prev.businessLine
      }));
      loadDoaRecords();
      loadDashboardSummary();
      loadRoleDashboardData();
      loadChangeRequests();
      if (
        ['ADMIN', 'SYSTEM_ADMINISTRATOR', 'SYS_ADMIN', 'DOA_ADMINISTRATOR', 'DOA_ADMIN', 'GOVERNANCE_TEAM', 'GOVERNANCE_ADMIN'].includes(currentUser.role) ||
        ['AUDIT_READONLY', 'REVIEWER'].includes(currentUser.persona_type)
      ) {
        loadAuditLogs();
      }
    }
  }, [currentUser?.role, currentUser?.id]);

  // Load versions whenever a record is inspected
  useEffect(() => {
    if (selectedRecord?.id) {
      api.getDoaVersions(selectedRecord.id)
        .then(v => setRecordVersions(v || []))
        .catch(() => setRecordVersions([]));
    } else {
      setRecordVersions([]);
    }
  }, [selectedRecord?.id]);

  // Helper to check if a decision text represents regulatory mandates
  const isRegulatoryMandated = (desc) => {
    if (!desc) return false;
    const descLower = desc.toLowerCase();
    const regulatoryKeywords = ["regulatory", "cbb", "central bank", "basel", "ca-", "auditor", "cfo", "breach", "ratio", "compliance", "fatf", "sanctions", "single obligor"];
    return regulatoryKeywords.some(k => descLower.includes(k));
  };

  // Helper to check if a record represents a Financial vs Non-Financial decision
  const isFinancialDecision = (record) => {
    if (!record) return false;
    if (typeof record.is_financial === 'boolean') return record.is_financial;
    if (typeof record.isFinancial === 'boolean') return record.isFinancial;
    if (record.financial_type) return record.financial_type.toLowerCase() === 'financial';
    if (record.financialType) return record.financialType.toLowerCase() === 'financial';
    
    const desc = (record.decisionArea || record.decision_area || '').toLowerCase();
    
    // 1. Explicit currency and monetary threshold patterns
    if (/\b(usd|bhd|sar|\$|million|billion|thousand|cap limit|thresholds?|liability above|liability below|assets above|write-offs? above)\b/i.test(desc)) {
      return true;
    }
    
    // 2. Direct financial operations, capital allocation, loans, budgets, provisioning
    if (/\b(share capital|shares|dividend|reserves for the bank|disposal of more than 50%|annual budget|regulatory capital|funding programmes|tier one|tier two|capital increase in subsidiary|capital allocated to branches|syndicated loan|single obligor credit limit|loan underwriting|var limits|stop-loss|ecl specific provisioning|npl write-offs|acquisition of non-financial assets|funds transfer pricing)\b/i.test(desc)) {
      return true;
    }
    
    return false;
  };

  // KPI calculations with backend synchronization
  const kpis = useMemo(() => {
    if (backendSummary) {
      return {
        sourceRecords: backendSummary.total_published,
        sourceColumns: 7,
        keyDecisions: backendSummary.key_decisions_count,
        regulatoryMandated: backendSummary.regulatory_mandated_count,
        riskRecordsCount: backendSummary.risk_records_count,
        financeRecordsCount: backendSummary.finance_records_count,
        pendingRequests: backendSummary.pending_requests,
        approvedRequests: backendSummary.approved_requests,
        publishedRequests: backendSummary.published_requests
      };
    }
    const sourceRecords = doaRecords.length;
    const sourceColumns = 7;
    const keyDecisions = doaRecords.filter(r => r.keyNonKey === 'Key').length;
    const regulatoryMandated = doaRecords.filter(r => r.regulatory === 'Y' || isRegulatoryMandated(r.decisionArea)).length;
    const riskRecordsCount = doaRecords.filter(r => r.parentFunction === 'Risk' || r.function === 'Risk').length;
    const financeRecordsCount = doaRecords.filter(r => r.parentFunction === 'Finance' || r.function === 'Finance').length;
    
    return {
      sourceRecords,
      sourceColumns,
      keyDecisions,
      regulatoryMandated,
      riskRecordsCount,
      financeRecordsCount,
      pendingRequests: changeRequests.filter(c => c.status === 'SUBMITTED').length,
      approvedRequests: changeRequests.filter(c => c.status === 'APPROVED').length,
      publishedRequests: changeRequests.filter(c => c.status === 'PUBLISHED').length
    };
  }, [doaRecords, backendSummary, changeRequests]);


  // All business line functions available across the DOA Matrix (Read-Only Explorer)
  const allAvailableFunctions = useMemo(() => {
    const funcs = new Set(Object.keys(functionTaxonomy));
    doaRecords.forEach(r => {
      const f = r.parentFunction || r.function;
      if (f) funcs.add(f);
    });
    return Array.from(funcs);
  }, [doaRecords]);

  // Active child business lines for Search Filter mapped to selected Function
  const availableChildCategoriesForFilter = useMemo(() => {
    if (filterParentFunction && filterParentFunction !== 'All') {
      const cats = new Set(functionTaxonomy[filterParentFunction] || []);
      doaRecords.forEach(r => {
        const parent = r.parentFunction || r.function;
        if (parent && parent.toLowerCase() === filterParentFunction.toLowerCase()) {
          const cat = r.category || r.businessLine;
          if (cat) cats.add(cat);
          const bl = r.businessLine || r.category;
          if (bl) cats.add(bl);
        }
      });
      return Array.from(cats).filter(Boolean);
    }
    const allTaxonomyCats = Object.values(functionTaxonomy).flat();
    const allCats = new Set(allTaxonomyCats);
    doaRecords.forEach(r => {
      const cat = r.category || r.businessLine;
      if (cat) allCats.add(cat);
      const bl = r.businessLine || r.category;
      if (bl) allCats.add(bl);
    });
    return Array.from(allCats).filter(Boolean);
  }, [filterParentFunction, doaRecords]);

  // Active child business lines for New Request Form
  const availableChildCategoriesForForm = useMemo(() => {
    if (formData.parentFunction === 'Risk') {
      return functionTaxonomy.Risk || [];
    }
    return functionTaxonomy.Finance || [];
  }, [formData.parentFunction]);

  // Current active parent definition in Authority Taxonomy
  const currentAuthParentDef = useMemo(() => {
    return authorityTaxonomy.parents.find(p => p.id === selectedAuthParent) || authorityTaxonomy.parents[0];
  }, [selectedAuthParent]);

  // Handle Parent Authority selection change
  const handleAuthParentChange = (parentId) => {
    setSelectedAuthParent(parentId);
    const parentDef = authorityTaxonomy.parents.find(p => p.id === parentId);
    if (parentDef) {
      if (parentDef.hasChildDropdown && parentDef.children && parentDef.children.length > 0) {
        setSelectedAuthChild(parentDef.children[0].code);
      } else {
        setSelectedAuthChild('');
      }
      if (parentDef.operators && parentDef.operators.length > 0) {
        setSelectedAuthOperator(parentDef.defaultOperator || parentDef.operators[0].code);
      }
    }
    // Automatically open child on parent select or when round button is active
    setIsChildOpen(true);
  };

  // Add constructed authority item to compound authority chain
  const handleAddAuthorityToChain = () => {
    const parentDef = currentAuthParentDef;
    let display = '';
    let childObj = null;

    if (parentDef.hasChildDropdown && selectedAuthChild) {
      childObj = parentDef.children.find(c => c.code === selectedAuthChild);
      const childCode = childObj ? childObj.code : selectedAuthChild;
      display = `${childCode} (${selectedAuthOperator})`;
    } else {
      display = `${parentDef.name.split(' ')[0]} (${selectedAuthOperator})`;
    }

    const newItem = {
      parentName: parentDef.name,
      childName: childObj ? childObj.name : '',
      operator: selectedAuthOperator,
      display
    };

    const newChain = [...authorityChain, newItem];
    setAuthorityChain(newChain);
    
    // Update formData authority string
    const chainStr = [...newChain].reverse().map(c => c.display).join(' ← ');
    setFormData(prev => ({ ...prev, authority: chainStr }));
    addToast(`Added '${display}' to proposed authority chain`, 'info');
  };

  // Remove item from authority chain
  const handleRemoveFromChain = (indexToRemove) => {
    const newChain = authorityChain.filter((_, idx) => idx !== indexToRemove);
    setAuthorityChain(newChain);
    const chainStr = newChain.length > 0 ? [...newChain].reverse().map(c => c.display).join(' ← ') : '';
    setFormData(prev => ({ ...prev, authority: chainStr }));
  };

  // Cascading Filter Logic for DoA Matrix Table
  const filteredRecords = useMemo(() => {
    return doaRecords
      .filter(record => {
        // Filter 1: Parent Function (Risk / Finance / All)
        if (filterParentFunction !== 'All') {
          const recParent = (record.parentFunction || record.function || '').toLowerCase();
          if (!recParent.includes(filterParentFunction.toLowerCase())) {
            return false;
          }
        }

        // Filter 2: Child Business Line / Process
        if (filterChildBusinessLine !== '') {
          const recCat = record.category || record.businessLine || '';
          const recBLine = record.businessLine || record.category || '';
          if (recCat !== filterChildBusinessLine && recBLine !== filterChildBusinessLine) {
            return false;
          }
        }

        // Filter 3: Key / Non-Key
        if (filterKeyNonKey !== 'All') {
          if ((record.keyNonKey || '').toLowerCase() !== filterKeyNonKey.toLowerCase()) {
            return false;
          }
        }

        // Filter 4: Regulatory Mandated
        if (filterRegulatory !== 'All') {
          const isReg = record.regulatory === 'Y' || isRegulatoryMandated(record.decisionArea);
          if (filterRegulatory === 'Y' && !isReg) {
            return false;
          }
          if (filterRegulatory === 'N' && isReg) {
            return false;
          }
        }

        // Filter 5: Financial / Non-Financial
        if (filterFinancial !== 'All') {
          const isFin = isFinancialDecision(record);
          if (filterFinancial === 'Financial' && !isFin) {
            return false;
          }
          if (filterFinancial === 'Non-Financial' && isFin) {
            return false;
          }
        }

        // Filter 6: Last Updated Date Range
        if (filterLastUpdated !== 'All') {
          const recDate = record.lastUpdateDate || record.effective_date;
          if (!matchesLastUpdatedFilter(recDate, filterLastUpdated)) {
            return false;
          }
        }

        // Filter 7: Free-text search across decision area, ID, and authority
        const q = searchQuery.toLowerCase().trim();
        if (q === '') return true;

        const matchText = (record.decisionArea || '').toLowerCase().includes(q) ||
                          (record.shareholders || '').toLowerCase().includes(q) ||
                          (record.boardOfDirectors || '').toLowerCase().includes(q) ||
                          (record.compositeAuthority || '').toLowerCase().includes(q) ||
                          (record.id || '').toLowerCase().includes(q) ||
                          (record.comments || '').toLowerCase().includes(q);

        return matchText;
      })
      .sort((a, b) => {
        const dateA = parseRecordDate(a.lastUpdateDate || a.effective_date)?.getTime() || 0;
        const dateB = parseRecordDate(b.lastUpdateDate || b.effective_date)?.getTime() || 0;
        return dateB - dateA; // Descending order (newest first)
      });
  }, [doaRecords, filterParentFunction, filterChildBusinessLine, filterKeyNonKey, filterRegulatory, filterFinancial, filterLastUpdated, searchQuery]);

  // Group records by category / business line for hierarchical rendering
  const groupedRecords = useMemo(() => {
    const groups = {};
    filteredRecords.forEach(record => {
      const cat = record.category || record.businessLine || 'Other Governance Processes';
      if (!groups[cat]) {
        groups[cat] = [];
      }
      groups[cat].push(record);
    });
    return groups;
  }, [filteredRecords]);

  // Clear all filters within user's authorized domain scope
  const handleClearFilters = () => {
    setFilterParentFunction('All');
    setFilterChildBusinessLine('');
    setFilterKeyNonKey('All');
    setFilterRegulatory('All');
    setFilterFinancial('All');
    setFilterLastUpdated('All');
    setSearchQuery('');
    addToast('Filters reset to authorized scope', 'info');
  };

  // Handle Modify Select change
  const handleModifySelect = (id) => {
    setSelectedModifyId(id);
    const rec = doaRecords.find(r => r.id === id);
    if (rec) {
      const parentFunc = rec.parentFunction || rec.function || 'Finance';
      const availableCategories = functionTaxonomy[parentFunc] || functionTaxonomy.Finance;
      const bLine = rec.category || rec.businessLine || availableCategories[0];
      
      setFormData({
        parentFunction: parentFunc,
        businessLine: bLine,
        decisionArea: rec.decisionArea || '',
        keyNonKey: rec.keyNonKey || 'Key',
        regulatory: (rec.regulatory === 'Y' || isRegulatoryMandated(rec.decisionArea)) ? 'Y' : 'N',
        authority: rec.compositeAuthority || rec.shareholders || rec.boardOfDirectors || 'BoD (A)',
        rationale: rec.comments || rec.rationale || ''
      });
    }
  };

  // Perform Rule Deletion via Change Request
  const executeDeleteRecord = async (recordId) => {
    try {
      const target = doaRecords.find(r => r.id === recordId);
      const res = await api.createChangeRequest({
        request_type: 'DELETE',
        doa_id: recordId,
        department: target?.parentFunction || allowedDomains[0] || 'Finance',
        process: target?.businessLine || 'Governance Process',
        entity_id: target?.entity_id || (userEntityId === 'ALL' ? 'ENT-BH-01' : userEntityId),
        rationale: 'Formal retirement request submitted via DoA governance matrix',
        base_version: target?.currentVersion || 1,
        proposed_value: {
          id: recordId,
          status: 'ARCHIVED',
          comments: 'Scheduled for retirement'
        }
      });
      addToast(`Deletion proposal #${res.id} submitted for review & approval`, 'success');
      loadChangeRequests();
      loadDashboardSummary();
    } catch (err) {
      console.error("Delete request error:", err);
      addToast(`Delete proposal blocked: ${err.message || 'Unauthorized operation'}`, 'error');
    }
    if (selectedRecord && selectedRecord.id === recordId) {
      setSelectedRecord(null);
    }
    if (deleteModalRecord && deleteModalRecord.id === recordId) {
      setDeleteModalRecord(null);
    }
    if (selectedModifyId === recordId) {
      setSelectedModifyId('');
    }
  };

  // Form Submission via Backend Change Request API
  const handleFormSubmit = async (e) => {
    e.preventDefault();
    
    if (actionMode === 'Add' || actionMode === 'Modify') {
      if (!formData.attachPolicyDoc) {
        addToast('Please select Yes or No under Attach Policy Document, then attach a policy or state the reason.', 'error');
        return;
      }
      if (formData.attachPolicyDoc === 'yes' && !formData.attachedFile) {
        addToast('Please attach a policy document before submitting.', 'error');
        return;
      }
      if (formData.attachPolicyDoc === 'no' && !formData.noAttachmentReason?.trim()) {
        addToast('Please enter the reason why policy is not attached.', 'error');
        return;
      }
    }

    if (actionMode === 'Add') {
      if (!formData.decisionArea.trim()) {
        addToast('Please enter the Decision Area description', 'error');
        return;
      }

      const proposedPayload = {
        parent_function: formData.parentFunction,
        function: formData.parentFunction,
        business_line: formData.businessLine,
        category: formData.businessLine,
        key_non_key: formData.keyNonKey,
        decision_area: formData.decisionArea,
        shareholders: formData.authority.includes('Shareholders') ? formData.authority : '',
        board_of_directors: formData.authority.includes('BoD') ? formData.authority : '',
        composite_authority: formData.authority || 'BoD (A)',
        regulatory: formData.regulatory,
        comments: formData.rationale,
        rationale: formData.rationale,
        effective_date: '2026-01-01',
        review_date: '2027-01-01'
      };

      try {
        const attachmentsList = formData.attachPolicyDoc === 'yes' && formData.attachedFile
          ? [{ filename: formData.attachedFile.name, size: formData.attachedFile.size, uri: `file://${formData.attachedFile.name}` }]
          : [{ filename: "No_Policy_Document_Attached_Reason.txt", reason: formData.noAttachmentReason.trim(), type: "no-attachment-justification" }];

        const combinedRationale = formData.attachPolicyDoc === 'no'
          ? `${formData.rationale || 'New governance rule proposal'} | [No Policy Doc Reason]: ${formData.noAttachmentReason.trim()}`
          : (formData.rationale || 'New governance rule proposal');

        const res = await api.createChangeRequest({
          request_type: 'ADD',
          department: formData.parentFunction,
          process: formData.businessLine,
          entity_id: userEntityId === 'ALL' ? 'ENT-BH-01' : userEntityId,
          rationale: combinedRationale,
          base_version: 1,
          operational_impact: formData.operationalImpact || 'Operational impact verified against departmental framework.',
          attachments: attachmentsList,
          authoritative_source_ids: ['SRC-CBB-01'],
          proposed_value: proposedPayload
        });
        addToast(`New proposal #${res.id} submitted to Change Queue!`, 'success');
        loadChangeRequests();
        loadDashboardSummary();
        setActiveTab('queue');
      } catch (err) {
        console.error("Create request failed:", err);
        addToast(`Submission failed: ${err.message || 'Validation error'}`, 'error');
      }

      // Reset form fields
      setAuthorityChain([]);
      setFormData(prev => ({
        ...prev,
        decisionArea: '',
        authority: '',
        rationale: '',
        attachPolicyDoc: '',
        attachedFile: null,
        noAttachmentReason: ''
      }));
      
    } else if (actionMode === 'Modify') {
      if (!selectedModifyId) {
        addToast('Please select a rule proposal to modify', 'error');
        return;
      }

      const targetRec = doaRecords.find(r => r.id === selectedModifyId);
      const proposedPayload = {
        decision_area: formData.decisionArea,
        parent_function: formData.parentFunction,
        function: formData.parentFunction,
        business_line: formData.businessLine,
        category: formData.businessLine,
        key_non_key: formData.keyNonKey,
        regulatory: formData.regulatory,
        composite_authority: formData.authority,
        rationale: formData.rationale,
        comments: formData.rationale
      };

      try {
        const attachmentsList = formData.attachPolicyDoc === 'yes' && formData.attachedFile
          ? [{ filename: formData.attachedFile.name, size: formData.attachedFile.size, uri: `file://${formData.attachedFile.name}` }]
          : [{ filename: "No_Policy_Document_Attached_Reason.txt", reason: formData.noAttachmentReason.trim(), type: "no-attachment-justification" }];

        const combinedRationale = formData.attachPolicyDoc === 'no'
          ? `${formData.rationale || 'Policy revision request'} | [No Policy Doc Reason]: ${formData.noAttachmentReason.trim()}`
          : (formData.rationale || 'Policy revision request');

        const res = await api.createChangeRequest({
          request_type: 'MODIFY',
          doa_id: selectedModifyId,
          department: formData.parentFunction,
          process: formData.businessLine,
          entity_id: targetRec?.entity_id || (userEntityId === 'ALL' ? 'ENT-BH-01' : userEntityId),
          rationale: combinedRationale,
          base_version: targetRec?.currentVersion || 1,
          attachments: attachmentsList,
          authoritative_source_ids: ['SRC-CBB-01'],
          proposed_value: proposedPayload
        });
        addToast(`Modify request #${res.id} submitted to Change Queue!`, 'success');
        loadChangeRequests();
        loadDashboardSummary();
        setActiveTab('queue');
      } catch (err) {
        console.error("Modify request failed:", err);
        addToast(`Modify failed: ${err.message || 'Validation error'}`, 'error');
      }
      
    } else if (actionMode === 'Delete') {
      if (!selectedModifyId) {
        addToast('Please select a decision rule to delete', 'error');
        return;
      }

      const target = doaRecords.find(r => r.id === selectedModifyId);
      if (target) {
        setDeleteModalRecord(target);
      }
    }
  };

  // Inspect Diff for a Change Request
  const handleInspectDiff = async (cr) => {
    setActiveDiffCR(cr);
    setDiffRejectBoxOpen(false);
    setDiffRejectComment('');
    setIsLoadingDiff(true);
    try {
      const diff = await api.getChangeRequestDiff(cr.id);
      setDiffDetails(diff);
    } catch (err) {
      console.error("Error loading diff:", err);
      addToast(`Could not calculate diff: ${err.message}`, 'error');
      setDiffDetails(null);
    } finally {
      setIsLoadingDiff(false);
    }
  };

  // Decision Handlers: Approve / Reject with Mandatory Rationale
  const triggerDecisionModal = (crId, action) => {
    const defaultComment = action === 'APPROVE' 
      ? 'Approved in formal governance session; verified 4-eye workflow and operational impact.' 
      : 'Rejected during executive review; revisions required.';
    setDecisionModal({
      isOpen: true,
      crId,
      action,
      rationale: defaultComment
    });
  };

  const handleApproveCR = async (crId, comment) => {
    try {
      const rationaleText = comment || 'Approved by Board / Governance Committee';
      await api.approveChangeRequest(crId, rationaleText);
      addToast(`Change Request #${crId} formally APPROVED`, 'success');
      loadChangeRequests();
      loadDashboardSummary();
      loadRoleDashboardData();
      loadAuditLogs();
      if (activeDiffCR?.id === crId) {
        setActiveDiffCR(prev => ({ ...prev, status: 'APPROVED' }));
      }
    } catch (err) {
      addToast(`Approval failed: ${err.message}`, 'error');
    }
  };

  const handleRejectCR = async (crId, comment) => {
    try {
      const rationaleText = comment || 'Rejected during executive governance review';
      await api.rejectChangeRequest(crId, rationaleText);
      addToast(`Change Request #${crId} REJECTED`, 'info');
      loadChangeRequests();
      loadDashboardSummary();
      loadRoleDashboardData();
      loadAuditLogs();
      if (activeDiffCR?.id === crId) {
        setActiveDiffCR(prev => ({ ...prev, status: 'REJECTED' }));
      }
    } catch (err) {
      addToast(`Rejection failed: ${err.message}`, 'error');
    }
  };

  const handleConfirmDecision = async () => {
    if (!decisionModal.rationale.trim()) {
      addToast('Mandatory decision rationale is required.', 'error');
      return;
    }
    const { crId, action, rationale } = decisionModal;
    setDecisionModal({ isOpen: false, crId: null, action: 'APPROVE', rationale: '' });
    if (action === 'APPROVE') {
      await handleApproveCR(crId, rationale);
    } else {
      await handleRejectCR(crId, rationale);
    }
  };

  const handlePublishCR = async (crId) => {
    try {
      const res = await api.publishChangeRequest(crId);
      addToast(`Change Request #${crId} PUBLISHED! New master version active.`, 'success');
      loadChangeRequests();
      loadDoaRecords();
      loadDashboardSummary();
      loadAuditLogs();
      if (activeDiffCR?.id === crId) {
        setActiveDiffCR(null);
        setDiffDetails(null);
      }
    } catch (err) {
      if (err.status === 409) {
        addToast(`Conflict (409): ${err.data?.detail || 'Stale version detected. Record was updated previously.'}`, 'error');
      } else {
        addToast(`Publish failed: ${err.message}`, 'error');
      }
    }
  };


  if (!currentUser) {
    return (
      <>
        {/* Toast Notification Container for Login Page errors/notifications */}
        <div className="fixed top-5 right-5 z-50 flex flex-col gap-2">
          {toasts.map(toast => (
            <div 
              key={toast.id}
              className={`flex items-center gap-3 px-4 py-3 rounded-lg shadow-lg border text-sm transition-all duration-300 transform translate-y-0 animate-fade-in ${
                toast.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' :
                toast.type === 'error' ? 'bg-rose-50 border-rose-200 text-rose-800' :
                'bg-blue-50 border-blue-200 text-blue-800'
              }`}
            >
              {toast.type === 'success' && <CheckCircle className="h-5 w-5 text-emerald-500 flex-shrink-0" />}
              {toast.type === 'error' && <AlertCircle className="h-5 w-5 text-rose-500 flex-shrink-0" />}
              {toast.type === 'info' && <Info className="h-5 w-5 text-blue-500 flex-shrink-0" />}
              <span className="font-medium">{toast.message}</span>
              <button 
                onClick={() => setToasts(prev => prev.filter(t => t.id !== toast.id))}
                className="text-slate-400 hover:text-slate-600 ml-auto"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>
        <LoginPage onLoginSuccess={handleLoginSuccess} />
      </>
    );
  }

  if (currentPath === '/policy-view/user' || currentPath === '/policy-view/governance') {
    return (
      <PolicyRepositoryPage
        currentUser={currentUser}
        isGovernanceView={isPolicyAdminUser(currentUser)}
        onBackToWorkspace={() => navigateTo(getWorkspaceRoute(currentUser))}
        onLogout={handleLogout}
      />
    );
  }

  if (['DOA_ADMINISTRATOR', 'DOA_ADMIN'].includes(currentUser.role)) {
    return (
      <>
        {/* Toast Notification Container */}
        <div className="fixed top-5 right-5 z-50 flex flex-col gap-2">
          {toasts.map(toast => (
            <div 
              key={toast.id}
              className={`flex items-center gap-3 px-4 py-3 rounded-lg shadow-lg border text-sm transition-all duration-300 transform translate-y-0 animate-fade-in ${
                toast.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' :
                toast.type === 'error' ? 'bg-rose-50 border-rose-200 text-rose-800' :
                'bg-blue-50 border-blue-200 text-blue-800'
              }`}
            >
              {toast.type === 'success' && <CheckCircle className="h-5 w-5 text-emerald-500 flex-shrink-0" />}
              {toast.type === 'error' && <AlertCircle className="h-5 w-5 text-rose-500 flex-shrink-0" />}
              {toast.type === 'info' && <Info className="h-5 w-5 text-blue-500 flex-shrink-0" />}
              <span className="font-medium">{toast.message}</span>
              <button 
                onClick={() => setToasts(prev => prev.filter(t => t.id !== toast.id))}
                className="text-slate-400 hover:text-slate-600 ml-auto"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>

        {/* Dedicated DOA Administrator Cockpit with Topbar, Sidebar (9 sections), KPIs, and Panels */}
        <DoaAdminDashboard
          adminStats={doaAdminStats}
          currentUser={currentUser}
          doaRecords={doaRecords}
          changeRequests={changeRequests}
          auditLogs={auditLogs}
          onLogout={handleLogout}
          onInspectCR={(cr) => handleInspectDiff(cr)}
          onApproveCR={(crId) => handleApproveCR(crId)}
          onPublishCR={(crId) => handlePublishCR(crId)}
          onRejectCR={(crId) => handleRejectCR(crId)}
          onRefreshData={() => {
            loadDoaRecords();
            loadChangeRequests();
            loadAuditLogs();
            loadDashboardSummary();
            loadRoleDashboardData();
          }}
          functionTaxonomy={functionTaxonomy}
          authorityTaxonomy={authorityTaxonomy}
        />

        {/* Diff Modal for Side-by-Side Current vs Proposed Record Inspection */}
        {activeDiffCR && (
          <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
            <div className="bg-white rounded-2xl max-w-4xl w-full p-6 space-y-4 shadow-2xl border border-slate-200 max-h-[90vh] flex flex-col animate-fade-in">
              <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 bg-blue-50 text-blue-600 rounded-xl">
                    <GitPullRequest className="h-5 w-5" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-slate-800 text-sm">
                        Change Request #{activeDiffCR.id}: {activeDiffCR.department} &bull; {activeDiffCR.process}
                      </h3>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${
                        activeDiffCR.request_type === 'ADD' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' :
                        activeDiffCR.request_type === 'MODIFY' ? 'bg-blue-50 text-blue-700 border border-blue-200' :
                        'bg-rose-50 text-rose-700 border border-rose-200'
                      }`}>
                        {activeDiffCR.request_type}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400">
                      Comparing Base Version <strong className="text-slate-600">v{activeDiffCR.base_version || 1}</strong> with Proposed Changes
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setActiveDiffCR(null);
                    setDiffDetails(null);
                  }}
                  className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto space-y-4 pr-1">
                <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs">
                  <span className="font-bold text-slate-700">Governance Rationale:</span>
                  <p className="text-slate-600 mt-0.5 italic">
                    "{activeDiffCR.rationale || 'No rationale provided'}"
                  </p>
                  <div className="mt-2 pt-2 border-t border-slate-200 flex items-center justify-between text-[11px] text-slate-500">
                    <span>Requester: <strong>{activeDiffCR.requester_email}</strong></span>
                    <span>Target Base: <strong>v{activeDiffCR.base_version || 1}</strong></span>
                  </div>
                </div>

                <div>
                  <h4 className="font-bold text-xs text-slate-700 uppercase tracking-wider mb-2 flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-blue-500"></span>
                    Current vs. Proposed Changes
                  </h4>

                  {isLoadingDiff ? (
                    <div className="py-12 text-center text-slate-400 text-xs">
                      Computing field-level diff from backend...
                    </div>
                  ) : !diffDetails || !diffDetails.diff || diffDetails.diff.length === 0 ? (
                    <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-center text-xs text-slate-500">
                      No field-level discrepancies detected or this is a brand new rule proposal.
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {diffDetails.diff.map((d, idx) => (
                        <div key={idx} className="p-3 rounded-xl border border-slate-200 bg-white space-y-1.5 text-xs shadow-2xs">
                          <div className="flex items-center justify-between font-bold text-slate-700">
                            <span className="capitalize">{d.field.replace(/_/g, ' ')}</span>
                            <span className={`px-2 py-0.5 rounded text-[10px] uppercase font-extrabold ${
                              d.change_type === 'MODIFIED' ? 'bg-amber-50 text-amber-700 border border-amber-200' :
                              d.change_type === 'ADDED' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' :
                              'bg-rose-50 text-rose-700 border border-rose-200'
                            }`}>
                              {d.change_type}
                            </span>
                          </div>

                          <div className="grid grid-cols-2 gap-3 pt-1">
                            <div className="p-2.5 rounded-lg bg-rose-50/50 border border-rose-100/70">
                              <span className="text-[9px] uppercase font-bold text-rose-500 block mb-0.5">Current Value</span>
                              <span className="font-medium text-slate-700 break-words">
                                {d.current_value ? String(d.current_value) : <em className="text-slate-400 font-normal">None</em>}
                              </span>
                            </div>

                            <div className="p-2.5 rounded-lg bg-emerald-50/50 border border-emerald-100/70">
                              <span className="text-[9px] uppercase font-bold text-emerald-600 block mb-0.5">Proposed Value</span>
                              <span className="font-semibold text-slate-800 break-words">
                                {d.proposed_value ? String(d.proposed_value) : <em className="text-slate-400 font-normal">None</em>}
                              </span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-3">
                <span className="text-[11px] text-slate-400">
                  Status: <strong className="text-slate-700">{activeDiffCR.status}</strong>
                </span>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setActiveDiffCR(null);
                      setDiffDetails(null);
                    }}
                    className="px-4 py-2 text-xs font-bold text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors"
                  >
                    Close
                  </button>

                  {isOwnChangeRequest(activeDiffCR) ? (
                    <span className="px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-[11px] font-bold">
                      VAL-06 SoD: Authored by You (Independent Approval Required)
                    </span>
                  ) : (
                    <>
                      {activeDiffCR.status === 'SUBMITTED' && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleRejectCR(activeDiffCR.id)}
                            className="px-3 py-2 text-xs font-bold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-lg transition-colors flex items-center gap-1"
                          >
                            <X className="h-3.5 w-3.5" /> Reject
                          </button>
                          <button
                            type="button"
                            onClick={() => handleApproveCR(activeDiffCR.id)}
                            className="px-4 py-2 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                          >
                            <Check className="h-3.5 w-3.5" /> Approve
                          </button>
                        </>
                      )}

                      {activeDiffCR.status === 'APPROVED' && (
                        <button
                          type="button"
                          onClick={() => handlePublishCR(activeDiffCR.id)}
                          className="px-4 py-2 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                        >
                          <Send className="h-3.5 w-3.5" /> Publish New Version
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </>
    );
  }

  if (['GOVERNANCE_TEAM', 'GOVERNANCE_ADMIN'].includes(currentUser.role)) {
    return (
      <>
        {/* Toast Notification Container */}
        <div className="fixed top-5 right-5 z-50 flex flex-col gap-2">
          {toasts.map(toast => (
            <div 
              key={toast.id}
              className={`flex items-center gap-3 px-4 py-3 rounded-lg shadow-lg border text-sm transition-all duration-300 transform translate-y-0 animate-fade-in ${
                toast.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' :
                toast.type === 'error' ? 'bg-rose-50 border-rose-200 text-rose-800' :
                'bg-blue-50 border-blue-200 text-blue-800'
              }`}
            >
              {toast.type === 'success' && <CheckCircle className="h-5 w-5 text-emerald-500 flex-shrink-0" />}
              {toast.type === 'error' && <AlertCircle className="h-5 w-5 text-rose-500 flex-shrink-0" />}
              {toast.type === 'info' && <Info className="h-5 w-5 text-blue-500 flex-shrink-0" />}
              <span className="font-medium">{toast.message}</span>
              <button 
                onClick={() => setToasts(prev => prev.filter(t => t.id !== toast.id))}
                className="text-slate-400 hover:text-slate-600 ml-auto"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>

        {/* Dedicated Governance Team Cockpit (A16 to A20) */}
        <GovernanceTeamDashboard
          govStats={govDashboardStats}
          currentUser={currentUser}
          changeRequests={changeRequests}
          doaRecords={doaRecords}
          auditLogs={auditLogs}
          onLogout={handleLogout}
          onInspectCR={(cr) => handleInspectDiff(cr)}
          onRefreshData={() => {
            loadDoaRecords();
            loadChangeRequests();
            loadAuditLogs();
            loadDashboardSummary();
            loadRoleDashboardData();
          }}
        />
      </>
    );
  }


  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans select-none antialiased overscroll-none">
      {/* Toast Notification Container */}
      <div className="fixed top-5 right-5 z-50 flex flex-col gap-2">
        {toasts.map(toast => (
          <div 
            key={toast.id}
            className={`flex items-center gap-3 px-4 py-3 rounded-lg shadow-lg border text-sm transition-all duration-300 transform translate-y-0 animate-fade-in ${
              toast.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' :
              toast.type === 'error' ? 'bg-rose-50 border-rose-200 text-rose-800' :
              'bg-blue-50 border-blue-200 text-blue-800'
            }`}
          >
            {toast.type === 'success' && <CheckCircle className="h-5 w-5 text-emerald-500 flex-shrink-0" />}
            {toast.type === 'error' && <AlertCircle className="h-5 w-5 text-rose-500 flex-shrink-0" />}
            {toast.type === 'info' && <Info className="h-5 w-5 text-blue-500 flex-shrink-0" />}
            <span className="font-medium">{toast.message}</span>
            <button 
              onClick={() => setToasts(prev => prev.filter(t => t.id !== toast.id))}
              className="text-slate-400 hover:text-slate-600 ml-auto"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>

      {/* Main Header */}
      <header ref={mainHeaderRef} className="bg-white border-b border-slate-200 sticky top-0 z-30 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between py-2 gap-2.5">
            
            {/* Pro Nexus Branding */}
            <div className="flex items-center">
              <img 
                src={proNexusBrand} 
                alt="Pro Nexus - Delegation of Authority" 
                className="h-9 sm:h-10 w-auto object-contain cursor-pointer transition-transform" 
                onClick={() => {
                  setActiveTab('overview');
                  setSelectedRecord(null);
                }}
              />
            </div>

            {/* Active User Profile & Logout */}
            <div className="flex items-center gap-2">
              <UserProfilePill 
                currentUser={currentUser} 
                onOpenOrgChart={() => setShowOrgChartModal(true)}
                onOpenEmails={() => setShowEmailModal(true)}
              />

              <button
                type="button"
                onClick={handleLogout}
                title="Log out of session"
                className="flex items-center gap-1.5 px-3 py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-xl text-xs font-bold transition-all shadow-2xs"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Sign Out</span>
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 w-full">
        {/* Navigation Breadcrumb / Return to Overview for Personas using KPI Hero Card Navigation */}
        {(currentUser?.role === 'NORMAL_USER' || ['SYSTEM_ADMINISTRATOR', 'SYS_ADMIN', 'ADMIN'].includes(currentUser?.role)) && activeTab !== 'overview' && (
          <div className="mb-4 inline-flex items-center bg-slate-900/90 backdrop-blur-md text-white px-3 py-1.5 rounded-xl border border-slate-800 shadow-md">
            <button
              onClick={() => {
                setActiveTab('overview');
                setSelectedRecord(null);
              }}
              className="flex items-center gap-2 px-3 py-1 bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-200 border border-indigo-400/30 rounded-lg text-xs font-bold transition-all shadow-sm cursor-pointer"
            >
              <span>&larr; Back to Overview</span>
            </button>
          </div>
        )}
        
        {/* TAB 1: OVERVIEW / ROLE-DEDICATED LANDING DASHBOARD */}
        {activeTab === 'overview' && (
          <>
            {currentUser.role === 'NORMAL_USER' && (
              <NormalUserDashboard
                userStats={userDashboardStats}
                currentUser={currentUser}
                kpis={kpis}
                activeTab={activeTab}
                changeRequests={changeRequests}
                doaRecords={doaRecords}
                onInspectCR={(cr) => handleInspectDiff(cr)}
                pendingQueueCount={changeRequests.filter(c => c.status === 'SUBMITTED').length}
                onNavigateTab={(tabId) => {
                  setActiveTab(tabId);
                  setSelectedRecord(null);
                }}
                onNewRequest={() => {
                  setActiveTab('request');
                  setActionMode('Add');
                }}
                onOpenSearchPolicy={(item) => {
                  setActiveTab('search');
                  const rawNo = String(item?.no || item?.id || '').replace(/^#/, '').trim();
                  const areaText = (item?.decisionArea || '').toLowerCase().trim();
                  let matched = null;
                  if (rawNo) {
                    matched = doaRecords.find(
                      (r) => String(r.id) === rawNo || String(r.no || '').replace(/^#/, '') === rawNo
                    );
                  }
                  if (!matched && areaText) {
                    matched =
                      doaRecords.find((r) => (r.decisionArea || '').toLowerCase().trim() === areaText) ||
                      doaRecords.find(
                        (r) =>
                          (r.decisionArea || '').toLowerCase().includes(areaText) ||
                          areaText.includes((r.decisionArea || '').toLowerCase())
                      );
                  }
                  if (matched) {
                    setSelectedRecord(matched);
                  } else {
                    setSelectedRecord({
                      id: rawNo || item?.id || 'N/A',
                      decisionArea: item?.decisionArea || 'Delegation of Authority Policy',
                      parentFunction: item?.function || item?.department || 'Finance',
                      function: item?.function || item?.department || 'Finance',
                      category: item?.department || item?.function || 'Corporate Governance',
                      keyNonKey: 'Key',
                      regulatory: 'N',
                      compositeAuthority: item?.authorityChain || 'BoD (A) ← ExCom (E) ← GCEO (R)',
                      lastUpdateDate: item?.lastUpdateDate || '10-11-26'
                    });
                  }
                }}
              />
            )}

            {currentUser.role === 'GOVERNANCE_TEAM' && (
              <GovernanceTeamDashboard
                govStats={govDashboardStats}
                currentUser={currentUser}
                onNavigateTab={(tabId) => {
                  setActiveTab(tabId);
                  setSelectedRecord(null);
                }}
                onInspectCR={(cr) => handleInspectDiff(cr)}
              />
            )}

            {(['DOA_ADMINISTRATOR', 'DOA_ADMIN'].includes(currentUser.role)) && (
              <DoaAdminDashboard
                adminStats={doaAdminStats}
                currentUser={currentUser}
                doaRecords={doaRecords}
                changeRequests={changeRequests}
                functionTaxonomy={functionTaxonomy}
                authorityTaxonomy={authorityTaxonomy}
                onLogout={handleLogout}
                onRefreshData={() => {
                  loadDoaRecords();
                  loadChangeRequests();
                  loadDashboardSummary();
                }}
                onNavigateTab={(tabId) => {
                  setActiveTab(tabId);
                  setSelectedRecord(null);
                }}
                onInspectCR={(cr) => handleInspectDiff(cr)}
                onApproveCR={(crId) => handleApproveCR(crId)}
                onPublishCR={(crId) => handlePublishCR(crId)}
                onRejectCR={(crId) => handleRejectCR(crId)}
                onNewRequest={() => {
                  setActiveTab('request');
                  setActionMode('Add');
                }}
                onOpenSearchPolicy={(item) => {
                  setActiveTab('search');
                  const rawNo = String(item?.no || item?.id || '').replace(/^#/, '').trim();
                  const areaText = (item?.decisionArea || '').toLowerCase().trim();
                  let matched = null;
                  if (rawNo) {
                    matched = doaRecords.find(
                      (r) => String(r.id) === rawNo || String(r.no || '').replace(/^#/, '') === rawNo
                    );
                  }
                  if (!matched && areaText) {
                    matched =
                      doaRecords.find((r) => (r.decisionArea || '').toLowerCase().trim() === areaText) ||
                      doaRecords.find(
                        (r) =>
                          (r.decisionArea || '').toLowerCase().includes(areaText) ||
                          areaText.includes((r.decisionArea || '').toLowerCase())
                      );
                  }
                  if (matched) {
                    setSelectedRecord(matched);
                  } else {
                    setSelectedRecord({
                      id: rawNo || item?.id || 'N/A',
                      decisionArea: item?.decisionArea || 'Delegation of Authority Policy',
                      parentFunction: item?.function || item?.department || 'Finance',
                      function: item?.function || item?.department || 'Finance',
                      category: item?.department || item?.function || 'Corporate Governance',
                      keyNonKey: 'Key',
                      regulatory: 'N',
                      compositeAuthority: item?.authorityChain || 'BoD (A) ← ExCom (E) ← GCEO (R)',
                      lastUpdateDate: item?.lastUpdateDate || '10-11-26'
                    });
                  }
                }}
              />
            )}

            {(['SYSTEM_ADMINISTRATOR', 'SYS_ADMIN', 'ADMIN'].includes(currentUser.role)) && (
              <SystemAdminDashboard
                sysStats={sysAdminStats}
                currentUser={currentUser}
                activeTab={activeTab}
                pendingQueueCount={changeRequests.filter(c => c.status === 'SUBMITTED').length}
                onNavigateTab={(tabId) => {
                  setActiveTab(tabId);
                  setSelectedRecord(null);
                }}
                onRefresh={loadRoleDashboardData}
              />
            )}
          </>
        )}

        {/* TAB 2: SEARCH DOA */}
        {activeTab === 'search' && (
          <div className="space-y-6 animate-fade-in">
            {/* Title Section */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <h2 className="text-2xl font-bold text-slate-800 tracking-tight">DOA Matrix Explorer</h2>
                <p className="text-sm text-slate-500 mt-1">
                  Explore and filter authorities across the DOA Matrix
                </p>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs bg-slate-100 border border-slate-200 text-slate-600 px-3 py-1.5 rounded-full font-medium">
                  Showing <span className="font-bold text-teal-600">{filteredRecords.length}</span> of {doaRecords.length} records
                </span>
              </div>
            </div>

            {/* Filter Section - Function & Business Line Dropdowns */}
            <div className="bg-white border border-slate-200/80 rounded-xl p-5 shadow-sm space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="font-bold text-slate-700 text-xs uppercase tracking-wider flex items-center gap-2">
                  <Filter className="h-4 w-4 text-slate-400" />
                  Filters
                </span>
                {(filterParentFunction !== 'All' || filterChildBusinessLine !== '' || filterKeyNonKey !== 'All' || filterRegulatory !== 'All' || filterFinancial !== 'All' || filterLastUpdated !== 'All' || searchQuery !== '') && (
                  <button 
                    onClick={handleClearFilters}
                    className="text-xs font-bold text-rose-500 hover:text-rose-600 transition-colors"
                  >
                    Reset Filters
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3.5">
                {/* 1. Function Dropdown (All Business Line Functions Visible for Read-Only Exploration) */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-slate-600">
                    Function
                  </label>
                  <select 
                    value={filterParentFunction}
                    onChange={(e) => {
                      setFilterParentFunction(e.target.value);
                      setFilterChildBusinessLine(''); // reset child when parent changes
                    }}
                    className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-semibold text-slate-700 cursor-pointer"
                  >
                    <option value="All">All Functions</option>
                    {allAvailableFunctions.map(fn => (
                      <option key={fn} value={fn}>{fn}</option>
                    ))}
                  </select>
                </div>

                {/* 2. Business Line / Process Dropdown Mapped to Function */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-slate-600">
                    Business Line / Process
                  </label>
                  <select 
                    value={filterChildBusinessLine}
                    onChange={(e) => setFilterChildBusinessLine(e.target.value)}
                    className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all cursor-pointer font-medium text-slate-700"
                  >
                    <option value="">{filterParentFunction === 'All' ? 'All Processes / Business Lines' : `All Processes under ${filterParentFunction}`}</option>
                    {availableChildCategoriesForFilter.map(cat => (
                      <option key={cat} value={cat}>{cat}</option>
                    ))}
                  </select>
                </div>

                {/* 3. Key / Non-Key Filter */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-slate-600">
                    Key / Non-Key
                  </label>
                  <select
                    value={filterKeyNonKey}
                    onChange={(e) => setFilterKeyNonKey(e.target.value)}
                    className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-semibold text-slate-700 cursor-pointer"
                  >
                    <option value="All">All Types</option>
                    <option value="Key">Key Decision</option>
                    <option value="Non-Key">Non-Key Decision</option>
                  </select>
                </div>

                {/* 4. Regulatory Mandated Filter */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-slate-600">
                    Regulatory Mandated
                  </label>
                  <select
                    value={filterRegulatory}
                    onChange={(e) => setFilterRegulatory(e.target.value)}
                    className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-semibold text-slate-700 cursor-pointer"
                  >
                    <option value="All">All Mandates</option>
                    <option value="Y">Regulatory Mandated (Yes)</option>
                    <option value="N">Internal Governance (No)</option>
                  </select>
                </div>

                {/* 5. Financial / Non-Financial Filter */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-slate-600">
                    Financial / Non-Financial
                  </label>
                  <select
                    value={filterFinancial}
                    onChange={(e) => setFilterFinancial(e.target.value)}
                    className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-semibold text-slate-700 cursor-pointer"
                  >
                    <option value="All">All (Financial & Non-Financial)</option>
                    <option value="Financial">Financial Decision</option>
                    <option value="Non-Financial">Non-Financial Decision</option>
                  </select>
                </div>

                {/* 6. Last Updated Date Filter */}
                <div className="space-y-1">
                  <label className="text-xs font-bold text-slate-600">
                    Last Updated Date
                  </label>
                  <select
                    value={filterLastUpdated}
                    onChange={(e) => setFilterLastUpdated(e.target.value)}
                    className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-semibold text-slate-700 cursor-pointer"
                  >
                    <option value="All">All Update Dates</option>
                    <option value="yesterday">Last updated yesterday</option>
                    <option value="7days">Last 7 days prior update</option>
                    <option value="15days">Last 15 days prior update</option>
                    <option value="30days">Last 30 days prior update</option>
                  </select>
                </div>

                {/* 7. Sub-Decision Search Query */}
                <div className="space-y-1 sm:col-span-2 md:col-span-3 lg:col-span-2">
                  <label className="text-xs font-bold text-slate-600">Search Specific Decision Area</label>
                  <div className="relative">
                    <input 
                      type="text"
                      placeholder="Type keyword, ID, authority code..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="w-full text-sm border border-slate-200 rounded-lg p-2.5 pl-9 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all"
                    />
                    <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3.5" />
                  </div>
                </div>
              </div>
            </div>

            {/* Sticky Floating Table Header for Outer Page Scrolling */}
            {isOuterHeaderSticky && (
              <div 
                style={{
                  position: 'fixed',
                  top: `${stickyHeaderMetrics.top}px`,
                  left: `${stickyHeaderMetrics.left}px`,
                  width: `${stickyHeaderMetrics.width}px`,
                  zIndex: 25
                }}
                className="bg-slate-100 border-x border-b border-slate-300 shadow-lg overflow-hidden animate-fade-in"
              >
                <div 
                  ref={stickyHeaderScrollRef}
                  onScroll={handleStickyHorizontalScroll}
                  className="overflow-x-auto no-scrollbar"
                >
                  <div className="min-w-[1050px]">
                    <table className="w-full text-left text-sm text-slate-600 table-fixed border-collapse">
                      <colgroup>
                        <col className="w-[7%]" />
                        <col className="w-[12%]" />
                        <col className="w-[11%]" />
                        <col className="w-[35%]" />
                        <col className="w-[22%]" />
                        <col className="w-[13%]" />
                      </colgroup>
                      <thead className="bg-slate-50/90 border-b border-slate-200 text-[11px] font-extrabold text-slate-700 uppercase tracking-wider">
                        <tr>
                          <th className="py-3 px-4 text-center">NO.</th>
                          <th className="py-3 px-4">FUNCTION</th>
                          <th className="py-3 px-4 text-center">UPDATE TYPE</th>
                          <th className="py-3 px-6">DECISION AREA</th>
                          <th className="py-3 px-4">APPROVAL AUTHORITY CHAIN</th>
                          <th className="py-3 px-4 text-center whitespace-nowrap">LAST UPDATE DATE</th>
                        </tr>
                      </thead>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {/* Data Table */}
            <div ref={searchTableWrapperRef} className="relative bg-white border border-slate-200/90 rounded-2xl shadow-2xs overflow-hidden">
              {/* Table Header Bar */}
              <div className="px-5 sm:px-6 py-4 bg-gradient-to-r from-slate-900 via-slate-800 to-indigo-950 text-white flex items-center justify-between border-b border-slate-700">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-teal-500/20 border border-teal-400/30 flex items-center justify-center shrink-0">
                    <FileSpreadsheet className="h-4 w-4 text-teal-300" />
                  </div>
                  <h3 className="font-black text-sm sm:text-base tracking-tight text-white">
                    Delegation of Authority Matrix
                  </h3>
                </div>
              </div>

              <div ref={searchTableScrollContainerRef} onScroll={handleTableHorizontalScroll} className="overflow-x-auto">
                <div className="min-w-[1050px]">
                  {/* Fixed Table Header (No vertical scrollbar overlapping it) */}
                  <table className="w-full text-left text-sm text-slate-600 table-fixed border-collapse">
                    <colgroup>
                      <col className="w-[7%]" />
                      <col className="w-[12%]" />
                      <col className="w-[11%]" />
                      <col className="w-[35%]" />
                      <col className="w-[22%]" />
                      <col className="w-[13%]" />
                    </colgroup>
                    <thead className="bg-slate-50/90 border-b border-slate-200 text-[11px] font-extrabold text-slate-700 uppercase tracking-wider">
                      <tr>
                        <th className="py-3 px-4 text-center">NO.</th>
                        <th className="py-3 px-4">FUNCTION</th>
                        <th className="py-3 px-4 text-center">UPDATE TYPE</th>
                        <th className="py-3 px-6">DECISION AREA</th>
                        <th className="py-3 px-4">APPROVAL AUTHORITY CHAIN</th>
                        <th className="py-3 px-4 text-center whitespace-nowrap">LAST UPDATE DATE</th>
                      </tr>
                    </thead>
                  </table>
                  
                  {/* Scrollable Table Body (Scrollbar starts ONLY below the header!) */}
                  <div 
                    ref={searchTableBodyRef}
                    onScroll={(e) => setSearchTableScrolled(e.currentTarget.scrollTop > 120)}
                    className="max-h-[580px] overflow-y-auto overscroll-contain scroll-smooth"
                  >
                    <table className="w-full text-left text-sm text-slate-600 table-fixed border-collapse">
                      <colgroup>
                        <col className="w-[7%]" />
                        <col className="w-[12%]" />
                        <col className="w-[11%]" />
                        <col className="w-[35%]" />
                        <col className="w-[22%]" />
                        <col className="w-[13%]" />
                      </colgroup>
                      <tbody className="divide-y divide-slate-100">
                        {filteredRecords.length === 0 ? (
                          <tr>
                            <td colSpan="6" className="py-12 text-center text-slate-400 font-medium">
                              <div className="flex flex-col items-center justify-center gap-2">
                                <Info className="h-8 w-8 text-slate-300" />
                                <span>No records match your selected criteria</span>
                                <button 
                                  onClick={handleClearFilters}
                                  className="text-xs text-teal-600 hover:text-teal-700 font-semibold underline mt-2"
                                >
                                  Reset filters
                                </button>
                              </div>
                            </td>
                          </tr>
                        ) : (
                          Object.keys(groupedRecords).map(category => {
                            const recsInGroup = groupedRecords[category];
                            if (!recsInGroup || recsInGroup.length === 0) return null;
                            
                            const isRiskCat = functionTaxonomy.Risk.includes(category);

                            return (
                              <React.Fragment key={category}>
                                {/* Category Grouping Header */}
                                <tr className={isRiskCat ? "bg-teal-50/70 border-y border-teal-100/60" : "bg-blue-50/70 border-y border-blue-100/60"}>
                                  <td colSpan="6" className="py-2.5 px-4 font-bold text-slate-700 text-xs tracking-wide">
                                    <span className={`uppercase text-[10px] mr-2 font-extrabold tracking-widest ${isRiskCat ? 'text-teal-700' : 'text-blue-700'}`}>
                                      {isRiskCat ? 'Risk Domain:' : 'Finance Domain:'}
                                    </span>
                                    {category}
                                    <span className="ml-2 text-[10px] text-slate-400 font-normal">({recsInGroup.length} decision areas)</span>
                                  </td>
                                </tr>
                                
                                {/* Records in Category */}
                                {recsInGroup.map((record) => {
                                  const isReg = record.regulatory === 'Y' || isRegulatoryMandated(record.decisionArea);
                                  const isRisk = record.parentFunction === 'Risk' || record.function === 'Risk';

                                  return (
                                    <tr 
                                      key={record.id}
                                      onClick={() => setSelectedRecord(record)}
                                      className="hover:bg-slate-50/80 cursor-pointer transition-colors duration-150 group"
                                    >
                                      {/* ID / No. */}
                                      <td className="py-3.5 px-4 text-center font-mono font-bold text-slate-400 text-xs border-r border-slate-100">
                                        #{record.id}
                                      </td>
                                      
                                      {/* Function */}
                                      <td className="py-3 px-4 font-semibold text-xs">
                                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] ${
                                          isRisk 
                                            ? 'bg-teal-50 text-teal-700 border border-teal-200/50' 
                                            : 'bg-indigo-50 text-indigo-700 border border-indigo-200/50'
                                        }`}>
                                          {record.parentFunction || record.function}
                                        </span>
                                      </td>

                                      {/* Key/Non-Key */}
                                      <td className="py-3.5 px-4 text-center text-xs font-semibold">
                                        <span className={`px-2 py-0.5 rounded-full text-[10px] ${
                                          record.keyNonKey === 'Key' 
                                            ? 'bg-amber-50 text-amber-700 border border-amber-200/50' 
                                            : 'bg-slate-100 text-slate-600'
                                        }`}>
                                          {record.keyNonKey}
                                        </span>
                                      </td>

                                      {/* Decision Area */}
                                      <td className="py-3 px-4">
                                        <div className="flex flex-col gap-0.5">
                                          <span className="font-semibold text-slate-800 text-xs sm:text-sm line-clamp-2 group-hover:text-teal-600 transition-colors">
                                            {record.decisionArea}
                                          </span>
                                          
                                          <div className="flex items-center gap-2 mt-1">
                                            {record.entity_id && record.entity_id !== 'ENT-BH-01' && (
                                              <span className="inline-flex items-center gap-0.5 text-[9px] font-bold text-indigo-700 uppercase bg-indigo-50 border border-indigo-200 px-1.5 py-0.2 rounded">
                                                {record.entity_id}
                                              </span>
                                            )}
                                            {isReg && (
                                              <span className="inline-flex items-center gap-0.5 text-[9px] font-bold text-rose-600 uppercase bg-rose-50 border border-rose-200/40 px-1.5 py-0.2 rounded">
                                                Regulatory Mandated
                                              </span>
                                            )}
                                            {record.isCustom && (
                                              <span className="inline-flex items-center gap-0.5 text-[9px] font-bold text-emerald-600 uppercase bg-emerald-50 border border-emerald-200/40 px-1.5 py-0.2 rounded">
                                                New Proposal
                                              </span>
                                            )}
                                            {record.isModified && (
                                              <span className="inline-flex items-center gap-0.5 text-[9px] font-bold text-blue-600 uppercase bg-blue-50 border border-blue-200/40 px-1.5 py-0.2 rounded">
                                                Modified
                                              </span>
                                            )}
                                          </div>
                                        </div>
                                      </td>

                                      {/* Authority Chain */}
                                      <td className="py-3 px-4">
                                        <div className="text-xs font-semibold text-slate-700 bg-slate-50 border border-slate-200/60 rounded-lg px-2.5 py-1.5 flex items-center overflow-hidden text-ellipsis whitespace-nowrap">
                                          <span className="truncate" title={formatAuthorityFlow(record.compositeAuthority || record.shareholders || record.boardOfDirectors)}>
                                            {formatAuthorityFlow(record.compositeAuthority || record.shareholders || record.boardOfDirectors || 'A')}
                                          </span>
                                        </div>
                                      </td>

                                      {/* Last Update Date */}
                                      <td className="py-3 px-4 text-center whitespace-nowrap">
                                        <span className="inline-flex items-center gap-1.5 text-xs font-mono font-semibold text-slate-700 bg-slate-100 border border-slate-200/90 px-2.5 py-1 rounded-md" title="Last Update Date">
                                          <Clock className="h-3 w-3 text-slate-400 shrink-0" />
                                          <span>{formatDateDDMMYY(record.lastUpdateDate || record.effective_date || '2026-02-15')}</span>
                                        </span>
                                      </td>
                                    </tr>
                                  );
                                })}
                              </React.Fragment>
                            );
                          })
                        )}

                      </tbody>
                    </table>
                  </div>

                  {/* Table Bottom Action / Status Bar */}
                  <div className="bg-slate-50/95 px-5 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-500">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                      <span className="font-medium text-slate-600">
                        Displaying <strong className="text-slate-800 font-bold">{filteredRecords.length}</strong> of {doaRecords.length} authorities
                      </span>
                    </div>

                  </div>
                </div>
              </div>

              {/* Floating "Top" Quick Action Pill Pop-up */}
              {searchTableScrolled && (
                <button
                  type="button"
                  onClick={() => searchTableBodyRef.current?.scrollTo({ top: 0, behavior: 'smooth' })}
                  className="absolute bottom-16 right-6 z-20 flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-slate-900/90 hover:bg-teal-700 text-white text-xs font-bold shadow-xl border border-white/10 transition-all transform hover:scale-105 backdrop-blur-xs cursor-pointer animate-fade-in"
                  title="Scroll back to top of table"
                >
                  <ArrowUp className="h-3.5 w-3.5 text-teal-300" />
                  <span>Top</span>
                </button>
              )}
            </div>
          </div>
        )}

        {/* TAB 3: NEW REQUEST (Authorized Proposers Only) */}
        {activeTab === 'request' && canPropose && (
          <div className="w-full space-y-6 animate-fade-in">
            {/* Title Section */}
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-bold text-slate-800 tracking-tight">New Request</h2>
                <p className="text-sm text-slate-500 mt-1">
                  Submit a new proposal, modify existing thresholds, or delete an outdated delegation rule.
                </p>
              </div>
            </div>

            {/* Action Mode Selector with Explicit Delete Proposal */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 bg-slate-100 p-1.5 rounded-2xl w-full border border-slate-200/80 shadow-xs">
              {[
                { id: 'Add', label: 'Add Descision Area', icon: Plus, activeBg: 'bg-white text-emerald-600 shadow-sm border border-emerald-100' },
                { id: 'Modify', label: 'Modify Descision Area', icon: Edit3, activeBg: 'bg-white text-blue-600 shadow-sm border border-blue-100' },
                { id: 'Delete', label: 'Delete Descision Area', icon: Trash2, activeBg: 'bg-white text-rose-600 shadow-sm border border-rose-200' },
              ].map(mode => {
                const Icon = mode.icon;
                const isActive = actionMode === mode.id;
                return (
                  <button
                    key={mode.id}
                    type="button"
                    onClick={() => {
                      setActionMode(mode.id);
                      setSelectedModifyId('');
                      if (mode.id === 'Add') {
                        setAuthorityChain([]);
                        const defFunc = allowedDomains[0] || 'Finance';
                        setFormData({
                          parentFunction: defFunc,
                          businessLine: (functionTaxonomy[defFunc] || [])[0] || 'Bank Capital and Capital Management',
                          decisionArea: '',
                          keyNonKey: 'Key',
                          regulatory: 'N',
                          authority: '',
                          rationale: ''
                        });
                      }
                    }}
                    className={`flex-1 py-2.5 text-xs font-bold rounded-xl transition-all duration-200 flex items-center justify-center gap-1.5 ${
                      isActive 
                        ? mode.activeBg 
                        : 'text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {mode.label}
                  </button>
                );
              })}
            </div>

            {/* Form Card */}
            <div className="bg-white border border-slate-200 rounded-2xl p-6 sm:p-8 shadow-sm">
              <form onSubmit={handleFormSubmit} className="space-y-6">
                
                {/* Search & Select logic for Modify and Delete */}
                {(actionMode === 'Modify' || actionMode === 'Delete') && (
                  <div className="space-y-2 p-4 bg-slate-50 border border-slate-200 rounded-xl">
                    <label className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
                      <Search className="h-4 w-4 text-teal-600" />
                      Select Target Rule to {actionMode === 'Delete' ? 'Delete Proposal' : 'Modify'}
                    </label>
                    <select
                      value={selectedModifyId}
                      onChange={(e) => handleModifySelect(e.target.value)}
                      required
                      className="w-full text-sm border border-slate-300 rounded-lg p-3 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-medium"
                    >
                      <option value="">-- Choose an existing decision row from DoA store --</option>
                      {doaRecords.filter(rec => canMutateRecord(rec)).map(rec => (
                        <option key={rec.id} value={rec.id}>
                          #{rec.id} [{rec.entity_id || 'ENT-BH-01'}] [{rec.parentFunction || rec.function}] - {(rec.decisionArea || '').substring(0, 60)}...
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {/* DELETE MODE SUMMARY BOX */}
                {actionMode === 'Delete' && selectedModifyId && (
                  <div className="p-5 bg-rose-50/80 border border-rose-200 rounded-xl space-y-3 animate-fade-in">
                    <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
                      <AlertCircle className="h-5 w-5 text-rose-600 flex-shrink-0" />
                      <span>Ready to submit proposal for rule deletion</span>
                    </div>
                    <p className="text-xs text-rose-700 leading-relaxed">
                      You are drafting a proposal to remove rule <strong className="font-extrabold">#{selectedModifyId}</strong> ({formData.decisionArea}) from the active delegation authority matrix.
                    </p>
                    <div className="text-xs text-slate-600 bg-white/80 p-3 rounded-lg border border-rose-100">
                      <div><strong className="text-slate-700">Function:</strong> {formData.parentFunction} ➔ {formData.businessLine}</div>
                      <div className="mt-1"><strong className="text-slate-700">Authority:</strong> {formData.authority}</div>
                    </div>
                  </div>
                )}

                {/* Form Fields container */}
                <div className={`space-y-5 ${actionMode === 'Delete' ? 'opacity-60 pointer-events-none' : ''}`}>
                  
                  {/* Function & Business Line Dropdowns (2 Dropdowns) */}
                  <div className="p-4 bg-slate-50/70 border border-slate-200/70 rounded-xl space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
                        <Briefcase className="h-4 w-4 text-teal-600" />
                        Function / Business Line
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      {/* Function Field (Mandatory & Non-Editable) */}
                      <div className="space-y-1.5">
                        <label className="text-xs font-bold text-slate-600 flex items-center gap-1">
                          Function <span className="text-rose-500">*</span>
                        </label>
                        <input
                          type="text"
                          readOnly
                          value={formData.parentFunction || (allowedDomains && allowedDomains[0]) || 'Finance'}
                          required
                          className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-slate-100 font-semibold text-slate-700 cursor-not-allowed select-none focus:outline-none transition-all"
                        />
                      </div>

                      {/* Business Line / Risk Factor Dropdown */}
                      <div className="space-y-1.5">
                        <label className="text-xs font-bold text-slate-600">
                          Business Line / Risk Factor
                        </label>
                        <select
                          value={formData.businessLine}
                          onChange={(e) => setFormData(prev => ({ ...prev, businessLine: e.target.value }))}
                          required
                          className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all"
                        >
                          {availableChildCategoriesForForm.map(cat => (
                            <option key={cat} value={cat}>{cat}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                  </div>

                  {/* Decision Area, Classification, & Regulatory Mandated Aligned Grid */}
                  <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
                    <div className="md:col-span-6 space-y-1.5">
                      <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                        Decision Area / Authority Description <span className="text-rose-500">*</span>
                      </label>
                      <input 
                        type="text"
                        value={formData.decisionArea}
                        onChange={(e) => setFormData(prev => ({ ...prev, decisionArea: e.target.value }))}
                        placeholder="e.g. Approve single obligor credit limit for wholesale portfolio above USD 50 million"
                        required={actionMode !== 'Delete'}
                        className="w-full text-sm border border-slate-200 rounded-lg p-2.5 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-medium text-slate-800"
                      />
                    </div>

                    <div className="md:col-span-3 space-y-1.5">
                      <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                        Decision Classification
                      </label>
                      <select
                        value={formData.keyNonKey}
                        onChange={(e) => setFormData(prev => ({ ...prev, keyNonKey: e.target.value }))}
                        className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-medium text-slate-800"
                      >
                        <option value="Key">Key Decision</option>
                        <option value="Non-Key">Non-Key Decision</option>
                      </select>
                    </div>

                    <div className="md:col-span-3 space-y-1.5">
                      <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                        Regulatory Mandated
                      </label>
                      <select
                        value={formData.regulatory}
                        onChange={(e) => setFormData(prev => ({ ...prev, regulatory: e.target.value }))}
                        className="w-full text-sm border border-slate-200 rounded-lg p-2.5 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-medium text-slate-800"
                      >
                        <option value="N">No (Internal Corporate Governance)</option>
                        <option value="Y">Yes (Central Bank / CBB Mandated)</option>
                      </select>
                    </div>
                  </div>

                  {/* Authority Hierarchy Studio & Proposed Authority Chain Builder (Hidden in Delete Mode) */}
                  {actionMode !== 'Delete' && (
                    <div className="space-y-4 w-full">
                      <AuthorityChainBuilder
                        initialChain={authorityChain.map((item, idx) => ({
                          id: `init-${idx}`,
                          authorityBody: item.parentName || 'Board Committees',
                          entity: item.childName || item.parentName || 'AC – Audit Committee',
                          code: item.display ? item.display.split(' ')[0] : 'AC',
                          operator: item.operator || (idx === 0 ? 'P' : idx === 1 ? 'R' : 'A'),
                          operatorLabel: item.operator === 'P' ? 'Proposer (P)' : item.operator === 'R' ? 'General Reviewer (R)' : item.operator === 'A' ? 'Approver (A)' : `Endorse (${item.operator || 'E1'})`,
                          roleType: item.operator === 'P' ? 'proposer' : (item.operator === 'R' || item.operator === 'R1' || item.operator === 'R2') ? 'reviewer' : (item.operator === 'A' || item.operator === 'BA') ? 'approver' : 'endorser',
                          display: item.display
                        }))}
                        onChange={(newChain, compositeStr) => {
                          setAuthorityChain(newChain);
                          setFormData(prev => ({ ...prev, authority: compositeStr }));
                        }}
                        onSave={(newChain, compositeStr) => {
                          setAuthorityChain(newChain);
                          setFormData(prev => ({ ...prev, authority: compositeStr }));
                          addToast('Authority Matrix Validated & Saved', 'success');
                        }}
                      />

                      {/* Authority preview input (Non-Editable) */}
                      <div className="space-y-1.5 p-4 bg-slate-50 border border-slate-200 rounded-xl">
                        <div className="flex items-center justify-between">
                          <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                            Composite Authority String (Generated Sequence)
                          </label>
                          <span className="text-[10px] font-bold text-slate-500 uppercase bg-white px-2 py-0.5 rounded border border-slate-200">
                            Read-Only
                          </span>
                        </div>
                        <input 
                          type="text"
                          readOnly
                          value={formData.authority}
                          placeholder="e.g. CEO (A) ← BRC (E1) ← CRO (R) ← AC (P)"
                          className="w-full text-xs font-mono font-semibold border border-slate-200 rounded-lg p-2.5 bg-slate-100 text-slate-700 cursor-not-allowed select-none focus:outline-none transition-all"
                        />
                      </div>
                    </div>
                  )}

                </div>

                                {/* Rationale for Request */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                    Rationale for Request / Proposal Justification <span className="text-rose-500">*</span>
                  </label>
                  <textarea 
                    rows="3"
                    value={formData.rationale}
                    onChange={(e) => setFormData(prev => ({ ...prev, rationale: e.target.value }))}
                    placeholder="State justification, audit recommendations, risk committee mandates or CBB references..."
                    required
                    className="w-full text-xs font-semibold border border-slate-200 rounded-xl p-3 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all shadow-2xs resize-none"
                  ></textarea>
                </div>

                {/* Attach Policy Document Dropdown + Conditional Section */}
                {actionMode !== 'Delete' && (
                  <div className="space-y-3">
                    <div className="space-y-1.5">
                      <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider">
                        Attach Policy Document
                      </label>
                      <select
                        required
                        value={formData.attachPolicyDoc}
                        onChange={(e) => {
                          const val = e.target.value;
                          setFormData(prev => ({
                            ...prev,
                            attachPolicyDoc: val,
                            attachedFile: val === 'yes' ? prev.attachedFile : null,
                            noAttachmentReason: val === 'no' ? prev.noAttachmentReason : ''
                          }));
                        }}
                        className="w-full sm:w-64 text-sm border border-slate-200 rounded-lg p-2.5 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-all font-medium text-slate-800"
                      >
                        <option value="">Select below</option>
                        <option value="yes">Yes</option>
                        <option value="no">No</option>
                      </select>
                    </div>

                    {formData.attachPolicyDoc === 'yes' && (
                      <div className="space-y-1.5 p-4 bg-slate-50 border border-slate-200 rounded-2xl min-h-[104px] flex flex-col justify-center">
                        <label className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
                          <Paperclip className="h-3.5 w-3.5 text-teal-600" />
                          Attach Governance Evidence / Policy Document
                        </label>

                        <div className="flex items-center gap-3 mt-2">
                          <input
                            type="file"
                            id="doa-file-upload"
                            className="hidden"
                            onChange={(e) => {
                              if (e.target.files && e.target.files[0]) {
                                const f = e.target.files[0];
                                setFormData(prev => ({
                                  ...prev,
                                  attachedFile: { name: f.name, size: `${Math.round(f.size / 1024)} KB` }
                                }));
                                addToast(`Attached document: ${f.name}`, 'info');
                              }
                            }}
                          />
                          <label
                            htmlFor="doa-file-upload"
                            className="px-4 py-2 bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 rounded-xl text-xs font-bold transition-all cursor-pointer flex items-center gap-2 shadow-2xs"
                          >
                            <Plus className="h-3.5 w-3.5 text-teal-600" /> Choose Document
                          </label>

                          {formData.attachedFile ? (
                            <span className="text-xs font-bold text-emerald-700 bg-emerald-50 px-3 py-1 rounded-xl border border-emerald-200 flex items-center gap-1.5">
                              <CheckCircle className="h-3.5 w-3.5" />
                              {formData.attachedFile.name} ({formData.attachedFile.size})
                            </span>
                          ) : (
                            <span className="text-xs text-slate-400 italic">No document attached yet</span>
                          )}
                        </div>
                      </div>
                    )}

                    {formData.attachPolicyDoc === 'no' && (
                      <textarea
                        required
                        value={formData.noAttachmentReason}
                        onChange={(e) => setFormData(prev => ({ ...prev, noAttachmentReason: e.target.value }))}
                        placeholder="Reason why policy is not attached"
                        className="w-full min-h-[104px] text-xs font-semibold border border-slate-200 bg-slate-50 rounded-2xl p-4 text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 focus:bg-white transition-all shadow-2xs resize-none"
                      />
                    )}
                  </div>
                )}

                {/* Submit Action Buttons - Dynamic based on Mode */}
                <div>
                  {actionMode === 'Add' && (
                    <button
                      type="submit"
                      className="w-full py-3.5 px-4 rounded-xl text-white font-bold text-sm tracking-wide bg-emerald-600 hover:bg-emerald-700 shadow-md transition-all flex items-center justify-center gap-2"
                    >
                      <Plus className="h-4 w-4" /> Submit
                    </button>
                  )}

                  {actionMode === 'Modify' && (
                    <button
                      type="submit"
                      className="w-full py-3.5 px-4 rounded-xl text-white font-bold text-sm tracking-wide bg-blue-600 hover:bg-blue-700 shadow-md transition-all flex items-center justify-center gap-2"
                    >
                      <Edit3 className="h-4 w-4" /> Submit Modify Proposal
                    </button>
                  )}

                  {actionMode === 'Delete' && (
                    <button
                      type="submit"
                      disabled={!selectedModifyId}
                      className="w-full py-3.5 px-4 rounded-xl text-white font-bold text-sm tracking-wide bg-rose-600 hover:bg-rose-700 disabled:opacity-50 disabled:cursor-not-allowed shadow-md transition-all flex items-center justify-center gap-2"
                    >
                      <Trash2 className="h-4 w-4" /> Delete Proposal
                    </button>
                  )}
                </div>

              </form>
            </div>
          </div>
        )}

        {/* TAB 4: CHANGE QUEUE & GOVERNANCE WORKFLOW */}

        {activeTab === 'queue' && (
          <div className="space-y-6 animate-fade-in">
            {/* Title Section */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <h2 className="text-2xl font-bold text-slate-800 tracking-tight">Change Queue</h2>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs bg-slate-100 border border-slate-200 text-slate-600 px-3 py-1.5 rounded-full font-medium">
                  Total Requests: <span className="font-bold text-teal-600">{changeRequests.length}</span>
                </span>
                <button
                  onClick={loadChangeRequests}
                  disabled={isLoadingQueue}
                  className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-bold transition-all disabled:opacity-75 disabled:cursor-not-allowed"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${isLoadingQueue ? 'animate-spin' : ''}`} /> Refresh
                </button>
              </div>
            </div>

            {/* Change Requests Table */}
            {/* Change Requests Table */}
            <div className="bg-white border border-slate-200/90 rounded-2xl shadow-2xs overflow-hidden">
              {/* Table Header Bar */}
              <div className="px-5 sm:px-6 py-4 bg-gradient-to-r from-slate-900 via-slate-800 to-indigo-950 text-white flex items-center justify-between border-b border-slate-700">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-teal-500/20 border border-teal-400/30 flex items-center justify-center shrink-0">
                    <FileSpreadsheet className="h-4 w-4 text-teal-300" />
                  </div>
                  <h3 className="font-black text-sm sm:text-base tracking-tight text-white">
                    Delegation of Authority Change Queue
                  </h3>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm text-slate-600">
                  <thead className="bg-slate-50/90 border-b border-slate-200 text-[11px] font-extrabold text-slate-700 uppercase tracking-wider">
                    <tr>
                      <th className="py-3 px-4 text-center w-24">NO.</th>
                      <th className="py-3 px-4 text-center w-28">UPDATE TYPE</th>
                      <th className="py-3 px-4 text-center w-28">TARGET DOA</th>
                      <th className="py-3 px-6">REQUESTER &amp; DETAILS</th>
                      <th className="py-3 px-4 text-center w-44">STATUS</th>
                      <th className="py-3 px-4 text-center w-48">GOVERNANCE ACTION</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {changeRequests.length === 0 ? (
                      <tr>
                        <td colSpan="6" className="py-12 text-center text-slate-400 font-medium">
                          <div className="flex flex-col items-center justify-center gap-2">
                            <GitPullRequest className="h-8 w-8 text-slate-300" />
                            <span>No change requests submitted yet.</span>
                            {canPropose && (
                              <button
                                onClick={() => {
                                  setActiveTab('request');
                                  setActionMode('Add');
                                }}
                                className="text-xs text-teal-600 hover:text-teal-700 font-semibold underline mt-2"
                              >
                                Create a new change request
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ) : (
                      changeRequests.map((cr) => {
                        const isSubmitted = cr.status === 'SUBMITTED';
                        const isApproved = cr.status === 'APPROVED';
                        const isPublished = cr.status === 'PUBLISHED';
                        const isRejected = cr.status === 'REJECTED';
                        const isOwnCR = isOwnChangeRequest(cr);

                        return (
                          <tr key={cr.id} className="hover:bg-slate-50/80 transition-colors">
                            <td className="py-3.5 px-4 text-center font-mono font-bold text-slate-400 text-xs">
                              #{cr.id}
                            </td>
                            <td className="py-3.5 px-4 text-center">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                                cr.request_type === 'ADD' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' :
                                cr.request_type === 'MODIFY' ? 'bg-blue-50 text-blue-700 border border-blue-200' :
                                'bg-rose-50 text-rose-700 border border-rose-200'
                              }`}>
                                {cr.request_type}
                              </span>
                            </td>
                            <td className="py-3.5 px-4 text-center font-mono font-semibold text-xs text-slate-700">
                              {cr.doa_id ? `#${cr.doa_id}` : 'New Record'}
                            </td>
                            <td className="py-3.5 px-6">
                              <div className="flex flex-col gap-0.5">
                                <span className="font-semibold text-xs text-slate-800">
                                  {cr.proposed_value?.decision_area || cr.proposed_value?.decisionArea || cr.rationale || 'Change Request proposal'}
                                </span>
                                <span className="text-[11px] text-slate-400">
                                  By {cr.requester_email} &bull; {cr.department || 'Governance'} &bull; Base v{cr.base_version}
                                </span>
                              </div>
                            </td>
                            <td className="py-3.5 px-4 text-center">
                              <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-[10px] font-extrabold uppercase tracking-wide border ${
                                cr.status === 'PENDING_PROCESS_OWNER' ? 'bg-indigo-50 text-indigo-700 border-indigo-200' :
                                cr.status === 'PENDING_DEPT_OWNER' ? 'bg-teal-50 text-teal-700 border-teal-200' :
                                cr.status === 'PENDING_2LOD_REVIEW' ? 'bg-cyan-50 text-cyan-700 border-cyan-200' :
                                cr.status === 'UNDER_REVIEW' ? 'bg-slate-100 text-slate-800 border-slate-300' :
                                isSubmitted ? 'bg-indigo-50 text-indigo-700 border-indigo-200' :
                                isApproved ? 'bg-sky-50 text-sky-700 border-sky-200' :
                                isPublished ? 'bg-teal-50 text-teal-800 border-teal-200' :
                                'bg-rose-50 text-rose-700 border-rose-200'
                              }`}>
                                {cr.status === 'PENDING_2LOD_REVIEW' ? 'PENDING REVIEW' : cr.status?.replace(/_/g, ' ')}
                              </span>
                            </td>
                            <td className="py-3 px-4 text-center">
                              <div className="flex items-center justify-center gap-1.5">
                                {/* Inspect Diff Button */}
                                <button
                                  type="button"
                                  onClick={() => handleInspectDiff(cr)}
                                  title="Inspect Current vs Proposed Field Differences"
                                  className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-bold transition-all flex items-center gap-1"
                                >
                                  <Eye className="h-3.5 w-3.5 text-teal-600" /> Review
                                </button>

                                {/* Process Owner Endorsement Action */}
                                {!isOwnCR && currentUser.persona_type === 'PROCESS_OWNER' && (isSubmitted || cr.status === 'PENDING_PROCESS_OWNER' || cr.status === 'UNDER_REVIEW') && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      const impact = window.prompt("Enter Operational & Process Impact Assessment comment for " + cr.id + ":", "SOP verified, operational controls in compliance.");
                                      if (impact) {
                                        try {
                                          await api.endorseProcessImpact(cr.id, impact);
                                          addToast(`Process Owner endorsed operational impact for ${cr.id}, routed to Functional Owner.`, 'success');
                                          loadChangeRequests();
                                        } catch (e) {
                                          addToast(`Endorsement failed: ${e.message}`, 'error');
                                        }
                                      }
                                    }}
                                    title="Endorse Operational Impact & Forward"
                                    className="px-2 py-1 bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-300 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                                  >
                                    <Layers className="h-3.5 w-3.5 text-blue-600" /> Endorse
                                  </button>
                                )}

                                {/* Authority Owner Charter Verification Action */}
                                {!isOwnCR && currentUser.persona_type === 'AUTHORITY_OWNER' && (isSubmitted || cr.status === 'PENDING_DEPT_OWNER' || cr.status === 'UNDER_REVIEW') && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      const note = window.prompt("Enter Board / Committee Charter Mandate Verification remark for " + cr.id + ":", "Mandate verified against Schedule B of Corporate Governance Charter.");
                                      if (note) {
                                        try {
                                          await api.verifyAuthorityMandate(cr.id, note);
                                          addToast(`Charter mandate verified for ${cr.id}`, 'success');
                                          loadChangeRequests();
                                        } catch (e) {
                                          addToast(`Verification failed: ${e.message}`, 'error');
                                        }
                                      }
                                    }}
                                    title="Verify Charter Mandate"
                                    className="px-2 py-1 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-300 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                                  >
                                    <ShieldCheck className="h-3.5 w-3.5 text-indigo-600" /> Verify
                                  </button>
                                )}

                                {/* Reviewer 2LoD Recommendation Action */}
                                {!isOwnCR && (currentUser.persona_type === 'REVIEWER' || currentUser.role === 'GOVERNANCE_TEAM') && (cr.status === 'PENDING_2LOD_REVIEW' || isSubmitted || cr.status === 'UNDER_REVIEW') && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      const rec = window.prompt("Enter 2LoD Technical Risk Recommendation for " + cr.id + ":", "2LoD technical risk assessment completed with no policy objections.");
                                      if (rec) {
                                        try {
                                          await api.recommendReviewerCR(cr.id, rec);
                                          addToast(`2LoD recommendation submitted for ${cr.id}, cleared for Executive Approver.`, 'success');
                                          loadChangeRequests();
                                        } catch (e) {
                                          addToast(`Recommendation failed: ${e.message}`, 'error');
                                        }
                                      }
                                    }}
                                    title="Submit 2LoD Risk Recommendation & Clear"
                                    className="px-2 py-1 bg-cyan-50 hover:bg-cyan-100 text-cyan-700 border border-cyan-300 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                                  >
                                    <Sparkles className="h-3.5 w-3.5 text-cyan-600" /> Recommend
                                  </button>
                                )}

                                {/* Admin / Approver Action Buttons */}
                                {!isOwnCR && (['ADMIN', 'DOA_ADMINISTRATOR'].includes(currentUser.role) || (currentUser.role === 'NORMAL_USER' && currentUser.persona_type === 'APPROVER')) && (isSubmitted || cr.status === 'UNDER_REVIEW' || cr.status === 'PENDING_2LOD_REVIEW' || cr.status === 'PENDING_DEPT_OWNER') && (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() => triggerDecisionModal(cr.id, 'APPROVE')}
                                      title="Approve Change Request (Issue Formal Binding Decision)"
                                      className="px-2 py-1 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-300 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                                    >
                                      <Check className="h-3.5 w-3.5" /> Approve
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => triggerDecisionModal(cr.id, 'REJECT')}
                                      title="Reject Change Request (Issue Rejection with Rationale)"
                                      className="px-2 py-1 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-300 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                                    >
                                      <X className="h-3.5 w-3.5" /> Reject
                                    </button>
                                  </>
                                )}

                                {/* Proposer Self-Withdrawal Button */}
                                {canPropose && isSubmitted && isOwnCR && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      if (window.confirm(`Are you sure you want to withdraw your proposal ${cr.id}?`)) {
                                        try {
                                          await api.withdrawRequestorProposal(cr.id);
                                          addToast(`Proposal ${cr.id} withdrawn successfully.`, 'info');
                                          loadChangeRequests();
                                        } catch (e) {
                                          addToast(`Withdrawal failed: ${e.message}`, 'error');
                                        }
                                      }
                                    }}
                                    title="Withdraw My Proposal"
                                    className="px-2 py-1 bg-slate-100 hover:bg-rose-50 text-slate-600 hover:text-rose-700 border border-slate-200 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                                  >
                                    <Trash2 className="h-3.5 w-3.5 text-slate-500" /> Withdraw
                                  </button>
                                )}

                                {!isOwnCR && ['ADMIN', 'DOA_ADMINISTRATOR', 'GOVERNANCE_TEAM'].includes(currentUser.role) && isApproved && (
                                  <button
                                    type="button"
                                    onClick={() => handlePublishCR(cr.id)}
                                    title="Publish into Active Master Version"
                                    className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-xs font-bold shadow-xs transition-all flex items-center gap-1"
                                  >
                                    <Send className="h-3 w-3" /> Publish
                                  </button>
                                )}




                                {isPublished && (
                                  <span className="text-[11px] font-bold text-emerald-600 flex items-center gap-0.5">
                                    <CheckCheck className="h-3.5 w-3.5" /> Published
                                  </span>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 4.5: EXCEPTIONAL WORKFLOW COCKPIT (BRD Section 4.3 & 4.5) */}
        {activeTab === 'exceptions' && (
          <div className="space-y-6 animate-fade-in">
            {['SYSTEM_ADMINISTRATOR', 'SYS_ADMIN', 'ADMIN'].includes(currentUser?.role) && (
              <SysAdminPlatformWorkbench
                currentUser={currentUser}
                viewMode="exceptions"
                onRefresh={loadRoleDashboardData}
              />
            )}
            <ExceptionWorkflowInbox
              currentUser={currentUser}
              onRefreshStats={loadDashboardSummary}
            />
          </div>
        )}

        {/* TAB 5: AUDIT TRAIL (Governance, DOA Admin, System Admin, Audit Read-Only) */}
        {activeTab === 'audit' && isAuditRole && (
          <div className="space-y-6 animate-fade-in">
            {/* Title Section */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <h2 className="text-2xl font-bold text-slate-800 tracking-tight">Compliance &amp; Governance Audit Trail</h2>
                <p className="text-sm text-slate-500 mt-1">
                  Complete immutable ledger of all submissions, approvals, rejections, and version publications.
                </p>
              </div>
              <button
                onClick={loadAuditLogs}
                disabled={isLoadingAudit}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-bold transition-all self-start sm:self-auto disabled:opacity-75 disabled:cursor-not-allowed"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isLoadingAudit ? 'animate-spin' : ''}`} /> Refresh Logs
              </button>
            </div>

            {/* Audit Logs Table */}
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
              <div className="overflow-x-auto max-h-[620px] sticky-scrollbar">
                <table className="w-full border-collapse text-left text-sm text-slate-600">
                  <thead className="bg-slate-800 text-slate-200 text-xs uppercase tracking-wider sticky top-0 z-10">
                    <tr>
                      <th className="py-3.5 px-4 font-semibold w-20">Log #</th>
                      <th className="py-3.5 px-4 font-semibold w-36">Action</th>
                      <th className="py-3.5 px-4 font-semibold w-24">Entity</th>
                      <th className="py-3.5 px-4 font-semibold w-28">Record ID</th>
                      <th className="py-3.5 px-4 font-semibold w-48">Actor</th>
                      <th className="py-3.5 px-4 font-semibold">Commentary &amp; Details</th>
                      <th className="py-3.5 px-4 font-semibold w-40 text-right">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditLogs.length === 0 ? (
                      <tr>
                        <td colSpan="7" className="py-12 text-center text-slate-400 font-medium">
                          <History className="h-8 w-8 text-slate-300 mx-auto mb-2" />
                          No audit entries recorded yet.
                        </td>
                      </tr>
                    ) : (
                      auditLogs.map((log) => (
                        <tr key={log.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="py-3 px-4 text-xs font-mono text-slate-400">#{log.id}</td>
                          <td className="py-3 px-4">
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              log.action.includes('PUBLISH') ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' :
                              log.action.includes('APPROVE') ? 'bg-blue-50 text-blue-700 border border-blue-200' :
                              log.action.includes('SUBMIT') ? 'bg-amber-50 text-amber-700 border border-amber-200' :
                              'bg-slate-100 text-slate-700'
                            }`}>
                              {log.action}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-xs font-semibold text-slate-700">{log.entity}</td>
                          <td className="py-3 px-4 text-xs font-bold text-teal-700">{log.record_id}</td>
                          <td className="py-3 px-4 text-xs">
                            <div className="font-semibold text-slate-800">{log.user_email}</div>
                            <div className="text-[10px] text-slate-400 uppercase font-bold">{log.role}</div>
                          </td>
                          <td className="py-3 px-4 text-xs text-slate-600">
                            {log.comment || 'System mutation record'}
                          </td>
                          <td className="py-3 px-4 text-xs text-slate-400 text-right font-mono">
                            {log.timestamp ? formatDateDDMMYY(log.timestamp, true) : 'Just now'}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

      </main>


      {/* Slide-over Detail Drawer / Inspector */}
      {selectedRecord && (
        <div className="fixed inset-0 overflow-hidden z-40 animate-fade-in">
          <div className="absolute inset-0 overflow-hidden">
            {/* Backdrop */}
            <div 
              onClick={() => setSelectedRecord(null)}
              className="absolute inset-0 bg-slate-900/40 backdrop-blur-xs transition-opacity duration-300"
            />
            
            {/* Drawer */}
            <div className="absolute inset-y-0 right-0 max-w-lg w-full bg-white shadow-2xl flex flex-col transform transition-transform duration-300 translate-x-0 border-l border-slate-200">
              
              {/* Header */}
              <div className="p-4 border-b border-slate-100 flex items-center justify-end bg-slate-50">
                <button 
                  onClick={() => setSelectedRecord(null)}
                  className="p-1.5 rounded-full text-slate-400 hover:bg-slate-200 hover:text-slate-600 transition-colors"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              {/* Body */}
              <div className="flex-1 overflow-y-auto p-6 space-y-6">
                
                {/* Decision Area (Core statement) */}
                <div className="space-y-1.5">
                  <h4 className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider">Decision Area Description</h4>
                  <p className="text-sm font-semibold text-slate-800 leading-relaxed bg-slate-50 border border-slate-100 p-4 rounded-xl">
                    {selectedRecord.decisionArea}
                  </p>
                </div>

                {/* Metadata Grid */}
                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-1 bg-slate-50/50 p-3 rounded-lg border border-slate-100">
                    <h5 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Function Area</h5>
                    <span className="text-xs font-semibold text-slate-700">{selectedRecord.parentFunction || selectedRecord.function}</span>
                  </div>
                  
                  <div className="space-y-1 bg-slate-50/50 p-3 rounded-lg border border-slate-100">
                    <h5 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Business Line / Domain</h5>
                    <span className="text-xs font-semibold text-slate-700">{selectedRecord.category || selectedRecord.businessLine}</span>
                  </div>

                  <div className="space-y-1 bg-slate-50/50 p-3 rounded-lg border border-slate-100">
                    <h5 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Decision Severity</h5>
                    <span className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                      <span className={`w-2 h-2 rounded-full ${selectedRecord.keyNonKey === 'Key' ? 'bg-amber-500' : 'bg-slate-400'}`}></span>
                      {selectedRecord.keyNonKey} Decision
                    </span>
                  </div>

                  <div className="space-y-1 bg-slate-50/50 p-3 rounded-lg border border-slate-100">
                    <h5 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Regulatory mandated</h5>
                    <span className="text-xs font-semibold text-slate-700">
                      {selectedRecord.regulatory === 'Y' || isRegulatoryMandated(selectedRecord.decisionArea) ? 'Yes (Mandated)' : 'No (Internal)'}
                    </span>
                  </div>

                  <div className="space-y-1 bg-slate-50/50 p-3 rounded-lg border border-slate-100">
                    <h5 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1">
                      <Clock className="h-2.5 w-2.5 text-slate-400" /> Last Update Date (LUD)
                    </h5>
                    <span className="text-xs font-mono font-bold text-slate-800">
                      {formatDateDDMMYY(selectedRecord.lastUpdateDate || selectedRecord.effective_date || '2026-02-15')}
                    </span>
                  </div>
                </div>

                {/* Policy & Regulatory Citations (Functionality 3 & 6) */}
                <div className="space-y-2 bg-gradient-to-br from-slate-50 to-teal-50/30 p-4 rounded-2xl border border-teal-200/50">
                  <div className="flex items-center justify-between">
                    <h4 className="text-[10px] font-extrabold text-teal-800 uppercase tracking-wider flex items-center gap-1.5">
                      <BookOpen className="h-3.5 w-3.5 text-teal-600" /> Policy, Charter &amp; Regulatory Citations
                    </h4>
                    <span className="text-[10px] font-bold text-teal-700 bg-white px-2 py-0.5 rounded border border-teal-200 shadow-2xs">
                      Linked Governance
                    </span>
                  </div>

                  <div className="space-y-2 text-xs">
                    <div className="p-2.5 bg-white rounded-xl border border-slate-200/80 shadow-2xs">
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Internal Policy Reference</span>
                      <span className="font-semibold text-slate-800 mt-0.5 block">
                        {selectedRecord.policy_reference || selectedRecord.policyReference || `Internal Financial Policy §${(Number(selectedRecord.id) % 12 || 1) + 1}.4 (Delegated Caps)`}
                      </span>
                    </div>

                    <div className="p-2.5 bg-white rounded-xl border border-slate-200/80 shadow-2xs">
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Committee Charter Provision</span>
                      <span className="font-semibold text-slate-800 mt-0.5 block">
                        {selectedRecord.charter_section || selectedRecord.charterSection || `Governance Charter Schedule B, Article ${(Number(selectedRecord.id) % 8 || 1) + 1}`}
                      </span>
                    </div>

                    <div className="p-2.5 bg-white rounded-xl border border-slate-200/80 shadow-2xs">
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Regulatory Framework &amp; Mandate</span>
                      <span className="font-semibold text-rose-700 mt-0.5 flex items-center gap-1.5">
                        <ShieldAlert className="h-3.5 w-3.5 text-rose-500 flex-shrink-0" />
                        {selectedRecord.regulatory_requirement || (selectedRecord.regulatory === 'Y' ? 'Central Bank Regulatory Framework (CBR-Gov §44)' : 'Internal Corporate Governance Mandate')}
                      </span>
                    </div>
                  </div>
                </div>



                {/* Full Authority Approval Flow */}
                <div className="space-y-2">
                  <h4 className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider">Composite Delegation Flow</h4>
                  <div className="p-3.5 bg-teal-50/60 border border-teal-200/60 rounded-xl text-xs font-bold text-teal-900 font-mono">
                    {formatAuthorityFlow(selectedRecord.compositeAuthority || selectedRecord.composite_authority || selectedRecord.shareholders || selectedRecord.boardOfDirectors || 'A')}
                  </div>
                </div>

                {/* Specific Roles breakdown */}
                <div className="space-y-3">
                  <h4 className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider">Governance Bodies Breakdown</h4>
                  
                  <div className="space-y-2 border border-slate-100 rounded-xl divide-y divide-slate-100 overflow-hidden">
                    {[
                      { role: 'Shareholders', val: selectedRecord.shareholders },
                      { role: 'Board of Directors (BoD)', val: selectedRecord.boardOfDirectors },
                      { role: 'Board Committees', val: [selectedRecord.boardCommittees, selectedRecord.boardCommitteesOp, selectedRecord.boardCommittees2, selectedRecord.boardCommittees2Op].filter(Boolean).join(' ') },
                      { role: 'GCEO', val: selectedRecord.gceo },
                      { role: 'CEO', val: selectedRecord.ceo },
                      { role: 'Management Committees', val: [selectedRecord.mgmtCommittees, selectedRecord.mgmtCommitteesOp, selectedRecord.mgmtCommittees2].filter(Boolean).join(' ') },
                      { role: 'C-Level Management', val: [selectedRecord.cLevel1, selectedRecord.cLevel1Op, selectedRecord.cLevel2, selectedRecord.cLevel2Op].filter(Boolean).join(' ') },
                    ].map(item => (
                      <div key={item.role} className="flex items-center justify-between p-3 bg-slate-50/20 text-xs">
                        <span className="font-semibold text-slate-500">{item.role}</span>
                        {item.val ? (
                          <span className="px-2.5 py-0.5 bg-teal-50 border border-teal-200/50 text-teal-800 font-extrabold rounded shadow-xs text-[11px]">
                            {item.val}
                          </span>
                        ) : (
                          <span className="text-slate-300 font-medium italic">Not Delegated</span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Version History Breakdown */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <h4 className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider">Version History (Audit Snapshots)</h4>
                    <span className="text-[10px] font-bold text-teal-700 bg-teal-50 px-2 py-0.5 rounded border border-teal-200">
                      Active: v{selectedRecord.currentVersion || selectedRecord.current_version || 1}
                    </span>
                  </div>
                  
                  {recordVersions.length === 0 ? (
                    <div className="p-3 bg-slate-50 border border-slate-100 rounded-xl text-xs text-slate-400 italic">
                      Base version 1 (active master)
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {recordVersions.map((v) => (
                        <div 
                          key={v.id} 
                          className={`p-3 rounded-xl border text-xs flex items-center justify-between ${
                            v.status === 'PUBLISHED' 
                              ? 'bg-emerald-50/70 border-emerald-200 text-emerald-900' 
                              : 'bg-slate-50 border-slate-200 text-slate-600'
                          }`}
                        >
                          <div>
                            <div className="font-bold flex items-center gap-1.5">
                              <span>Version {v.version_number}</span>
                              <span className={`px-1.5 py-0.2 rounded text-[9px] uppercase font-extrabold ${
                                v.status === 'PUBLISHED' ? 'bg-emerald-200 text-emerald-800' : 'bg-slate-200 text-slate-700'
                              }`}>
                                {v.status}
                              </span>
                            </div>
                            <div className="text-[10px] text-slate-400 mt-0.5">
                              By {v.created_by || 'Admin'} &bull; Effective: {formatDateDDMMYY(v.effective_date || '2026-01-01')}
                            </div>
                          </div>
                          {v.change_request_id && (
                            <span className="text-[10px] font-mono text-teal-700 font-bold bg-white px-2 py-1 rounded border border-slate-200">
                              {v.change_request_id}
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Notes & Rationale */}
                {(selectedRecord.comments || selectedRecord.rationale) && (
                  <div className="space-y-1.5">
                    <h4 className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider">Governance Rationale &amp; Comments</h4>
                    <p className="text-xs text-slate-600 bg-slate-50 border border-slate-100 p-3 rounded-lg italic">
                      {selectedRecord.comments || selectedRecord.rationale}
                    </p>
                  </div>
                )}

              </div>

            </div>
          </div>
        </div>
      )}

      {/* DIFF COMPARISON MODAL */}
      {activeDiffCR && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fade-in">
          <div className="bg-white rounded-2xl max-w-5xl w-full p-6 shadow-2xl border border-slate-200 space-y-4 max-h-[90vh] flex flex-col">
            
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-teal-50 text-teal-700 rounded-xl border border-teal-200/60">
                  <GitPullRequest className="h-5 w-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-bold text-slate-800">Review Proposal</h3>
                    <span className="px-2 py-0.5 rounded text-[10px] font-extrabold uppercase bg-slate-100 text-slate-700">
                      {activeDiffCR.id}
                    </span>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-extrabold uppercase ${
                      activeDiffCR.request_type === 'ADD' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' :
                      activeDiffCR.request_type === 'MODIFY' ? 'bg-blue-50 text-blue-700 border border-blue-200' :
                      'bg-rose-50 text-rose-700 border border-rose-200'
                    }`}>
                      {activeDiffCR.request_type}
                    </span>
                  </div>
                </div>
              </div>
              <button 
                onClick={() => {
                  setActiveDiffCR(null);
                  setDiffDetails(null);
                }}
                className="p-1 rounded-full text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Modal Body - Persona Tailored Comparison View */}
            <div className="flex-1 overflow-y-auto space-y-4 pr-1">
              
              {/* Concurrency / Stale Warning if applicable */}
              {diffDetails?.is_stale && (
                <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl flex items-center gap-2.5 text-xs text-amber-800 font-semibold">
                  <AlertCircle className="h-4 w-4 text-amber-600 flex-shrink-0" />
                  <span>
                    Warning: The live master DOA record has been updated to v{diffDetails.current_doa_version}. This change request was authored against v{diffDetails.base_version}.
                  </span>
                </div>
              )}

              {/* Persona Comparison Perspective Header */}
              <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl flex items-center justify-between text-xs">
                <span className="font-bold text-slate-700">
                  {currentUser?.persona_type === 'FRONTEND_USER' ? 'Requestor Simple Status Tracker' :
                   currentUser?.persona_type === 'APPROVER' || currentUser?.role === 'DOA_ADMINISTRATOR' ? 'Executive Threshold & Policy Decision Card' :
                   'Risk & Compliance Technical Comparison (Current vs Proposed)'}
                </span>
              </div>

              {/* 2-Layer Proposal Status & Authority Chain Tracker (P | R | A -> Layer 1 -> Layer 2) */}
              <ProposalWorkflowTracker cr={activeDiffCR} />

              {/* Mandatory Business Justification Card (Requirement 1) */}
              <div className="p-3.5 bg-white border border-slate-200 rounded-xl space-y-1 shadow-2xs">
                <span className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider block">
                  Mandatory Business Justification
                </span>
                <p className="text-xs font-semibold text-slate-800 italic">
                  "{activeDiffCR.rationale || 'No justification commentary provided.'}"
                </p>
                <div className="text-[10px] text-slate-400 mt-1 flex items-center justify-between">
                  <span>Author: {activeDiffCR.requester_email} ({activeDiffCR.department || 'Governance'})</span>
                  <span>Effective Date: <strong>{formatDateDDMMYY('2026-01-01')}</strong></span>
                </div>
              </div>

              {/* Operational & Process Impact (if provided) */}
              {activeDiffCR.operational_impact && (
                <div className="p-3 bg-blue-50/60 border border-blue-200 rounded-xl space-y-1 text-xs">
                  <span className="text-[10px] font-extrabold text-blue-800 uppercase tracking-wider block">
                    Operational &amp; Process Impact Assessment
                  </span>
                  <p className="text-blue-950 font-medium italic">
                    "{activeDiffCR.operational_impact}"
                  </p>
                </div>
              )}

              {/* Supporting Attachments Section */}
              {(() => {
                let attList = [];
                if (Array.isArray(activeDiffCR.attachments)) {
                  attList = activeDiffCR.attachments;
                } else if (typeof activeDiffCR.attachments === 'string') {
                  try {
                    attList = JSON.parse(activeDiffCR.attachments) || [];
                  } catch {
                    attList = [];
                  }
                }

                return (
                  <div className="p-3.5 bg-white border border-slate-200 rounded-xl space-y-2 shadow-2xs">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
                        <Paperclip className="h-3.5 w-3.5 text-teal-600" /> Supporting Attachments &amp; Documentation
                      </span>
                      {attList.length > 0 && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-50 text-teal-700 border border-teal-200">
                          {attList.length} {attList.length === 1 ? 'document' : 'documents'}
                        </span>
                      )}
                    </div>

                    {attList.length === 0 ? (
                      <div className="p-3 bg-slate-50 border border-slate-100 rounded-lg text-xs text-slate-400 italic flex items-center gap-2">
                        <FileText className="h-4 w-4 text-slate-300 shrink-0" />
                        <span>No supporting attachments uploaded for this proposal.</span>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {attList.map((att, idx) => {
                          const fileName = att.name || att.filename || `Document_${idx + 1}.pdf`;
                          const fileType = att.type || (fileName.toLowerCase().endsWith('.pdf') ? 'PDF Document' : 'Document');
                          const fileSize = att.size || '450 KB';
                          return (
                            <div
                              key={idx}
                              className="flex items-center justify-between p-2.5 bg-slate-50 hover:bg-slate-100 border border-slate-200/80 rounded-lg transition-colors group"
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <div className="p-1.5 bg-white border border-slate-200 rounded text-teal-600 shadow-2xs shrink-0">
                                  <FileText className="h-4 w-4" />
                                </div>
                                <div className="min-w-0">
                                  <p className="text-xs font-semibold text-slate-700 truncate" title={fileName}>
                                    {fileName}
                                  </p>
                                  <p className="text-[10px] text-slate-400">
                                    {fileType} &bull; {fileSize}
                                  </p>
                                </div>
                              </div>
                              <button
                                type="button"
                                onClick={() => addToast(`Opening attachment: ${fileName}`, 'info')}
                                title="View / Download Document"
                                className="p-1.5 text-slate-400 hover:text-teal-600 hover:bg-white rounded transition-colors shrink-0"
                              >
                                <Download className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })()}

              {/* VIEW A: FOR REQUESTORS (Simple comparison status) */}
              {currentUser?.persona_type === 'FRONTEND_USER' ? (
                <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-700">Your Submitted Change vs Live Authority:</span>
                    <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold ${
                      activeDiffCR.status === 'SUBMITTED' ? 'bg-amber-100 text-amber-800' :
                      activeDiffCR.status === 'APPROVED' ? 'bg-blue-100 text-blue-800' :
                      activeDiffCR.status === 'PUBLISHED' ? 'bg-emerald-100 text-emerald-800' :
                      'bg-rose-100 text-rose-800'
                    }`}>
                      Current Stage: {activeDiffCR.status}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="p-3 bg-white border border-slate-200 rounded-lg">
                      <span className="text-[10px] font-bold text-slate-400 uppercase block mb-1">Live Authority (v{activeDiffCR.base_version})</span>
                      <p className="font-medium text-slate-700">
                        {activeDiffCR.current_value?.composite_authority || activeDiffCR.current_value?.compositeAuthority || 'Original rule'}
                      </p>
                    </div>
                    <div className="p-3 bg-teal-50 border border-teal-200 rounded-lg">
                      <span className="text-[10px] font-bold text-teal-700 uppercase block mb-1">Your Proposed Authority</span>
                      <p className="font-bold text-teal-950">
                        {activeDiffCR.proposed_value?.composite_authority || activeDiffCR.proposed_value?.authority || 'Proposed update'}
                      </p>
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-500 italic">
                    Your proposal is currently routed through the Risk &amp; Governance review sequence.
                  </p>
                </div>
              ) : currentUser?.persona_type === 'APPROVER' || currentUser?.role === 'DOA_ADMINISTRATOR' ? (
                /* VIEW B: FOR EXECUTIVE APPROVERS (High-Level Summary Decision Card) */
                <div className="p-4 bg-gradient-to-br from-slate-50 to-teal-50/40 border border-teal-200/80 rounded-xl space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-extrabold text-slate-800 uppercase tracking-wider">Executive Decision Summary</span>
                    <span className="px-2 py-0.5 bg-teal-100 text-teal-800 rounded font-bold text-[10px]">
                      Requires Executive Sign-Off
                    </span>
                  </div>

                  <div className="p-3 bg-white border border-slate-200 rounded-lg space-y-1 text-xs">
                    <div className="flex justify-between text-slate-500 text-[11px]">
                      <span>Decision Domain: <strong>{activeDiffCR.department || 'Finance'}</strong></span>
                      <span>Governance Impact: <strong className="text-amber-700">Threshold Adjustment</strong></span>
                    </div>
                    <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs">
                      <div>
                        <span className="text-[10px] font-bold text-slate-400 block uppercase">Current Authority</span>
                        <span className="font-bold text-slate-700">{activeDiffCR.current_value?.composite_authority || 'Original'}</span>
                      </div>
                      <ArrowRight className="h-4 w-4 text-teal-600" />
                      <div>
                        <span className="text-[10px] font-bold text-teal-700 block uppercase">Proposed New Authority</span>
                        <span className="font-black text-teal-900">{activeDiffCR.proposed_value?.composite_authority || activeDiffCR.proposed_value?.authority || 'Updated'}</span>
                      </div>
                    </div>
                  </div>

                  {/* 4-Eye Workflow Verification Status Check */}
                  <div className="p-3 bg-slate-900 text-white rounded-xl space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-extrabold uppercase tracking-wider text-teal-400 flex items-center gap-1.5">
                        <ShieldCheck className="h-3.5 w-3.5 text-teal-400" />
                        4-Eye Workflow &amp; Prerequisite Verification Check
                      </span>
                      <span className="px-2 py-0.5 bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 rounded text-[9px] font-bold">
                        Pre-Checks Completed
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-2 text-[11px] pt-1 border-t border-slate-800">
                      <div className="flex items-center gap-1.5 text-slate-300">
                        <CheckCircle className="h-3 w-3 text-emerald-400 flex-shrink-0" />
                        <span>Business Justification logged</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-slate-300">
                        <CheckCircle className="h-3 w-3 text-emerald-400 flex-shrink-0" />
                        <span>Operational Impact evaluated</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-slate-300">
                        <CheckCircle className="h-3 w-3 text-emerald-400 flex-shrink-0" />
                        <span>Risk &amp; Governance vetted</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-slate-300">
                        <CheckCircle className="h-3 w-3 text-emerald-400 flex-shrink-0" />
                        <span>Optimistic Concurrency (v{activeDiffCR.base_version}) verified</span>
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                /* VIEW C: FOR RISK & REVIEWERS (Field-by-Field Technical Diff Engine) */
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-extrabold text-slate-400 uppercase tracking-wider block">
                      Field Comparison (Automatic Change Highlighting)
                    </span>
                  </div>
                  
                  {isLoadingDiff ? (
                    <div className="py-8 text-center text-xs text-slate-400">
                      <RefreshCw className="h-5 w-5 animate-spin mx-auto mb-2 text-teal-600" />
                      Calculating field differences...
                    </div>
                  ) : !diffDetails || diffDetails.diffs.length === 0 ? (
                    <div className="p-4 bg-slate-50 rounded-xl text-center text-xs text-slate-400 italic">
                      No field differences found or entire new proposal.
                    </div>
                  ) : (
                    <div className="border border-slate-200 rounded-xl overflow-hidden divide-y divide-slate-100">
                      {diffDetails.diffs
                        .filter(d => d.change_type !== 'UNCHANGED' || activeDiffCR.request_type === 'ADD')
                        .map((d) => {
                          const isMod = d.change_type === 'MODIFIED';
                          const isAdd = d.change_type === 'ADDED';
                          const isDel = d.change_type === 'REMOVED';

                          return (
                            <div key={d.field} className="p-3 bg-white text-xs space-y-1.5">
                              <div className="flex items-center justify-between">
                                <span className="font-bold text-slate-700">{d.field_label}</span>
                                <span className={`px-2 py-0.2 rounded text-[9px] font-extrabold uppercase ${
                                  isMod ? 'bg-amber-100 text-amber-900 border border-amber-300' :
                                  isAdd ? 'bg-emerald-100 text-emerald-900 border border-emerald-300' :
                                  isDel ? 'bg-rose-100 text-rose-900 border border-rose-300' :
                                  'bg-slate-100 text-slate-500'
                                }`}>
                                  {d.change_type}
                                </span>
                              </div>

                              <div className="grid grid-cols-2 gap-3 pt-1">
                                {/* Current Value */}
                                <div className="p-2.5 rounded-lg bg-rose-50/50 border border-rose-100/70">
                                  <span className="text-[9px] uppercase font-bold text-rose-500 block mb-0.5">Current Value</span>
                                  <span className="font-medium text-slate-700 break-words">
                                    {d.current_value ? String(d.current_value) : <em className="text-slate-400 font-normal">None</em>}
                                  </span>
                                </div>

                                {/* Proposed Value */}
                                <div className="p-2.5 rounded-lg bg-emerald-50/50 border border-emerald-100/70">
                                  <span className="text-[9px] uppercase font-bold text-emerald-600 block mb-0.5">Proposed Value</span>
                                  <span className="font-semibold text-slate-800 break-words">
                                    {d.proposed_value ? String(d.proposed_value) : <em className="text-slate-400 font-normal">None</em>}
                                  </span>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                    </div>
                  )}
                </div>
              )}

            </div>

            {/* Inline Rejection Comments Box */}
            {diffRejectBoxOpen && (
              <div className="p-3.5 bg-rose-50/70 border border-rose-200 rounded-xl space-y-2.5 animate-fade-in">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800">
                    Comments
                  </span>
                </div>
                <textarea
                  rows={3}
                  value={diffRejectComment}
                  onChange={(e) => setDiffRejectComment(e.target.value)}
                  placeholder="Type here..."
                  className="w-full text-xs font-medium border border-rose-200 bg-white rounded-lg p-2.5 focus:outline-none focus:ring-2 focus:ring-rose-500/20 focus:border-rose-400 placeholder-slate-400 shadow-2xs"
                  autoFocus
                />
                <div className="flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setDiffRejectBoxOpen(false);
                      setDiffRejectComment('');
                    }}
                    className="px-3 py-1.5 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      if (!diffRejectComment.trim()) {
                        addToast('Please enter comments explaining the rejection rationale.', 'error');
                        return;
                      }
                      await handleRejectCR(activeDiffCR.id, diffRejectComment);
                      setDiffRejectBoxOpen(false);
                      setDiffRejectComment('');
                      setActiveDiffCR(prev => prev ? { ...prev, status: 'REJECTED' } : null);
                    }}
                    className="px-4 py-1.5 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                  >
                    <X className="h-3.5 w-3.5" /> Confirm Rejection
                  </button>
                </div>
              </div>
            )}

            {/* Modal Footer with Actions */}
            <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2.5">
              {isOwnChangeRequest(activeDiffCR) ? (
                <span className="px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-[11px] font-bold">
                  VAL-06 SoD: Self-Authored Proposal (Independent Review Required)
                </span>
              ) : activeDiffCR.status === 'REJECTED' ? (
                <span className="px-3 py-1.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-bold flex items-center gap-1.5">
                  <X className="h-3.5 w-3.5" /> Proposal Rejected
                </span>
              ) : activeDiffCR.status === 'APPROVED' ? (
                <div className="flex items-center gap-2">
                  <span className="px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold flex items-center gap-1.5">
                    <Check className="h-3.5 w-3.5" /> Proposal Approved
                  </span>
                  {['ADMIN', 'DOA_ADMINISTRATOR', 'GOVERNANCE_TEAM'].includes(currentUser.role) && (
                    <button
                      type="button"
                      onClick={() => handlePublishCR(activeDiffCR.id)}
                      className="px-4 py-2 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                    >
                      <Send className="h-3.5 w-3.5" /> Publish New Version
                    </button>
                  )}
                </div>
              ) : activeDiffCR.status === 'PUBLISHED' ? (
                <span className="px-3 py-1.5 rounded-lg bg-blue-50 border border-blue-200 text-blue-800 text-xs font-bold flex items-center gap-1.5">
                  <CheckCheck className="h-3.5 w-3.5" /> Published to Active Matrix
                </span>
              ) : (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setDiffRejectBoxOpen(prev => !prev)}
                    className={`px-3.5 py-2 text-xs font-bold rounded-lg transition-colors flex items-center gap-1.5 ${
                      diffRejectBoxOpen
                        ? 'bg-rose-200 text-rose-900 border border-rose-300'
                        : 'text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 shadow-2xs'
                    }`}
                  >
                    <X className="h-3.5 w-3.5" /> Reject
                  </button>

                  <button
                    type="button"
                    onClick={async () => {
                      await handleApproveCR(activeDiffCR.id, 'Approved in Proposal Review session');
                      setActiveDiffCR(prev => prev ? { ...prev, status: 'APPROVED' } : null);
                    }}
                    className="px-4 py-2 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg shadow-sm transition-colors flex items-center gap-1.5"
                  >
                    <Check className="h-3.5 w-3.5" /> Approve
                  </button>
                </div>
              )}
            </div>

          </div>
        </div>
      )}

      {/* Decision Rationale Modal (Obligatory Comment for APPROVE / REJECT) */}
      {decisionModal.isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fade-in">
          <div className="bg-white rounded-3xl max-w-lg w-full p-6 shadow-2xl border border-slate-200 space-y-5 animate-scale-up">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2.5">
                <div className={`p-2 rounded-xl ${
                  decisionModal.action === 'APPROVE' ? 'bg-emerald-50 text-emerald-600' : 'bg-rose-50 text-rose-600'
                }`}>
                  {decisionModal.action === 'APPROVE' ? <Check className="h-5 w-5" /> : <X className="h-5 w-5" />}
                </div>
                <div>
                  <h3 className="font-extrabold text-slate-800 text-base">
                    {decisionModal.action === 'APPROVE' ? 'Executive Formal Approval' : 'Executive Formal Rejection'}
                  </h3>
                  <p className="text-[11px] text-slate-400">Change Request #{decisionModal.crId}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setDecisionModal({ isOpen: false, crId: null, action: 'APPROVE', rationale: '' })}
                className="text-slate-400 hover:text-slate-600 p-1"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-3">
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200/80 text-xs text-slate-600 space-y-1">
                <div className="flex items-center justify-between font-bold text-slate-700">
                  <span>Sign-Off Authority:</span>
                  <span className="text-teal-700">{currentUser?.full_name} ({currentUser?.designation || currentUser?.role})</span>
                </div>
                <p className="text-[11px] text-slate-400">
                  {decisionModal.action === 'APPROVE' 
                    ? 'Issuing a binding approval confirms that you have verified the 4-eye review checks and operational statements.' 
                    : 'Rejection requires detailed feedback indicating governance or policy conflicts.'}
                </p>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold text-slate-700 flex items-center justify-between">
                  <span>{decisionModal.action === 'REJECT' ? 'Comments' : 'Obligatory Rationale & Decision Comments'} <span className="text-rose-500">*</span></span>
                  <span className="text-[10px] text-slate-400 font-normal">Audit-logged</span>
                </label>
                <textarea
                  rows={4}
                  value={decisionModal.rationale}
                  onChange={(e) => setDecisionModal(prev => ({ ...prev, rationale: e.target.value }))}
                  placeholder={decisionModal.action === 'REJECT' ? 'Type here...' : 'State your formal justification, executive sign-off remarks, or required amendments...'}
                  className="w-full text-xs font-medium border border-slate-200 rounded-xl p-3 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 shadow-2xs"
                  required
                />
              </div>
            </div>

            <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setDecisionModal({ isOpen: false, crId: null, action: 'APPROVE', rationale: '' })}
                className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl transition-all"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDecision}
                disabled={!decisionModal.rationale.trim()}
                className={`px-5 py-2 text-xs font-black rounded-xl text-white shadow-md transition-all flex items-center gap-1.5 ${
                  decisionModal.action === 'APPROVE' 
                    ? 'bg-emerald-600 hover:bg-emerald-700 shadow-emerald-500/20' 
                    : 'bg-rose-600 hover:bg-rose-700 shadow-rose-500/20'
                } disabled:opacity-50`}
              >
                {decisionModal.action === 'APPROVE' ? (
                  <>
                    <Check className="h-4 w-4" /> Issue Binding Approval
                  </>
                ) : (
                  <>
                    <X className="h-4 w-4" /> Issue Binding Rejection
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}


      {/* Floating DOA Governance Policy Assistant Bot */}
      {currentUser && (
        <ChatbotWidget
          userRole={currentUser.role}
          currentUser={currentUser}
          onInspectRecord={(recordId) => {
            const found = doaRecords.find((r) => String(r.id) === String(recordId));
            if (found) {
              setSelectedRecord(found);
            } else {
              setActiveTab('search');
              setSearchQuery(String(recordId));
            }
          }}
          onNavigate={(target) => {
            if (target === 'new-proposal') {
              setActiveTab('request');
              setActionMode('Add');
            } else if (target === 'doa-matrix') {
              setActiveTab('search');
            } else if (target === 'audit-trail') {
              setActiveTab('audit');
            } else if (target === 'diff-inspector') {
              setActiveTab('queue');
            }
          }}
        />
      )}

      {/* Organization Hierarchy Modal (MS Teams Style) */}
      <OrgChartModal 
        isOpen={showOrgChartModal} 
        onClose={() => setShowOrgChartModal(false)} 
        initialUser={currentUser} 
      />

      {/* Company Internal Email Notifications Prototype */}
      {currentUser && (
        <CompanyEmailModal
          isOpen={showEmailModal}
          onClose={() => setShowEmailModal(false)}
          currentUser={currentUser}
          changeRequests={changeRequests}
          onNavigateTab={(tabId) => {
            setActiveTab(tabId);
            setSelectedRecord(null);
          }}
        />
      )}

      {/* Footer Branding */}
      <footer className="bg-white border-t border-slate-200 shadow-sm mt-auto py-4">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex items-center justify-between">
          <div className="flex items-center">
            <img 
              src={proNexusBrand} 
              alt="Pro Nexus" 
              className="h-9 sm:h-10 w-auto object-contain" 
            />
          </div>
          <p className="text-xs text-slate-400">
            &copy; {new Date().getFullYear()} Pro Nexus. All rights reserved.
          </p>
        </div>
      </footer>
    </div>
  );
}
