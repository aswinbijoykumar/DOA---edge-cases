"""
vector_store.py
Lightweight Hybrid Semantic / Vector Policy Search Engine for CBB Rulebook HC Module,
Board Charters, and GIB Governance SOPs.
Supports OpenAI text-embedding-3-small when configured, with deterministic
fallback BM25 / TF-IDF keyword cosine ranking.
"""

import math
import re
import uuid
import logging
from typing import List, Dict, Any, Optional
import os
from app.core.config import settings

logger = logging.getLogger(__name__)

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
    """
    Hybrid Semantic Vector Store powered by Qdrant + FastEmbed (with automatic
    in-memory TF-IDF/BM25 fallback when Qdrant is disabled or offline).
    """

    def __init__(self):
        self.chunks = GOVERNANCE_POLICY_CHUNKS
        self._build_index()
        self._qdrant_client = None
        self._embedder = None
        self._qdrant_ready = False
        self._qdrant_failed = False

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

    def _format_embed_text(self, text: str, is_query: bool) -> str:
        model_name = (getattr(settings, "EMBEDDING_MODEL", "") or "").lower()
        if "e5" in model_name:
            prefix = "query: " if is_query else "passage: "
            return f"{prefix}{text}"
        return text

    @staticmethod
    def _point_id(source_type: str, source_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{source_type}:{source_id}"))

    def _ensure_qdrant_ready(self) -> bool:
        if self._qdrant_ready:
            return True
        if self._qdrant_failed or not getattr(settings, "QDRANT_ENABLED", True):
            return False

        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, VectorParams, PointStruct
            from fastembed import TextEmbedding

            qdrant_url = (getattr(settings, "QDRANT_URL", "") or "").strip()
            if qdrant_url:
                self._qdrant_client = QdrantClient(url=qdrant_url)
            else:
                raw_path = getattr(settings, "QDRANT_PATH", "./qdrant_db") or "./qdrant_db"
                if not os.path.isabs(raw_path):
                    backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                    raw_path = os.path.join(backend_dir, raw_path)
                self._qdrant_client = QdrantClient(path=raw_path)

            model_name = getattr(settings, "EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
            self._embedder = TextEmbedding(model_name=model_name)

            collection = getattr(settings, "QDRANT_COLLECTION", "doa_governance_kb")
            if not self._qdrant_client.collection_exists(collection):
                sample_vec = next(self._embedder.embed([self._format_embed_text("DOA governance", is_query=False)]))
                self._qdrant_client.create_collection(
                    collection_name=collection,
                    vectors_config=VectorParams(size=len(sample_vec), distance=Distance.COSINE),
                )

            # Seed curated policy chunks if not yet indexed
            count_res = self._qdrant_client.count(collection_name=collection, exact=True)
            if count_res.count == 0 and self.chunks:
                texts = [
                    self._format_embed_text(
                        f"{c['title']} ({c['reference']}): {c['content']} Keywords: {', '.join(c.get('keywords', []))}",
                        is_query=False,
                    )
                    for c in self.chunks
                ]
                vectors = list(self._embedder.embed(texts))
                points = [
                    PointStruct(
                        id=self._point_id("policy_chunk", c["id"]),
                        vector=vec.tolist() if hasattr(vec, "tolist") else list(vec),
                        payload={
                            "source_type": "policy_chunk",
                            "source_id": c["id"],
                            "status": "PUBLISHED",
                            "id": c["id"],
                            "module": c["module"],
                            "reference": c["reference"],
                            "title": c["title"],
                            "keywords": c.get("keywords", []),
                            "content": c["content"],
                        },
                    )
                    for c, vec in zip(self.chunks, vectors)
                ]
                self._qdrant_client.upsert(collection_name=collection, points=points)

            self._qdrant_ready = True
            return True
        except Exception as e:
            logger.warning(f"Qdrant initialization skipped; using TF-IDF fallback: {e}")
            self._qdrant_failed = True
            return False

    def _search_tfidf(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        """Deterministic in-memory TF-IDF/BM25 fallback."""
        q_tokens = _tokenize(query)
        if not q_tokens:
            return self.chunks[:top_k]

        scores = []
        for i, chunk in enumerate(self.chunks):
            doc_toks = self.doc_tokens[i]
            score = 0.0
            for term in q_tokens:
                if term in chunk.get("keywords", []):
                    score += 4.0 * self.idf.get(term, 1.0)
                if term in chunk["reference"].lower():
                    score += 5.0
                if term in chunk["title"].lower():
                    score += 3.0
                tf = doc_toks.count(term)
                if tf > 0:
                    score += (tf / (tf + 1.5)) * self.idf.get(term, 1.0)
            scores.append((score, chunk))

        scores.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, chunk in scores[:top_k]:
            res = dict(chunk)
            res["relevance_score"] = round(float(score), 4)
            results.append(res)
        return results

    def search(self, query: str, top_k: int = 4, source_type: Optional[str] = "policy_chunk") -> List[Dict[str, Any]]:
        """
        Executes semantic search against Qdrant (filtered by status == 'PUBLISHED'),
        with automatic TF-IDF fallback if Qdrant is disabled or unavailable.
        """
        if not self._ensure_qdrant_ready():
            return self._search_tfidf(query, top_k=top_k)

        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue

            must_conditions = [FieldCondition(key="status", match=MatchValue(value="PUBLISHED"))]
            if source_type:
                must_conditions.append(FieldCondition(key="source_type", match=MatchValue(value=source_type)))

            q_vec = next(self._embedder.embed([self._format_embed_text(query, is_query=True)]))
            collection = getattr(settings, "QDRANT_COLLECTION", "doa_governance_kb")
            hits = self._qdrant_client.query_points(
                collection_name=collection,
                query=q_vec.tolist() if hasattr(q_vec, "tolist") else list(q_vec),
                query_filter=Filter(must=must_conditions),
                limit=max(top_k, 4),
            ).points

            q_tokens = _tokenize(query)
            results = []
            for hit in hits:
                payload = dict(hit.payload or {})
                # Light keyword/reference boost on top of cosine similarity for exact CBB citations
                boost = 0.0
                ref_lower = str(payload.get("reference", "")).lower()
                kw_list = [str(k).lower() for k in payload.get("keywords", [])]
                for term in q_tokens:
                    if term in ref_lower:
                        boost += 0.15
                    if term in kw_list:
                        boost += 0.08
                payload["relevance_score"] = round(float(hit.score) + boost, 4)
                results.append(payload)

            results.sort(key=lambda x: x["relevance_score"], reverse=True)
            return results[:top_k]
        except Exception as e:
            logger.warning(f"Qdrant search error; falling back to TF-IDF: {e}")
            return self._search_tfidf(query, top_k=top_k)

    def upsert_doa_records(self, records: List[Any]) -> int:
        """Upsert PUBLISHED DOARecord rows as atomic chunks into Qdrant."""
        if not records or not self._ensure_qdrant_ready():
            return 0
        try:
            from qdrant_client.models import PointStruct

            published = [r for r in records if getattr(r, "status", None) == "PUBLISHED"]
            if not published:
                return 0

            texts = [
                self._format_embed_text(
                    f"DOA #{r.id} | Function: {r.function or ''} | Category: {r.category or r.business_line or ''} | "
                    f"Decision Area: {r.decision_area or ''} | Authority: {r.composite_authority or ''} | "
                    f"Comments: {r.comments or ''}",
                    is_query=False,
                )
                for r in published
            ]
            vectors = list(self._embedder.embed(texts))
            points = [
                PointStruct(
                    id=self._point_id("doa_rule", str(r.id)),
                    vector=vec.tolist() if hasattr(vec, "tolist") else list(vec),
                    payload={
                        "source_type": "doa_rule",
                        "source_id": str(r.id),
                        "status": "PUBLISHED",
                        "id": str(r.id),
                        "function": r.function or "",
                        "category": r.category or r.business_line or "",
                        "regulatory": getattr(r, "regulatory", "N") or "N",
                        "reference": f"DOA #{r.id}",
                        "title": r.decision_area or "",
                        "keywords": [k for k in (r.function, r.category, r.business_line) if k],
                        "content": r.composite_authority or "",
                    },
                )
                for r, vec in zip(published, vectors)
            ]
            collection = getattr(settings, "QDRANT_COLLECTION", "doa_governance_kb")
            self._qdrant_client.upsert(collection_name=collection, points=points)
            return len(points)
        except Exception as e:
            logger.warning(f"Qdrant DOARecord upsert skipped: {e}")
            return 0

    def delete_doa_record(self, record_id: str) -> None:
        """Remove a retired/archived DOARecord point from Qdrant."""
        if not self._ensure_qdrant_ready():
            return
        try:
            from qdrant_client.models import PointIdsList

            collection = getattr(settings, "QDRANT_COLLECTION", "doa_governance_kb")
            self._qdrant_client.delete(
                collection_name=collection,
                points_selector=PointIdsList(points=[self._point_id("doa_rule", str(record_id))]),
            )
        except Exception as e:
            logger.warning(f"Qdrant DOARecord delete skipped: {e}")

    def sync_doa_records_if_needed(self, db: Any) -> None:
        """Backfill PUBLISHED DOARecord rows into Qdrant once if no doa_rule points exist."""
        if getattr(self, "_doa_synced", False) or not self._ensure_qdrant_ready():
            return
        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            from app.database.models import DOARecord

            collection = getattr(settings, "QDRANT_COLLECTION", "doa_governance_kb")
            doa_filter = Filter(must=[FieldCondition(key="source_type", match=MatchValue(value="doa_rule"))])
            existing = self._qdrant_client.count(collection_name=collection, count_filter=doa_filter, exact=True)
            if existing.count == 0:
                published_rows = db.query(DOARecord).filter(DOARecord.status == "PUBLISHED").all()
                self.upsert_doa_records(published_rows)
            self._doa_synced = True
        except Exception as e:
            logger.warning(f"Qdrant DOARecord backfill skipped: {e}")


# Global singleton instance
vector_store = PolicyVectorStore()
