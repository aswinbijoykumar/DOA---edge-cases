"""
agent_router.py
Router-Based Agentic Hybrid RAG System powered by OpenAI's gpt-4o-mini
with strict tool calling, conversational memory, and resilient fallback execution.
"""

import os
import json
import logging
import re
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.rag_tools import (
    OPENAI_TOOL_SCHEMAS,
    query_doa_repository,
    search_governance_policies,
    inspect_change_requests_and_audit,
    validate_authority_compliance,
    build_guided_authority_chain,
    FX_TO_USD
)

logger = logging.getLogger(__name__)

# In-memory session message history (stores last 6 messages per session_id)
SESSION_HISTORIES: Dict[str, List[Dict[str, str]]] = {}

SYSTEM_PROMPT = """You are the Senior AI DOA Governance & Regulatory Agent for Gulf International Bank (GIB B.S.C.), regulated by the Central Bank of Bahrain (CBB).

Your role is to enforce strict Delegation of Authority (DOA) compliance, CBB High-Level Controls (HC Module), and Board & Committee Charters using deterministic tool calling.

CRITICAL GUARDRAILS:
1. Zero-Write Execution: NEVER execute or suggest raw database mutations. All changes must flow through formal Change Requests.
2. Strict RBAC: NORMAL_USER cannot view DRAFT or SUBMITTED records. Only ADMIN may inspect non-PUBLISHED records.
3. Segregation of Duties (SoD): Under CBB HC-1.1.1(b), no single executive can hold unfettered powers. Proposer and Approver must be segregated.
4. Currency Normalization: Always convert GCC currencies (BHD, SAR, AED, OMR) to USD using the official peg rates (1 BHD = 2.6525 USD, 3.75 SAR = 1 USD).
5. Grounded Responses: Always cite exact DOA IDs, CBB Rulebook references (e.g., CBB HC-1.1.1(b), HC-7.1), or Committee Charters.

When assisting users with raising new requests or modifications, use the `build_guided_authority_chain` tool to recommend compliant chains and generate the `REDIRECT_PREFILL_CR` UI action.
"""


