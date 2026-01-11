# src/rag/knowledge/market_research.py
"""
Market Research Database for storing and retrieving market intelligence data.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import and_, or_

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError
from src.database.core.database import AsyncSession
from src.database.core.models import MarketResearchEntry

logger = get_logger(__name__)


class ResearchCategory(Enum):
    """Categories of market research"""

    COMPETITOR_ANALYSIS = "competitor_analysis"
    MARKET_TRENDS = "market_trends"
    CUSTOMER_INSIGHTS = "customer_insights"
    PRODUCT_COMPARISON = "product_comparison"
    PRICING_ANALYSIS = "pricing_analysis"
    INDUSTRY_REPORTS = "industry_reports"
    SUPPLY_CHAIN = "supply_chain"
    REGULATORY = "regulatory"


class ResearchSource(Enum):
    """Sources of market research data"""

    INTERNAL_ANALYSIS = "internal_analysis"
    THIRD_PARTY_REPORT = "third_party_report"
    CUSTOMER_FEEDBACK = "customer_feedback"
    SALES_DATA = "sales_data"
    MARKET_SURVEY = "market_survey"
    WEB_SCRAPING = "web_scraping"
    SOCIAL_MEDIA = "social_media"
    NEWS = "news"


class MarketResearchDatabase:
    """
    Database for storing and retrieving market research intelligence.
    Supports categorization, tagging, and temporal analysis.
    """

    def __init__(self, session_factory):
        """
        Initialize market research database.

        Args:
            session_factory: AsyncSession factory for database operations
        """
        self.session_factory = session_factory
        self.cache = {}  # Simple in-memory cache
        self.cache_ttl = 300  # 5 minutes

    async def create_entry(
        self,
        title: str,
        content: str,
        category: ResearchCategory,
        source: ResearchSource,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None,
        confidence_score: float = 1.0,
        valid_until: Optional[datetime] = None,
    ) -> MarketResearchEntry:
        """Create a new market research entry"""
        try:
            async with self.session_factory() as session:
                entry = MarketResearchEntry(
                    title=title,
                    content=content,
                    category=category.value,
                    source=source.value,
                    tags=tags or [],
                    metadata=metadata or {},
                    confidence_score=confidence_score,
                    valid_until=valid_until,
                    created_at=datetime.now(timezone.utc),
                    last_updated=datetime.now(timezone.utc),
                )

                session.add(entry)
                await session.commit()
                await session.refresh(entry)

                logger.info(f"Created market research entry: {entry.id}")
                return entry

        except Exception as e:
            logger.error(f"Failed to create market research entry: {e}")
            raise DatabaseError(f"Failed to create market research entry: {e}")

    async def get_entry(self, entry_id: int) -> Optional[MarketResearchEntry]:
        """Get market research entry by ID"""
        cache_key = f"entry_{entry_id}"
        if cache_key in self.cache:
            cached_data = self.cache[cache_key]
            if datetime.now(timezone.utc) < cached_data["expires_at"]:
                return cached_data["entry"]

        try:
            async with self.session_factory() as session:
                entry = await session.get(MarketResearchEntry, entry_id)
                if entry:
                    # Cache the entry
                    self.cache[cache_key] = {
                        "entry": entry,
                        "expires_at": datetime.now(timezone.utc)
                        + timedelta(seconds=self.cache_ttl),
                    }
                return entry
        except Exception as e:
            logger.error(f"Failed to get market research entry {entry_id}: {e}")
            return None

    async def search_entries(
        self,
        query: Optional[str] = None,
        category: Optional[ResearchCategory] = None,
        source: Optional[ResearchSource] = None,
        tags: Optional[List[str]] = None,
        min_confidence: float = 0.0,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[MarketResearchEntry]:
        """Search market research entries with various filters"""
        try:
            async with self.session_factory() as session:
                from sqlalchemy import and_, or_, select
                from sqlalchemy.sql import func

                query_stmt = select(MarketResearchEntry)

                # Apply filters
                filters = []

                if query:
                    # Full-text search on title and content
                    filters.append(
                        or_(
                            MarketResearchEntry.title.ilike(f"%{query}%"),
                            MarketResearchEntry.content.ilike(f"%{query}%"),
                        )
                    )

                if category:
                    filters.append(MarketResearchEntry.category == category.value)

                if source:
                    filters.append(MarketResearchEntry.source == source.value)

                if tags:
                    # Search for entries containing any of the tags
                    tag_filters = []
                    for tag in tags:
                        tag_filters.append(MarketResearchEntry.tags.contains([tag]))
                    filters.append(or_(*tag_filters))

                if min_confidence > 0:
                    filters.append(
                        MarketResearchEntry.confidence_score >= min_confidence
                    )

                if date_from:
                    filters.append(MarketResearchEntry.created_at >= date_from)

                if date_to:
                    filters.append(MarketResearchEntry.created_at <= date_to)

                # Only include valid entries
                filters.append(
                    or_(
                        MarketResearchEntry.valid_until.is_(None),
                        MarketResearchEntry.valid_until > datetime.now(timezone.utc),
                    )
                )

                if filters:
                    query_stmt = query_stmt.where(and_(*filters))

                # Order by relevance/recency
                query_stmt = query_stmt.order_by(
                    MarketResearchEntry.confidence_score.desc(),
                    MarketResearchEntry.created_at.desc(),
                )

                # Apply pagination
                query_stmt = query_stmt.limit(limit).offset(offset)

                result = await session.execute(query_stmt)
                entries = result.scalars().all()

                return entries

        except Exception as e:
            logger.error(f"Failed to search market research entries: {e}")
            return []

    async def update_entry(
        self, entry_id: int, updates: Dict[str, Any]
    ) -> Optional[MarketResearchEntry]:
        """Update a market research entry"""
        try:
            async with self.session_factory() as session:
                entry = await session.get(MarketResearchEntry, entry_id)
                if not entry:
                    return None

                # Apply updates
                for key, value in updates.items():
                    if hasattr(entry, key):
                        setattr(entry, key, value)

                entry.last_updated = datetime.now(timezone.utc)

                await session.commit()
                await session.refresh(entry)

                # Clear cache
                cache_key = f"entry_{entry_id}"
                if cache_key in self.cache:
                    del self.cache[cache_key]

                logger.info(f"Updated market research entry: {entry_id}")
                return entry

        except Exception as e:
            logger.error(f"Failed to update market research entry {entry_id}: {e}")
            return None

    async def delete_entry(self, entry_id: int) -> bool:
        """Delete a market research entry (soft delete)"""
        try:
            async with self.session_factory() as session:
                entry = await session.get(MarketResearchEntry, entry_id)
                if not entry:
                    return False

                # Soft delete
                entry.deleted_at = datetime.now(timezone.utc)
                await session.commit()

                # Clear cache
                cache_key = f"entry_{entry_id}"
                if cache_key in self.cache:
                    del self.cache[cache_key]

                logger.info(f"Deleted market research entry: {entry_id}")
                return True

        except Exception as e:
            logger.error(f"Failed to delete market research entry {entry_id}: {e}")
            return False

    async def get_competitor_analysis(
        self,
        competitor_name: str,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> List[MarketResearchEntry]:
        """Get competitor analysis entries"""
        return await self.search_entries(
            query=competitor_name,
            category=ResearchCategory.COMPETITOR_ANALYSIS,
            date_from=date_from,
            date_to=date_to,
        )

    async def get_market_trends(
        self, trend_keywords: List[str], days_back: int = 30
    ) -> List[MarketResearchEntry]:
        """Get market trend entries"""
        date_from = datetime.now(timezone.utc) - timedelta(days=days_back)

        entries = await self.search_entries(
            category=ResearchCategory.MARKET_TRENDS, date_from=date_from
        )

        # Filter by keywords
        if trend_keywords:
            filtered_entries = []
            for entry in entries:
                content_lower = entry.content.lower()
                if any(keyword.lower() in content_lower for keyword in trend_keywords):
                    filtered_entries.append(entry)
            return filtered_entries

        return entries

    async def get_product_comparison(
        self, product_name: str, competitor_products: Optional[List[str]] = None
    ) -> List[MarketResearchEntry]:
        """Get product comparison entries"""
        entries = await self.search_entries(
            query=product_name, category=ResearchCategory.PRODUCT_COMPARISON
        )

        if competitor_products:
            # Filter for entries mentioning competitor products
            filtered_entries = []
            for entry in entries:
                content_lower = entry.content.lower()
                if any(
                    product.lower() in content_lower for product in competitor_products
                ):
                    filtered_entries.append(entry)
            return filtered_entries

        return entries

    async def get_pricing_intelligence(
        self, product_type: str, region: Optional[str] = None
    ) -> List[MarketResearchEntry]:
        """Get pricing intelligence entries"""
        entries = await self.search_entries(
            query=product_type, category=ResearchCategory.PRICING_ANALYSIS
        )

        if region:
            # Filter by region in metadata
            filtered_entries = []
            for entry in entries:
                if entry.metadata.get("region") == region:
                    filtered_entries.append(entry)
            return filtered_entries

        return entries

    async def bulk_import_entries(self, entries_data: List[Dict[str, Any]]) -> int:
        """Bulk import market research entries"""
        imported_count = 0

        async with self.session_factory() as session:
            for entry_data in entries_data:
                try:
                    entry = MarketResearchEntry(**entry_data)
                    session.add(entry)
                    imported_count += 1

                    # Batch commit every 100 entries
                    if imported_count % 100 == 0:
                        await session.commit()

                except Exception as e:
                    logger.error(f"Failed to import entry: {e}")
                    await session.rollback()
                    continue

            # Commit any remaining entries
            await session.commit()

        logger.info(f"Bulk imported {imported_count} market research entries")
        return imported_count

    async def get_statistics(self) -> Dict[str, Any]:
        """Get database statistics"""
        try:
            async with self.session_factory() as session:
                from sqlalchemy import and_, func, select

                # Total entries
                total_stmt = select(func.count(MarketResearchEntry.id))
                total_result = await session.execute(total_stmt)
                total = total_result.scalar() or 0

                # Active entries (not deleted, still valid)
                active_stmt = select(func.count(MarketResearchEntry.id)).where(
                    and_(
                        MarketResearchEntry.deleted_at.is_(None),
                        or_(
                            MarketResearchEntry.valid_until.is_(None),
                            MarketResearchEntry.valid_until
                            > datetime.now(timezone.utc),
                        ),
                    )
                )
                active_result = await session.execute(active_stmt)
                active = active_result.scalar() or 0

                # Entries by category
                category_stmt = select(
                    MarketResearchEntry.category, func.count(MarketResearchEntry.id)
                ).group_by(MarketResearchEntry.category)
                category_result = await session.execute(category_stmt)
                by_category = dict(category_result.all())

                # Entries by source
                source_stmt = select(
                    MarketResearchEntry.source, func.count(MarketResearchEntry.id)
                ).group_by(MarketResearchEntry.source)
                source_result = await session.execute(source_stmt)
                by_source = dict(source_result.all())

                # Average confidence score
                confidence_stmt = select(func.avg(MarketResearchEntry.confidence_score))
                confidence_result = await session.execute(confidence_stmt)
                avg_confidence = confidence_result.scalar() or 0

                return {
                    "total_entries": total,
                    "active_entries": active,
                    "entries_by_category": by_category,
                    "entries_by_source": by_source,
                    "average_confidence": float(avg_confidence),
                    "cache_size": len(self.cache),
                    "cache_ttl": self.cache_ttl,
                }

        except Exception as e:
            logger.error(f"Failed to get statistics: {e}")
            return {}

    async def cleanup_expired_entries(self) -> int:
        """Clean up expired market research entries"""
        try:
            async with self.session_factory() as session:
                from sqlalchemy import update

                update_stmt = (
                    update(MarketResearchEntry)
                    .where(
                        and_(
                            MarketResearchEntry.valid_until.is_not(None),
                            MarketResearchEntry.valid_until
                            <= datetime.now(timezone.utc),
                            MarketResearchEntry.deleted_at.is_(None),
                        )
                    )
                    .values(deleted_at=datetime.now(timezone.utc))
                )

                result = await session.execute(update_stmt)
                await session.commit()

                expired_count = result.rowcount

                if expired_count > 0:
                    logger.info(
                        f"Cleaned up {expired_count} expired market research entries"
                    )
                    # Clear cache as entries have been updated
                    self.cache.clear()

                return expired_count

        except Exception as e:
            logger.error(f"Failed to cleanup expired entries: {e}")
            return 0

    async def export_to_json(
        self, filepath: str, include_deleted: bool = False
    ) -> bool:
        """Export market research entries to JSON file"""
        try:
            async with self.session_factory() as session:
                from sqlalchemy import select

                query = select(MarketResearchEntry)
                if not include_deleted:
                    query = query.where(MarketResearchEntry.deleted_at.is_(None))

                result = await session.execute(query)
                entries = result.scalars().all()

                # Convert to dict
                entries_data = []
                for entry in entries:
                    entry_dict = {
                        "id": entry.id,
                        "title": entry.title,
                        "content": entry.content,
                        "category": entry.category,
                        "source": entry.source,
                        "tags": entry.tags,
                        "metadata": entry.metadata,
                        "confidence_score": entry.confidence_score,
                        "valid_until": entry.valid_until.isoformat()
                        if entry.valid_until
                        else None,
                        "created_at": entry.created_at.isoformat(),
                        "last_updated": entry.last_updated.isoformat(),
                        "deleted_at": entry.deleted_at.isoformat()
                        if entry.deleted_at
                        else None,
                    }
                    entries_data.append(entry_dict)

                # Write to file
                with open(filepath, "w") as f:
                    json.dump(entries_data, f, indent=2, default=str)

                logger.info(f"Exported {len(entries_data)} entries to {filepath}")
                return True

        except Exception as e:
            logger.error(f"Failed to export to JSON: {e}")
            return False

    async def generate_insights_report(
        self, timeframe_days: int = 30
    ) -> Dict[str, Any]:
        """Generate insights report from recent market research"""
        date_from = datetime.now(timezone.utc) - timedelta(days=timeframe_days)

        entries = await self.search_entries(date_from=date_from, min_confidence=0.7)

        if not entries:
            return {"message": "No recent market research data found"}

        # Analyze entries
        total_entries = len(entries)
        categories = {}
        sources = {}
        common_tags = {}

        for entry in entries:
            # Count categories
            categories[entry.category] = categories.get(entry.category, 0) + 1

            # Count sources
            sources[entry.source] = sources.get(entry.source, 0) + 1

            # Count tags
            for tag in entry.tags:
                common_tags[tag] = common_tags.get(tag, 0) + 1

        # Find most frequent category and source
        most_common_category = (
            max(categories.items(), key=lambda x: x[1])[0] if categories else None
        )
        most_common_source = (
            max(sources.items(), key=lambda x: x[1])[0] if sources else None
        )
        top_tags = sorted(common_tags.items(), key=lambda x: x[1], reverse=True)[:10]

        # Calculate average confidence
        avg_confidence = (
            sum(entry.confidence_score for entry in entries) / total_entries
        )

        return {
            "timeframe_days": timeframe_days,
            "total_entries": total_entries,
            "average_confidence": round(avg_confidence, 2),
            "most_common_category": most_common_category,
            "most_common_source": most_common_source,
            "categories": categories,
            "sources": sources,
            "top_tags": top_tags,
            "sample_entries": [
                {
                    "id": entry.id,
                    "title": entry.title,
                    "category": entry.category,
                    "confidence": entry.confidence_score,
                }
                for entry in entries[:5]  # Include first 5 entries as sample
            ],
        }
