/**
 * API Service for DOA Workflow Tool Prototype
 * Connects frontend to FastAPI backend running on http://localhost:8000/api
 */

const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

// Helper for local storage token
export const getStoredToken = () => localStorage.getItem('doa_access_token');
export const setStoredToken = (token) => localStorage.setItem('doa_access_token', token);
export const removeStoredToken = () => {
  localStorage.removeItem('doa_access_token');
  localStorage.removeItem('doa_user_profile');
};

export const getStoredUser = () => {
  try {
    const u = localStorage.getItem('doa_user_profile');
    return u ? JSON.parse(u) : null;
  } catch (e) {
    return null;
  }
};

export const setStoredUser = (user) => {
  localStorage.setItem('doa_user_profile', JSON.stringify(user));
};

async function request(endpoint, options = {}) {
  const token = getStoredToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {})
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const url = `${BASE_URL}${endpoint}`;
  const config = {
    ...options,
    headers
  };

  try {
    const res = await fetch(url, config);
    if (!res.ok) {
      let errorData;
      try {
        errorData = await res.json();
      } catch (e) {
        errorData = { detail: res.statusText };
      }
      const err = new Error(errorData.detail || `Request failed with status ${res.status}`);
      err.status = res.status;
      err.data = errorData;
      throw err;
    }

    const data = res.status === 204 ? null : await res.json();

    if (
      typeof window !== 'undefined' &&
      options.method?.toUpperCase() === 'POST' &&
      !endpoint.startsWith('/auth') &&
      !endpoint.startsWith('/chatbot')
    ) {
      window.dispatchEvent(new Event('doa-emails-updated'));
    }

    return data;
  } catch (error) {
    console.error(`API Request Error [${endpoint}]:`, error);
    throw error;
  }
}