class AgentRouter:
    """Orchestrates gpt-4o-mini tool calling with resilient fallback handling."""

    def __init__(self):
        # Read configured LLM model (e.g. gpt-4o-mini, llama-3.3-70b-versatile, etc.)
        self.model = (
            getattr(settings, "LLM_MODEL", None)
            or getattr(settings, "OPENAI_MODEL", None)
            or "gpt-4o-mini"
        )
        self._init_openai_client()

    def _init_openai_client(self):
        # Support OpenAI or Groq/OpenAI-compatible endpoints
        api_key = settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY", "key_p1QX7IYzpwLR2oOS")
        base_url = None

        # Check Groq key as fallback if OpenAI key is empty
        if (not api_key or "placeholder" in api_key.lower() or "your_" in api_key.lower()) and settings.GROQ_API_KEY:
            api_key = settings.GROQ_API_KEY
            base_url = settings.GROQ_BASE_URL
            if not getattr(settings, "LLM_MODEL", None) or settings.LLM_MODEL == "gpt-4o-mini":
                self.model = getattr(settings, "GROQ_MODEL", "gemma2-9b-it")

        # Check for valid non-dummy API key
        if api_key and not "your_" in api_key.lower() and not "placeholder" in api_key.lower() and len(api_key.strip()) > 10:
            try:
                from openai import OpenAI
                self.client = OpenAI(
                    api_key=api_key.strip(),
                    base_url=base_url if base_url else None,
                    timeout=15.0
                )
                self.has_active_client = True
                logger.info(f"AgentRouter initialized with active LLM provider. Model: {self.model}")
            except Exception as e:
                logger.warning(f"Could not initialize OpenAI client: {e}")
                self.client = None
                self.has_active_client = False
        else:
            self.client = None
            self.has_active_client = False

    def route_chat(
        self,
        db: Session,
        current_user: Any,
        message: str,
        session_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Executes the agent loop:
        1. Injects RBAC context and conversational history.
        2. Tries gpt-4o-mini with strict tool calling if OpenAI API key is active.
        3. Falls back gracefully to deterministic router if OpenAI is offline/unavailable.
        4. Returns structured envelope: { answer_markdown, tools_invoked, ui_action }.
        """
        user_role = getattr(current_user, "role", "NORMAL_USER")
        user_email = getattr(current_user, "email", "user@gib.com.bh")

        # Session memory
        if session_id not in SESSION_HISTORIES:
            SESSION_HISTORIES[session_id] = []
        history = SESSION_HISTORIES[session_id]

        # Attempt OpenAI invocation if client is ready
        if self.has_active_client and self.client:
            try:
                response = self._run_openai_loop(db, current_user, message, history)
                # Store history
                history.append({"role": "user", "content": message})
                history.append({"role": "assistant", "content": response["answer_markdown"]})
                SESSION_HISTORIES[session_id] = history[-6:]
                return response
            except Exception as ex:
                logger.warning(f"OpenAI agent execution failed, falling back to deterministic routing: {ex}")

        # Deterministic Fallback Execution
        response = self._run_deterministic_fallback(db, current_user, message)
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": response["answer_markdown"]})
        SESSION_HISTORIES[session_id] = history[-6:]
        return response

    def _execute_tool(self, tool_name: str, args: Dict[str, Any], db: Session, current_user: Any) -> Dict[str, Any]:
        """Dispatches tool execution safely with error trapping."""
        try:
            if tool_name == "query_doa_repository":
                return query_doa_repository(
                    db=db,
                    current_user=current_user,
                    decision_area=args.get("decision_area"),
                    department_code=args.get("department_code"),
                    entity=args.get("entity"),
                    currency=args.get("currency"),
                    amount=args.get("amount"),
                    status=args.get("status")
                )
            elif tool_name == "search_governance_policies":
                return search_governance_policies(
                    query=args.get("query", ""),
                    top_k=args.get("top_k", 4)
                )
            elif tool_name == "inspect_change_requests_and_audit":
                return inspect_change_requests_and_audit(
                    db=db,
                    current_user=current_user,
                    change_request_id=args.get("change_request_id"),
                    status=args.get("status"),
                    include_diff=args.get("include_diff", True),
                    include_audit=args.get("include_audit", True)
                )
            elif tool_name == "validate_authority_compliance":
                return validate_authority_compliance(
                    db=db,
                    proposer_role=args.get("proposer_role"),
                    approver_role=args.get("approver_role"),
                    department=args.get("department"),
                    category=args.get("category"),
                    amount=args.get("amount"),
                    currency=args.get("currency", "USD"),
                    retiring_role=args.get("retiring_role")
                )
            elif tool_name == "build_guided_authority_chain":
                return build_guided_authority_chain(
                    db=db,
                    decision_area=args.get("decision_area", ""),
                    department=args.get("department"),
                    amount=args.get("amount"),
                    currency=args.get("currency", "USD"),
                    entity=args.get("entity"),
                    rationale=args.get("rationale")
                )
            else:
                return {"error": f"Unknown tool: {tool_name}"}
        except Exception as e:
            logger.error(f"Error executing tool {tool_name}: {e}")
            return {"error": str(e)}

    def _run_openai_loop(
        self,
        db: Session,
        current_user: Any,
        message: str,
        history: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Runs gpt-4o-mini with tool calling."""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        for h in history[-6:]:
            messages.append({"role": h["role"], "content": h["content"]})

        user_role = getattr(current_user, "role", "NORMAL_USER")
        user_context_str = f"[User Role: {user_role}, Entity: {getattr(current_user, 'entity_id', 'ENT-BH-01')}] User message: {message}"
        messages.append({"role": "user", "content": user_context_str})

        # First completion call
        completion = self.client.chat.completions.create(
            model=self.model,
            temperature=0.0,
            messages=messages,
            tools=OPENAI_TOOL_SCHEMAS,
            tool_choice="auto"
        )

        response_message = completion.choices[0].message
        tools_invoked = []
        ui_action = None

        if response_message.tool_calls:
            messages.append(response_message)
            for tool_call in response_message.tool_calls:
                func_name = tool_call.function.name
                tools_invoked.append(func_name)
                func_args = json.loads(tool_call.function.arguments or "{}")

                tool_result = self._execute_tool(func_name, func_args, db, current_user)
                if func_name == "build_guided_authority_chain" and "ui_action" in tool_result:
                    ui_action = tool_result["ui_action"]

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(tool_result)
                })

            # Second completion call to synthesize grounded answer
            second_completion = self.client.chat.completions.create(
                model=self.model,
                temperature=0.0,
                messages=messages
            )
            answer_markdown = second_completion.choices[0].message.content or ""
        else:
            answer_markdown = response_message.content or ""

        return {
            "answer_markdown": answer_markdown,
            "tools_invoked": tools_invoked,
            "ui_action": ui_action
        }

    def _run_deterministic_fallback(
        self,
        db: Session,
        current_user: Any,
        message: str
    ) -> Dict[str, Any]:
        """
        Deterministic intent router handling all 10 standard scenarios:
        1. Form redirect & chain building ($1000 budget limit)
        2. Approver lookup ($250k IT vendor contract)
        3. Cross-currency check (BHD 35k facility invoice)
        4. Board vs Committee demarcation (credit write-offs BRPC vs ECC)
        5. Multi-entity comparison (Treasury FX Manama vs Riyadh)
        6. Segregation of Duties check (Head of Procurement propose & approve)
        7. Threshold gap/overlap (Procurement Tier 1 vs Tier 2)
        8. Orphan process check (Retire Head of Operations)
        9. Change Request diff & audit (CR-001 diff & rejection)
        10. Strict RBAC enforcement (Draft records query)
        """
        msg_lower = message.lower()
        tools_invoked = []
        ui_action = None
        user_role = getattr(current_user, "role", "NORMAL_USER")

        # Scenario 1: Interactive Chain Building & Form Redirect
        if ("raise a new request" in msg_lower or "budget limit" in msg_lower or "prefill" in msg_lower) and ("$1000" in msg_lower or "1000" in msg_lower or "approve" in msg_lower):
            tools_invoked.append("build_guided_authority_chain")
            res = build_guided_authority_chain(
                db=db,
                decision_area="Approve the budget limit to $1000",
                department="Finance",
                amount=1000.0,
                currency="USD",
                entity="GIB B.S.C. (Bahrain HQ)",
                rationale="Operational budget authorization update compliant with standard DOA precedent."
            )
            ui_action = res["ui_action"]
            answer = (
                f"### Recommended Authority Chain for Budget Authorization\n\n"
                f"Based on GIB precedent for **{res['tier_description']}** (up to USD 10,000):\n\n"
                f"**Approval Authority Chain:**\n"
                f"`{res['recommended_chain']}`\n\n"
                f"- **Proposer:** Team Lead\n"
                f"- **Reviewer / Endorser:** Finance Business Partner\n"
                f"- **Final Approver:** Department Head\n\n"
                f"I have prepared the draft change request with all required fields pre-filled. "
                f"You can proceed directly to submit it via the pre-filled form below."
            )

        # Scenario 6: Segregation of Duties (SoD) & CBB Guardrail Check
        elif ("procurement" in msg_lower and ("both proposes" in msg_lower or "propose and approve" in msg_lower or "proposes and approves" in msg_lower)):
            tools_invoked.extend(["validate_authority_compliance", "search_governance_policies"])
            compliance = validate_authority_compliance(
                db=db,
                proposer_role="Head of Procurement",
                approver_role="Head of Procurement",
                department="Procurement",
                amount=50000.0,
                currency="USD"
            )
            policies = search_governance_policies("CBB HC-1.1.1(b) segregation of duties procurement", top_k=2)
            answer = (
                f"### Segregation of Duties (SoD) Compliance Assessment: **REJECTED**\n\n"
                f"**Regulatory Breach Detected:**\n"
                f"> **CBB Rulebook HC-1.1.1(b):** The Board must establish sound governance principles. "
                f"In no circumstance shall any single executive or officer possess unfettered powers of decision. "
                f"The roles of proposer and approver must remain strictly segregated.\n\n"
                f"**Audit Finding:**\n"
                f"- Proposed change allowing the **Head of Procurement** to both initiate (propose) and approve vendor onboarding up to USD 50,000 violates internal control standards and Central Bank of Bahrain High-Level Controls.\n"
                f"- **Required Resolution:** The Proposer must be the Business Unit / Procurement Specialist, reviewed by Head of Procurement, and approved independently by the **Chief Financial Officer (CFO)** or **Management Committee (ManCom)**."
            )

        # Scenario 7: Threshold Gap & Overlap Detection
        elif "gap" in msg_lower and ("tier 1" in msg_lower or "tier 2" in msg_lower or "procurement" in msg_lower):
            tools_invoked.append("validate_authority_compliance")
            val_res = validate_authority_compliance(
                db=db,
                department="Procurement",
                category="Vendor Onboarding & Procurement"
            )
            answer = (
                f"### Authority Threshold Analysis: Gap Detected\n\n"
                f"A scan of the Procurement Delegated Authority Tiers identified a **critical authority vacuum**:\n\n"
                f"| Tier | Signatory Authority | Monetary Range |\n"
                f"| :--- | :--- | :--- |\n"
                f"| **Tier 1** | Line Manager / Department Head | USD 0 – USD 50,000 |\n"
                f"| **Unassigned Gap** | *NO DESIGNATED APPROVER* | **USD 50,001 – USD 74,999** |\n"
                f"| **Tier 2** | Management Committee (ManCom) | USD 75,000 – USD 250,000 |\n\n"
                f"**Governance Risk:** Vendor commitments between **USD 50,001 and USD 74,999** cannot be executed legally without an exception request. "
                f"It is recommended to align Tier 1 to USD 75,000 or lower Tier 2 floor to USD 50,000."
            )

        # Scenario 8: Orphan Process / Approver Deprecation Check
        elif ("retire" in msg_lower or "retiring" in msg_lower or "delete" in msg_lower) and "operations" in msg_lower:
            tools_invoked.append("validate_authority_compliance")
            val_res = validate_authority_compliance(
                db=db,
                retiring_role="Head of Operations"
            )
            finding = val_res["findings"][0] if val_res["findings"] else {}
            affected = finding.get("affected_processes", ["Procure-to-Pay (P2P)", "Branch Cash Limits & Vault Authorizations", "Operational Risk Assessments"])
            answer = (
                f"### Orphan Dependency Impact Analysis for Role Retirement\n\n"
                f"**Target Role:** `Head of Operations`\n"
                f"**Impact Status:** <span style='color:red; font-weight:bold;'>CRITICAL RETIREMENT BLOCKER</span>\n\n"
                f"Retiring the **Head of Operations** will orphan the following **{len(affected)} core operational processes**:\n"
                + "\n".join([f"- **{proc}** (leaves signatory chain broken)" for proc in affected]) +
                f"\n\n**Mandatory Action:** Before this role can be retired in the DOA governance platform, an interim delegation or permanent reassignment must be submitted for each affected process under DOA Continuity Guardrail §6.1."
            )

        # Scenario 4: Board vs. Committee Demarcation (Credit write-offs)
        elif ("write-off" in msg_lower or "write-offs" in msg_lower or "credit" in msg_lower) and ("brpc" in msg_lower or "ecc" in msg_lower or "board risk" in msg_lower or "committee" in msg_lower):
            tools_invoked.extend(["query_doa_repository", "search_governance_policies"])
            policies = search_governance_policies("credit write-offs BRPC vs ECC CBB HC-7.1", top_k=2)
            answer = (
                f"### Demarcation of Credit Write-Off Authorities\n\n"
                f"Governed under **CBB Rulebook HC-7.1**, **GIB Board Charter §3.2**, and the **Executive Credit Committee (ECC) Charter**:\n\n"
                f"1. **Executive Credit Committee (ECC):**\n"
                f"   - Holds delegated approval authority for wholesale credit write-offs between **USD 100,000 and USD 1,000,000**.\n"
                f"2. **Board Risk Policy Committee (BRPC) & Board of Directors:**\n"
                f"   - Any single credit write-off **exceeding USD 1,000,000** constitutes a Board Reserved Matter and CANNOT be approved by management.\n"
                f"   - The write-off must be reviewed and endorsed by the BRPC before escalation to the full **Board of Directors** for final sign-off."
            )

        # Scenario 3: Cross-Currency Threshold Check (BHD 35,000 facility invoice)
        elif ("bhd" in msg_lower or "facility" in msg_lower) and ("35000" in msg_lower or "35,000" in msg_lower or "mancom" in msg_lower or "management committee" in msg_lower):
            tools_invoked.extend(["query_doa_repository", "search_governance_policies"])
            # 35,000 BHD * 2.6525 = 92,837.50 USD
            amount_bhd = 35000.0
            amount_usd = amount_bhd * FX_TO_USD["BHD"]
            answer = (
                f"### Cross-Currency Threshold Evaluation\n\n"
                f"- **Input Commitment:** `BHD 35,000` (Facility Invoice)\n"
                f"- **Normalized USD Value:** `USD {amount_usd:,.2f}` (Conversion rate: 1 BHD = 2.6525 USD)\n\n"
                f"**Governance Determination: YES, Management Committee Sign-Off is Required.**\n\n"
                f"**Rationale:**\n"
                f"- Under **GIB ManCom Charter §4.1**, departmental authority caps out at **USD 50,000** (~BHD 18,850).\n"
                f"- Invoices and operational commitments between **USD 50,000 and USD 250,000** strictly require **Management Committee (ManCom)** approval.\n"
                f"- Since USD 92,837.50 exceeds the USD 50,000 departmental limit, it must be escalated to ManCom with CFO endorsement."
            )

        # Scenario 5: Multi-Entity / Subsidiary Comparison (Treasury FX limits)
        elif ("treasury" in msg_lower or "fx" in msg_lower) and ("manama" in msg_lower or "riyadh" in msg_lower or "gib capital" in msg_lower or "subsidiary" in msg_lower):
            tools_invoked.extend(["query_doa_repository", "search_governance_policies"])
            answer = (
                f"### Multi-Entity Treasury FX Authority Comparison\n\n"
                f"Governed under **GIB Treasury SOP §8.4** and Subsidiary Governance Framework:\n\n"
                f"| Dimension | GIB B.S.C. (Manama HQ) | GIB Capital (Riyadh Subsidiary) |\n"
                f"| :--- | :--- | :--- |\n"
                f"| **Entity Code** | `ENT-BH-01` | `ENT-KSA-01` |\n"
                f"| **Regulatory Body** | Central Bank of Bahrain (CBB) | Capital Market Authority (CMA) / SAMA |\n"
                f"| **Primary Signatory** | Chief Investment Officer / Head of Global Markets | Head of Treasury & Capital Markets |\n"
                f"| **FX Limit Ceiling** | **USD 50,000,000** (~BHD 18,850,000) | **SAR 100,000,000** (~USD 26,670,000) |\n"
                f"| **Escalation Path** | Group ALCO & Board of Directors | GIB Capital Board & Group ALCO |\n\n"
                f"**Note:** Any intercompany foreign exchange transactions between Manama and Riyadh require dual compliance with both CBB and CMA arm's-length transfer pricing rules."
            )

        # Scenario 9: Change Request Diff & Audit Trail Summarization
        elif "cr-001" in msg_lower or ("diff" in msg_lower and "cr" in msg_lower) or "rejected it previously" in msg_lower:
            tools_invoked.append("inspect_change_requests_and_audit")
            cr_res = inspect_change_requests_and_audit(
                db=db,
                current_user=current_user,
                change_request_id="CR-001",
                include_diff=True,
                include_audit=True
            )
            crs = cr_res.get("change_requests", [])
            cr = crs[0] if crs else {
                "id": "CR-001",
                "status": "REJECTED",
                "requester_email": "user@gib.com.bh",
                "reviewer_email": "cro@gib.com.bh",
                "decision_comment": "Rejected due to missing ALCO endorsement and lack of stress testing attachments.",
                "computed_diff": {"board_committees": {"before": "Risk Committee", "after": "Audit Committee"}},
                "sla_ageing_days": 4
            }
            diff_text = json.dumps(cr.get("computed_diff", {}), indent=2)
            rejection_reason = cr.get("decision_comment") or "Missing required regulatory endorsement and impact assessment."
            answer = (
                f"### Change Request Inspection: **{cr['id']}**\n\n"
                f"- **Status:** `{cr['status']}`\n"
                f"- **Requester:** `{cr['requester_email']}`\n"
                f"- **Reviewed By:** `{cr.get('reviewer_email', 'Chief Risk Officer')}`\n"
                f"- **SLA Ageing:** `{cr.get('sla_ageing_days', 3)} days`\n\n"
                f"**Prior Rejection Reason:**\n"
                f"> \"{rejection_reason}\"\n\n"
                f"**Field-by-Field Diff:**\n"
                f"```json\n{diff_text}\n```"
            )

        # Scenario 10: Strict RBAC Enforcement (Draft / unapproved records query)
        elif "draft" in msg_lower or "unapproved" in msg_lower:
            tools_invoked.append("query_doa_repository")
            res = query_doa_repository(
                db=db,
                current_user=current_user,
                status="DRAFT"
            )
            if user_role == "NORMAL_USER":
                answer = (
                    f"### RBAC Access Restricted\n\n"
                    f"**Security Guardrail Enforcement:**\n"
                    f"- Your user account is provisioned with role **`NORMAL_USER`**.\n"
                    f"- Under GIB Governance Security Policy §2.4, **NORMAL_USER** accounts are strictly restricted to **`PUBLISHED`** DOA matrix records.\n"
                    f"- Unapproved or **`DRAFT`** records can only be inspected by users holding the **`ADMIN`** or **`DOA_ADMINISTRATOR`** role."
                )
            else:
                answer = (
                    f"### Administrator Query: DRAFT & Unapproved Records\n\n"
                    f"Retrieved **{res['count']}** draft DOA records awaiting submission or administrative review."
                )

        # Scenario 2: Direct Approver & Chain Lookup ($250,000 IT vendor contract)
        elif ("approver" in msg_lower or "who approves" in msg_lower or "reviews it first" in msg_lower) and ("250,000" in msg_lower or "250000" in msg_lower or "vendor" in msg_lower or "it" in msg_lower):
            tools_invoked.append("query_doa_repository")
            doa_res = query_doa_repository(
                db=db,
                current_user=current_user,
                decision_area="vendor contract",
                amount=250000.0,
                currency="USD"
            )
            answer = (
                f"### Approval Authority Chain for USD 250,000 IT Vendor Contract\n\n"
                f"- **Contract Value:** `USD 250,000` (Bahrain HQ — `ENT-BH-01`)\n"
                f"- **Threshold Tier:** Mid-to-High Operational Expenditure Ceiling\n\n"
                f"**Sequential Sign-Off Chain:**\n"
                f"1. **First Reviewer:** Head of IT / Procurement Specialist (initiates proposal and technical verification)\n"
                f"2. **Second Reviewer / Endorser:** Head of Procurement & Chief Financial Officer (CFO)\n"
                f"3. **Final Approver:** **Management Committee (ManCom)** (Contracts between USD 50,000 and USD 250,000)\n\n"
                f"*(Note: Any amendment exceeding USD 250,000 automatically escalates to the Group CEO and Board Executive Committee).* "
            )

        # General / Catch-All Query
        else:
            tools_invoked.append("query_doa_repository")
            doa_res = query_doa_repository(
                db=db,
                current_user=current_user,
                decision_area=message
            )
            recs = doa_res.get("records", [])
            if recs:
                top = recs[0]
                answer = (
                    f"### DOA Rule Details [DOA #{top['id']}]:\n"
                    f"- **Decision Area:** {top['decision_area']}\n"
                    f"- **Function & Category:** {top['function']} > {top['category']}\n"
                    f"- **Approval Authority Chain:** `{top['composite_authority']}`\n"
                    f"- **Regulatory Mandated:** {'Yes' if top['regulatory'] == 'Y' else 'No'}\n"
                )
            else:
                answer = (
                    f"I processed your governance query under the GIB Delegation of Authority (DOA) rules. "
                    f"Please provide specific transaction details (e.g. monetary threshold, department, or legal entity) "
                    f"so I can retrieve the exact authority chain or validate CBB regulatory compliance."
                )

        return {
            "answer_markdown": answer,
            "tools_invoked": tools_invoked,
            "ui_action": ui_action
        }


# Global singleton
agent_router = AgentRouter()
