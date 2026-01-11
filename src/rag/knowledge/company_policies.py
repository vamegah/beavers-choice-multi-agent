# src/rag/knowledge/company_policies.py
import asyncio
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.config import settings
from src.core.exceptions import KnowledgeError
from src.rag.retrievers.hybrid_retriever import HybridRetriever


class CompanyPoliciesKnowledgeBase(KnowledgeError):
    """Manages company policies and compliance documents"""

    def __init__(self):
        self.retriever = HybridRetriever(collection_name="policies")
        self.initialized = False

    async def initialize(self):
        """Initialize the policies knowledge base"""
        if not self.initialized:
            await self.retriever.initialize()

            # Load policy data
            await self._load_policy_data()

            self.initialized = True

    async def _load_policy_data(self):
        """Load policy data from knowledge base directory"""
        policies_dir = Path(settings.KNOWLEDGE_BASE_PATH) / "policies"

        if not policies_dir.exists():
            print(f"Policies directory not found: {policies_dir}")
            return

        documents = []

        # Load sales policies
        sales_policies_dir = policies_dir / "sales_policies"
        if sales_policies_dir.exists():
            for policy_file in sales_policies_dir.glob("*.yaml"):
                try:
                    with open(policy_file, "r") as f:
                        policy_data = yaml.safe_load(f)

                    document = {
                        "id": f"sales_policy_{policy_file.stem}",
                        "content": self._format_policy_content(policy_data),
                        "metadata": {
                            "type": "sales_policy",
                            "policy_id": policy_data.get("id"),
                            "category": policy_data.get("category"),
                            "effective_date": policy_data.get("effective_date"),
                            "version": policy_data.get("version"),
                        },
                        "source": "sales_policies",
                    }
                    documents.append(document)
                except Exception as e:
                    print(f"Failed to load {policy_file}: {e}")

        # Load return policies
        return_policies_dir = policies_dir / "return_policies"
        if return_policies_dir.exists():
            for policy_file in return_policies_dir.glob("*.json"):
                try:
                    with open(policy_file, "r") as f:
                        policy_data = json.load(f)

                    document = {
                        "id": f"return_policy_{policy_file.stem}",
                        "content": self._format_return_policy_content(policy_data),
                        "metadata": {
                            "type": "return_policy",
                            "policy_id": policy_data.get("policy_id"),
                            "category": policy_data.get("category"),
                            "valid_from": policy_data.get("valid_from"),
                            "valid_to": policy_data.get("valid_to"),
                        },
                        "source": "return_policies",
                    }
                    documents.append(document)
                except Exception as e:
                    print(f"Failed to load {policy_file}: {e}")

        # Load compliance documents
        compliance_dir = policies_dir / "compliance"
        if compliance_dir.exists():
            for compliance_file in compliance_dir.glob("*.txt"):
                try:
                    with open(compliance_file, "r") as f:
                        content = f.read()

                    document = {
                        "id": f"compliance_{compliance_file.stem}",
                        "content": content,
                        "metadata": {
                            "type": "compliance",
                            "regulation": compliance_file.stem,
                            "source": compliance_file.name,
                        },
                        "source": "compliance_documents",
                    }
                    documents.append(document)
                except Exception as e:
                    print(f"Failed to load {compliance_file}: {e}")

        # Add documents to retriever
        if documents:
            await self.retriever.add_documents("policies", documents)
            print(f"Loaded {len(documents)} policy documents")

    def _format_policy_content(self, policy_data: Dict[str, Any]) -> str:
        """Format policy data as text"""
        lines = []

        lines.append(f"Policy: {policy_data.get('title', 'Untitled Policy')}")
        lines.append(f"ID: {policy_data.get('id', 'Unknown')}")
        lines.append(f"Version: {policy_data.get('version', '1.0')}")
        lines.append(f"Effective Date: {policy_data.get('effective_date', 'Unknown')}")

        if "description" in policy_data:
            lines.append(f"Description: {policy_data['description']}")

        if "rules" in policy_data:
            lines.append("Rules:")
            for rule in policy_data["rules"]:
                lines.append(f"  - {rule.get('description')}")
                if "conditions" in rule:
                    for condition in rule["conditions"]:
                        lines.append(f"    * {condition}")

        if "exceptions" in policy_data:
            lines.append("Exceptions:")
            for exception in policy_data["exceptions"]:
                lines.append(f"  - {exception}")

        return "\n".join(lines)

    def _format_return_policy_content(self, policy_data: Dict[str, Any]) -> str:
        """Format return policy as text"""
        lines = []

        lines.append(f"Return Policy: {policy_data.get('name', 'Untitled')}")
        lines.append(f"Policy ID: {policy_data.get('policy_id', 'Unknown')}")
        lines.append(
            f"Valid Period: {policy_data.get('valid_from', 'Unknown')} to {policy_data.get('valid_to', 'Unknown')}"
        )

        if "return_period" in policy_data:
            lines.append(f"Return Period: {policy_data['return_period']} days")

        if "conditions" in policy_data:
            lines.append("Conditions:")
            for condition in policy_data["conditions"]:
                lines.append(f"  - {condition}")

        if "restrictions" in policy_data:
            lines.append("Restrictions:")
            for restriction in policy_data["restrictions"]:
                lines.append(f"  - {restriction}")

        if "refund_process" in policy_data:
            lines.append("Refund Process:")
            for step in policy_data["refund_process"]:
                lines.append(f"  - {step}")

        return "\n".join(lines)

    async def query_policies(
        self, query: str, policy_type: Optional[str] = None, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Query company policies"""
        try:
            if not self.initialized:
                await self.initialize()

            filters = {}
            if policy_type:
                filters["type"] = policy_type

            return await self.retriever.hybrid_retrieve(
                query, "policies", top_k, filters=filters
            )

        except Exception as e:
            raise KnowledgeError(f"Policy query failed: {e}")

    async def check_compliance(
        self, scenario: str, policy_types: List[str] = None
    ) -> Dict[str, Any]:
        """Check if a scenario is compliant with policies"""
        try:
            if not self.initialized:
                await self.initialize()

            # Search for relevant policies
            relevant_policies = await self.query_policies(scenario, top_k=10)

            # Filter by policy types if specified
            if policy_types:
                relevant_policies = [
                    p
                    for p in relevant_policies
                    if p.get("metadata", {}).get("type") in policy_types
                ]

            # Analyze compliance
            compliance_result = {
                "scenario": scenario,
                "relevant_policies_found": len(relevant_policies),
                "compliance_status": "unknown",
                "relevant_policies": [],
                "potential_issues": [],
            }

            for policy in relevant_policies:
                policy_info = {
                    "policy_id": policy.get("metadata", {}).get("policy_id"),
                    "type": policy.get("metadata", {}).get("type"),
                    "score": policy.get("score", 0),
                    "excerpt": policy.get("text", "")[:200] + "...",
                }
                compliance_result["relevant_policies"].append(policy_info)

            # Determine compliance status
            if not relevant_policies:
                compliance_result["compliance_status"] = "no_relevant_policies_found"
            elif all(p.get("score", 0) < 0.5 for p in relevant_policies):
                compliance_result["compliance_status"] = "likely_compliant"
            else:
                compliance_result["compliance_status"] = "requires_review"
                compliance_result["potential_issues"] = [
                    f"Policy {p.get('metadata', {}).get('policy_id')} may be relevant (score: {p.get('score', 0):.2f})"
                    for p in relevant_policies
                    if p.get("score", 0) >= 0.5
                ]

            return compliance_result

        except Exception as e:
            raise KnowledgeError(f"Compliance check failed: {e}")

    async def get_policy_categories(self) -> Dict[str, List[str]]:
        """Get all policy categories and types"""
        all_docs = await self.retriever.retrieve("", "policies", top_k=1000)

        categories = {}
        for doc in all_docs:
            doc_type = doc.get("metadata", {}).get("type")
            category = doc.get("metadata", {}).get("category")

            if doc_type and category:
                if doc_type not in categories:
                    categories[doc_type] = set()
                categories[doc_type].add(category)

        # Convert sets to lists
        return {doc_type: sorted(list(categories[doc_type])) for doc_type in categories}

    async def get_policy_by_number(self, policy_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific policy by its ID"""
        try:
            if not self.initialized:
                await self.initialize()

            results = await self.retriever.retrieve(policy_id, "policies", top_k=100)

            for result in results:
                if result.get("metadata", {}).get("policy_id") == policy_id:
                    return result

            return None

        except Exception as e:
            raise KnowledgeError(f"Failed to get policy {policy_id}: {e}")

    async def get_policy_versions(self, policy_id: str) -> List[Dict[str, Any]]:
        """Get all versions of a policy"""
        try:
            if not self.initialized:
                await self.initialize()

            results = await self.retriever.retrieve(policy_id, "policies", top_k=100)

            versions = [
                r
                for r in results
                if r.get("metadata", {}).get("policy_id") == policy_id
            ]

            # Sort by version
            versions.sort(
                key=lambda x: x.get("metadata", {}).get("version", "0"), reverse=True
            )

            return versions

        except Exception as e:
            raise KnowledgeError(f"Failed to get policy versions for {policy_id}: {e}")

    async def get_all_policies(
        self, policy_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get all policies, optionally filtered by type"""
        try:
            if not self.initialized:
                await self.initialize()

            filters = {}
            if policy_type:
                filters["type"] = policy_type

            results = await self.retriever.retrieve(
                "", "policies", top_k=1000, filters=filters
            )

            return results

        except Exception as e:
            raise KnowledgeError(f"Failed to get all policies: {e}")

    async def get_policies_by_category(
        self, category: str, policy_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get policies by category"""
        try:
            if not self.initialized:
                await self.initialize()

            filters = {"category": category}
            if policy_type:
                filters["type"] = policy_type

            results = await self.retriever.retrieve(
                category, "policies", top_k=100, filters=filters
            )

            return results

        except Exception as e:
            raise KnowledgeError(f"Failed to get policies by category {category}: {e}")

    async def search_policies(
        self,
        query: str,
        policy_type: Optional[str] = None,
        category: Optional[str] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Search policies with advanced filtering"""
        try:
            if not self.initialized:
                await self.initialize()

            filters = {}
            if policy_type:
                filters["type"] = policy_type
            if category:
                filters["category"] = category

            results = await self.retriever.hybrid_retrieve(
                query, "policies", top_k, filters=filters
            )

            return results

        except Exception as e:
            raise KnowledgeError(f"Policy search failed: {e}")

    async def close(self):
        """Cleanup resources"""
        await self.retriever.close()
        self.initialized = False
        print("Company policies knowledge base closed")