export const api = {
  // Authentication
  async login(email, password) {
    const data = await request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
    setStoredToken(data.access_token);
    setStoredUser({
      id: data.user_id,
      email: data.email,
      full_name: data.full_name,
      role: data.role,
      persona_type: data.persona_type || 'FRONTEND_USER',
      designation: data.designation || '',
      department: data.department || ''
    });
    return data;
  },

  async getMe() {
    return await request('/auth/me');
  },

  logout() {
    removeStoredToken();
  },

  async forgotPassword(email) {
    return await request('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email })
    });
  },

  async verifyOtp(email, otp) {
    return await request('/auth/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ email, otp })
    });
  },

  async resetPassword(email, resetToken, newPassword) {
    return await request('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({
        email,
        reset_token: resetToken,
        new_password: newPassword
      })
    });
  },

  // Functionality 5: Designation-wise authorities & Governance KPI Categories
  async getDesignationMatrix(params = 'ceo') {
    if (typeof params === 'string') {
      return await request(`/user/designation-matrix?designation_key=${encodeURIComponent(params)}`);
    }
    const query = new URLSearchParams();
    if (params.designation_key) query.append('designation_key', params.designation_key);
    if (params.category_id) query.append('category_id', params.category_id);
    if (params.option_id) query.append('option_id', params.option_id);
    const queryString = query.toString();
    return await request(`/user/designation-matrix${queryString ? `?${queryString}` : ''}`);
  },

  // Functionality 7: Pre-set Management Reports
  async getManagementReports(reportType = 'active_by_dept') {
    return await request(`/user/reports/management?report_type=${encodeURIComponent(reportType)}`);
  },

  // Functionality 9: HR System Integration
  async getHrIntegration() {
    return await request('/user/hr-integration');
  },

  // Dashboard KPIs
  async getDashboardSummary() {
    return await request('/dashboard/summary');
  },

  // DOA Master Records
  async getDoaRecords(params = {}) {
    const query = new URLSearchParams();
    if (params.parent_function && params.parent_function !== 'All') {
      query.append('parent_function', params.parent_function);
    }
    if (params.business_line) {
      query.append('business_line', params.business_line);
    }
    if (params.status) {
      query.append('status', params.status);
    }
    if (params.search) {
      query.append('search', params.search);
    }
    if (params.key_non_key && params.key_non_key !== 'All') {
      query.append('key_non_key', params.key_non_key);
    }
    const queryString = query.toString();
    return await request(`/doa${queryString ? `?${queryString}` : ''}`);
  },

  async getDoaRecord(id) {
    return await request(`/doa/${id}`);
  },

  async getDoaVersions(id) {
    return await request(`/doa/${id}/versions`);
  },

  async archiveDoa(id) {
    return await request(`/doa/${id}/archive`, { method: 'POST' });
  },

  // Change Requests
  async getChangeRequests(status) {
    const endpoint = status ? `/change-requests?status=${status}` : '/change-requests';
    return await request(endpoint);
  },

  async getChangeRequest(id) {
    return await request(`/change-requests/${id}`);
  },

  async getChangeRequestDiff(id) {
    return await request(`/change-requests/${id}/diff`);
  },

  async createChangeRequest(data) {
    return await request('/change-requests', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  },

  async approveChangeRequest(id, comment = '') {
    return await request(`/change-requests/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async rejectChangeRequest(id, comment = '') {
    return await request(`/change-requests/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async publishChangeRequest(id) {
    return await request(`/change-requests/${id}/publish`, {
      method: 'POST'
    });
  },

  // Audit Logs
  async getAuditLogs(params = {}) {
    const query = new URLSearchParams();
    if (params.action) query.append('action', params.action);
    if (params.record_id) query.append('record_id', params.record_id);
    const qs = query.toString();
    return await request(`/audit${qs ? `?${qs}` : ''}`);
  },

  // Taxonomy
  async getFunctionTaxonomy() {
    return await request('/taxonomy/functions');
  },

  async getCommitteesTaxonomy() {
    return await request('/taxonomy/committees');
  },

  async getGovernanceDocuments() {
    return await request('/taxonomy/governance-documents');
  },

  async getWorkflowRules() {
    return await request('/taxonomy/workflow-rules');
  },

  async getStatuses() {
    return await request('/taxonomy/statuses');
  },

  // Role-Dedicated RBAC API endpoints
  async getUserDashboard() {
    return await request('/user/dashboard');
  },

  async getGovernanceDashboard() {
    return await request('/governance/dashboard');
  },

  async getGovernanceQueue() {
    return await request('/governance/queue');
  },

  async getGovernanceDiff(crId) {
    return await request(`/governance/queue/${crId}/diff`);
  },

  async addGovernanceComment(crId, comment) {
    return await request(`/governance/requests/${crId}/comment`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async requestGovernanceClarification(crId, comment) {
    return await request(`/governance/requests/${crId}/clarification`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async tagGovernanceStakeholders(crId, stakeholders) {
    return await request(`/governance/requests/${crId}/tag`, {
      method: 'POST',
      body: JSON.stringify({ stakeholders })
    });
  },

  async rerouteGovernanceRequest(crId, targetCommittee, reason) {
    return await request(`/governance/requests/${crId}/reroute`, {
      method: 'POST',
      body: JSON.stringify({ target_committee: targetCommittee, reason })
    });
  },

  async escalateGovernanceRequest(crId, reason) {
    return await request(`/governance/requests/${crId}/escalate`, {
      method: 'POST',
      body: JSON.stringify({ reason })
    });
  },

  async publishGovernanceRequest(crId) {
    return await request(`/governance/requests/${crId}/publish`, {
      method: 'POST'
    });
  },

  async getDoaAdminDashboard() {
    return await request('/doa-admin/dashboard');
  },

  async requestClarification(crId, comment) {
    return await request(`/doa-admin/requests/${crId}/clarification`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async resubmitChangeRequest(crId, comment) {
    return await request(`/doa-admin/requests/${crId}/resubmit`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async withdrawChangeRequest(crId, comment) {
    return await request(`/doa-admin/requests/${crId}/withdraw`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  async validateRecord(payload) {
    return await request('/doa-admin/validate-record', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  async getSystemAdminDashboard() {
    return await request('/system-admin/dashboard');
  },

  async getSystemTelemetry() {
    return await request('/system-admin/telemetry');
  },

  // =========================================================================
  // 7 SPECIFIC USER ROLE BACKEND APIS
  // =========================================================================

  // 1. Requestor / Business Line Analyst
  async getRequestorDashboard() {
    return await request('/requestor/dashboard');
  },
  async getRequestorProposals() {
    return await request('/requestor/proposals');
  },
  async submitRequestorProposal(data) {
    return await request('/requestor/proposals', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  },
  async withdrawRequestorProposal(crId) {
    return await request(`/requestor/proposals/${crId}/withdraw`, {
      method: 'POST'
    });
  },

  // 2. Process Owner (Operational Lead)
  async getProcessOwnerDashboard() {
    return await request('/process-owner/dashboard');
  },
  async getProcessOwnerQueue() {
    return await request('/process-owner/queue');
  },
  async endorseProcessImpact(crId, operationalImpact) {
    return await request(`/process-owner/requests/${crId}/endorse`, {
      method: 'POST',
      body: JSON.stringify({ operational_impact: operationalImpact })
    });
  },

  // 3. Department / Function Owner
  async getDeptOwnerDashboard() {
    return await request('/dept-owner/dashboard');
  },
  async getDeptOwnerQueue() {
    return await request('/dept-owner/queue');
  },
  async getDepartmentDoas() {
    return await request('/dept-owner/department-doas');
  },
  async deptOwnerSignoff(crId, comment) {
    return await request(`/dept-owner/requests/${crId}/signoff`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  // 4. Authority Owner (Charter & Mandates)
  async getAuthorityOwnerDashboard() {
    return await request('/authority-owner/dashboard');
  },
  async getAuthorityMandatesMatrix() {
    return await request('/authority-owner/matrix');
  },
  async verifyAuthorityMandate(crId, comment) {
    return await request(`/authority-owner/requests/${crId}/verify-mandate`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  // 5. Reviewer (2LoD Risk & Policy Review)
  async getReviewerDashboard() {
    return await request('/reviewer/dashboard');
  },
  async getReviewerQueue() {
    return await request('/reviewer/queue');
  },
  async getReviewerDiff(crId) {
    return await request(`/reviewer/diff/${crId}`);
  },
  async recommendReviewerCR(crId, comment) {
    return await request(`/reviewer/requests/${crId}/recommend`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  // 6. Approver (Executive Approver)
  async getApproverDashboard() {
    return await request('/approver/dashboard');
  },
  async getApproverInbox() {
    return await request('/approver/inbox');
  },
  async makeApproverDecision(crId, action, comment) {
    return await request(`/approver/requests/${crId}/decision?action=${action}`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },

  // 7. Audit Read-Only (Assurance & Compliance)
  async getAuditReadonlyDashboard() {
    return await request('/audit-readonly/dashboard');
  },
  async getAuditDoaVersions(doaId) {
    return await request(`/audit-readonly/versions/${doaId}`);
  },
  async getAuditLedger(skip = 0, limit = 100) {
    return await request(`/audit-readonly/ledger?skip=${skip}&limit=${limit}`);
  },

  // 8. Persona-specific Management Reports (Functionality 7)
  async getRoleReport(endpointUrl) {
    return await request(endpointUrl);
  },

  // 9. Governance Assistant Chatbot
  async queryChatbot(message, context = {}, history = []) {
    return await request('/chatbot/query', {
      method: 'POST',
      body: JSON.stringify({ message, context, history })
    });
  },

  // 10. Supplementary BRD Governance Endpoints
  async validateDecisionAreaProposal(data) {
    return await request('/supplementary/validate-proposal', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  },
  async getAuthoritativeSources() {
    return await request('/supplementary/authoritative-sources');
  },
  async triggerSourceImpact(sourceId) {
    return await request(`/supplementary/authoritative-sources/${sourceId}/trigger-impact`, {
      method: 'POST'
    });
  },
  async getExpenditureLimits() {
    return await request('/supplementary/expenditure-limits');
  },
  async getExceptionRequests() {
    return await request('/supplementary/exceptions');
  },
  async createExceptionRequest(data) {
    return await request('/supplementary/exceptions', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  },
  async actionExceptionRequest(exceptionId, action, rationale, amendments = null) {
    return await request(`/supplementary/exceptions/${exceptionId}/action`, {
      method: 'POST',
      body: JSON.stringify({ action, rationale, amendments })
    });
  },
  async getBahrainKsaAlignmentReport() {
    return await request('/supplementary/reports/bahrain-ksa-alignment');
  },
  async compareCrossGeography(data) {
    return await request('/supplementary/cross-geography/compare', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  },
  async reconstructPointInTime(targetDate, entity = null) {
    return await request('/supplementary/point-in-time/reconstruct', {
      method: 'POST',
      body: JSON.stringify({ target_date: targetDate, entity })
    });
  },
  async getCertifications() {
    return await request('/supplementary/certifications');
  },
  async getTemporaryDelegations() {
    return await request('/supplementary/temporary-delegations');
  },
  async getGovernanceFindings() {
    return await request('/supplementary/findings');
  },

  // =========================================================================
  // IN-APP COMPANY EMAIL NOTIFICATIONS
  // =========================================================================
  async getEmails() {
    return await request('/emails');
  },
  async markEmailRead(emailId) {
    return await request(`/emails/${emailId}/read`, {
      method: 'POST'
    });
  },
  async markAllEmailsRead() {
    return await request('/emails/read-all', {
      method: 'POST'
    });
  },

  // =========================================================================
  // DOA EXCEPTIONAL WORKFLOW ENGINE (3-Way Admin SoD, TTL, Hash Ledger)
  // =========================================================================
  async getGovernanceTiers() {
    return await request('/exceptions/tiers');
  },
  async getEligibleCandidates() {
    return await request('/exceptions/eligible-candidates');
  },
  async evaluateCaseRules(payload) {
    return await request('/exceptions/evaluate-case', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  async intakeCaseException(payload) {
    return await request('/exceptions/intake', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  async uploadExceptionEvidence(file) {
    const token = getStoredToken();
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${BASE_URL}/exceptions/upload-evidence`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(errData.detail || 'Evidence upload failed');
    }
    return await res.json();
  },
  async getCaseExceptionsQueue(statusFilter = null) {
    const qs = statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : '';
    return await request(`/exceptions/queue${qs}`);
  },
  async getCaseException(excId) {
    return await request(`/exceptions/${excId}`);
  },
  async getCaseExceptionDiff(excId) {
    return await request(`/exceptions/${excId}/diff`);
  },
  async resolveCaseAuthorityChain(caseId, decisionAreaId) {
    return await request(`/exceptions/resolve/${encodeURIComponent(caseId)}?decision_area_id=${encodeURIComponent(decisionAreaId)}`);
  },
  async submitMakerDraft(excId, payload) {
    return await request(`/exceptions/${excId}/maker-draft`, {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  async reviewCheckerDecision(excId, decision, notes) {
    return await request(`/exceptions/${excId}/checker-review`, {
      method: 'POST',
      body: JSON.stringify({ decision, notes })
    });
  },
  async executeCaseExceptionStep(excId, comment = '') {
    return await request(`/exceptions/${excId}/execute-step`, {
      method: 'POST',
      body: JSON.stringify({ comment })
    });
  },
  async verifyAuditLedger() {
    return await request('/exceptions/ledger/verify');
  },

  // Sys Admin Platform, IAM Dual Control, HR OOO & TTL Scheduler
  async getIamUsers() {
    return await request('/sysadmin/iam/users');
  },
  async provisionIamUser(payload) {
    return await request('/sysadmin/iam/users', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  async getIamRoleRequests() {
    return await request('/sysadmin/iam/role-requests');
  },
  async createIamRoleRequest(payload) {
    return await request('/sysadmin/iam/role-requests', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  async signoffIamRoleRequest(reqId, decision, notes) {
    return await request(`/sysadmin/iam/role-requests/${reqId}/signoff`, {
      method: 'POST',
      body: JSON.stringify({ decision, notes })
    });
  },
  async getHrOooDirectory() {
    return await request('/sysadmin/hr-ooo');
  },
  async syncHrOooStatus(payload) {
    return await request('/sysadmin/hr-ooo/sync', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  async getTtlSchedulerStatus() {
    return await request('/sysadmin/ttl-scheduler');
  },
  async triggerTtlSweep() {
    return await request('/sysadmin/ttl-scheduler/sweep', {
      method: 'POST'
    });
  },
  async getSystemParameters() {
    return await request('/sysadmin/system-parameters');
  },
  async updateSystemParameters(payload) {
    return await request('/sysadmin/system-parameters', {
      method: 'PUT',
      body: JSON.stringify(payload)
    });
  },

  // =========================================================================
  // ENTERPRISE POLICY REPOSITORY (.pdf, .docx, .jpg/.jpeg)
  // =========================================================================
  async getPolicies() {
    return await request('/policies');
  },
  async getPolicyDocxPreview(policyId) {
    return await request(`/policies/${policyId}/preview`);
  },
  async fetchPolicyFileBlob(policyId) {
    const token = getStoredToken();
    const res = await fetch(`${BASE_URL}/policies/${policyId}/file`, {
      method: 'GET',
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(errData.detail || 'Failed to load policy document.');
    }
    const blob = await res.blob();
    return {
      blob,
      contentType: res.headers.get('content-type') || blob.type || 'application/octet-stream'
    };
  },
  async uploadNewPolicy(formData) {
    const token = getStoredToken();
    const res = await fetch(`${BASE_URL}/policies`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(errData.detail || 'Failed to upload policy document.');
    }
    return await res.json();
  },
  async uploadUpdatedPolicy(policyId, formData) {
    const token = getStoredToken();
    const res = await fetch(`${BASE_URL}/policies/${policyId}/update`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(errData.detail || 'Failed to update policy document.');
    }
    return await res.json();
  },
  async deletePolicy(policyId) {
    return await request(`/policies/${policyId}`, {
      method: 'DELETE'
    });
  }
};

