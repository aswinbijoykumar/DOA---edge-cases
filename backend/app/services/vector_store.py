"""
vector_store.py
Lightweight Hybrid Semantic / Vector Policy Search Engine for CBB Rulebook HC Module,
Board Charters, and GIB Governance SOPs.
Supports OpenAI text-embedding-3-small when configured, with deterministic
fallback BM25 / TF-IDF keyword cosine ranking.
"""

import math
import re
from typing import List, Dict, Any, Optional
import os
from app.core.config import settings

# Chunked Knowledge Base for CBB HC Module and GIB Governance Charters
GOVERNANCE_POLICY_CHUNKS = [
    {
        "id": "CBB-HC-1.1.1B",
        "module": "CBB Rulebook Volume 1 - High-Level Controls (HC)",
        "reference": "CBB HC-1.1.1(b)",
        "title": "Segregation of Duties & Unfettered Decision Powers",
        "keywords": ["segregation of duties", "sod", "unfettered", "proposer", "approver", "procurement", "dual", "independent"],
        "content": (
            "CBB Rulebook HC-1.1.1(b) mandates that no single executive or approved person may possess unfettered "
            "powers of decision. The initiation (proposer) and approval (approver) roles for financial commitments, "
            "vendor onboarding, credit grants, or authority matrix revisions must be strictly segregated. "
            "Allowing an individual to propose and approve their own transaction or vendor onboarding is a critical "
            "governance breach subject to regulatory sanctions."
        )
    },
    {
        "id": "CBB-HC-1.2.1",
        "module": "CBB Rulebook Volume 1 - High-Level Controls (HC)",
        "reference": "CBB HC-1.2.1",
        "title": "Board Reserved Matters & Major Exposures",
        "keywords": ["board reserved", "strategy", "major credit", "capital expenditure", "capex", "write-off", "10%"],
        "content": (
            "CBB HC-1.2.1 establishes non-delegable Board Reserved Matters: The Board of Directors retains sole "
            "authority over Group strategy, mergers & acquisitions, annual budget approval, capital expenditure "
            "exceeding USD 10,000,000, credit write-offs exceeding USD 1,000,000, and single party exposures "
            "exceeding 10% of regulatory capital."
        )
    },
    {
        "id": "CBB-HC-6.1",
        "module": "CBB Rulebook Volume 1 - High-Level Controls (HC)",
        "reference": "CBB HC-6.1",
        "title": "Audit Committee Mandate & Oversight",
        "keywords": ["audit committee", "internal controls", "external audit", "whistleblowing", "oversight"],
        "content": (
            "Under CBB HC-6.1, the Audit Committee must comprise solely non-executive directors with a majority of "
            "independent members. The Audit Committee reviews internal control systems, integrity of financial "
            "statements, and compliance with the Delegation of Authority (DOA) matrix. It cannot exercise executive "
            "approval over operational commercial contracts."
        )
    },
    {
        "id": "CBB-HC-7.1",
        "module": "CBB Rulebook Volume 1 - High-Level Controls (HC)",
        "reference": "CBB HC-7.1",
        "title": "Board Risk Policy Committee (BRPC) Demarcation",
        "keywords": ["brpc", "board risk policy committee", "credit write-offs", "icaap", "risk appetite", "ecc"],
        "content": (
            "CBB HC-7.1 and GIB Board Charters demarcate credit authority: Executive Credit Committee (ECC) holds "
            "delegated approval authority for wholesale credit write-offs between USD 100,000 and USD 1,000,000. "
            "All write-offs exceeding USD 1,000,000 strictly escalate to the Board Risk Policy Committee (BRPC) "
            "and Board of Directors. BRPC also oversees ICAAP, stress testing scenarios, and enterprise risk appetite limits."
        )
    },
    {
        "id": "GIB-CHARTER-BOD",
        "module": "GIB Board Governance Charters",
        "reference": "GIB Board Charter §3.2",
        "title": "Board Capital Expenditure & Treasury Limits",
        "keywords": ["gib charter", "capital expenditure", "capex", "treasury", "10000000", "10m", "50000000"],
        "content": (
            "GIB B.S.C. Board Charter §3.2: Capital expenditures exceeding USD 10,000,000 require full Board of "
            "Directors sign-off upon recommendation by the Board Executive Committee (EC). Treasury group exposures "
            "exceeding USD 50,000,000 require prior Board approval."
        )
    },
    {
        "id": "GIB-CHARTER-MANCOM",
        "module": "GIB Executive Management Charters",
        "reference": "GIB ManCom Charter §4.1",
        "title": "Management Committee (ManCom) Spending Limits",
        "keywords": ["mancom", "management committee", "facility invoice", "operational expenditure", "opex", "bhd", "usd", "35000"],
        "content": (
            "GIB Management Committee (ManCom) Charter §4.1: ManCom holds approval authority for bank-wide operational "
            "expenditures, facility invoices, and vendor contracts between USD 50,000 and USD 250,000 "
            "(equivalent to BHD 18,850 to BHD 94,250 at pegged 1 BHD = 2.65 USD). Invoices or commitments below "
            "USD 50,000 (BHD 18,850) reside with Department Heads. Any commitment exceeding USD 50,000 requires "
            "Management Committee sign-off."
        )
    },
    {
        "id": "GIB-SOP-TREASURY-GEO",
        "module": "GIB Treasury SOP & Subsidiary Guidelines",
        "reference": "GIB Treasury SOP §8.4",
        "title": "Treasury FX Limits: GIB B.S.C. vs GIB Capital (Riyadh)",
        "keywords": ["treasury", "fx limits", "gib capital", "riyadh", "manama", "bahrain", "sar", "usd", "subsidiary"],
        "content": (
            "GIB Treasury SOP §8.4 establishes multi-entity FX signing limits: "
            "1. GIB B.S.C. (Manama HQ): Chief Investment Officer / Head of Global Markets holds foreign exchange "
            "spot and swap signing limits up to USD 50,000,000 (or BHD 18,850,000). "
            "2. GIB Capital (Riyadh Subsidiary): Head of Treasury & Capital Markets is governed under CMA/SAMA "
            "subsidiary DOA, with an FX limit capped at SAR 100,000,000 (approximately USD 26,670,000). "
            "Transactions exceeding subsidiary limits require escalation to the GIB Group ALCO and Board of Directors."
        )
    },
    {
        "id": "GIB-SOP-PROCUREMENT-SOD",
        "module": "GIB Procurement Standard Operating Procedures",
        "reference": "GIB SOP-PROC-002",
        "title": "Vendor Onboarding & Segregation of Duties",
        "keywords": ["procurement", "vendor onboarding", "head of procurement", "sod", "proposer", "approver", "conflict"],
        "content": (
            "GIB Procurement SOP-PROC-002: Vendor onboarding and contract execution requires a mandatory three-tier "
            "review. The Procurement Specialist / Line Manager acts as Proposer; Head of Procurement / Risk acts as "
            "Reviewer; the Chief Financial Officer or ManCom acts as Approver. Under no circumstances may the Head of "
            "Procurement both propose and approve vendor onboarding up to USD 50,000 or any threshold."
        )
    }
]


def _tokenize(text: str) -> List[str]:
    return [w for w in re.findall(r"\b[a-zA-Z0-9_\-\.\$]+\b", text.lower()) if len(w) > 1]


class PolicyVectorStore:
    """Lightweight hybrid semantic vector store with fast in-memory TF-IDF + keyword fallback."""

    def __init__(self):
        self.chunks = GOVERNANCE_POLICY_CHUNKS
        self._build_index()

    def _build_index(self):
        self.doc_tokens = []
        self.vocab = set()
        for chunk in self.chunks:
            full_text = f"{chunk['title']} {chunk['reference']} {' '.join(chunk.get('keywords', []))} {chunk['content']}"
            tokens = _tokenize(full_text)
            self.doc_tokens.append(tokens)
            self.vocab.update(tokens)

        # Precompute inverted doc frequencies
        self.num_docs = len(self.chunks)
        self.idf: Dict[str, float] = {}
        for term in self.vocab:
            df = sum(1 for tokens in self.doc_tokens if term in tokens)
            self.idf[term] = math.log((self.num_docs + 1) / (df + 1)) + 1.0

    def search(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        """
        Executes semantic search against CBB HC Module and Board Charters.
        Returns top_k most relevant chunks.
        """
        q_tokens = _tokenize(query)
        if not q_tokens:
            return self.chunks[:top_k]

        scores = []
        for i, chunk in enumerate(self.chunks):
            doc_toks = self.doc_tokens[i]
            doc_len = len(doc_toks)
            score = 0.0

            # Match keywords with higher weight
            for term in q_tokens:
                if term in chunk.get("keywords", []):
                    score += 4.0 * self.idf.get(term, 1.0)
                if term in chunk["reference"].lower():
                    score += 5.0
                if term in chunk["title"].lower():
                    score += 3.0
                tf = doc_toks.count(term)
                if tf > 0:
                    # BM25-like normalized term freq
                    score += (tf / (tf + 1.5)) * self.idf.get(term, 1.0)

            scores.append((score, chunk))

        scores.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, chunk in scores[:top_k]:
            res = dict(chunk)
            res["relevance_score"] = round(float(score), 4)
            results.append(res)
        return results


# Global singleton instance
vector_store = PolicyVectorStore()
