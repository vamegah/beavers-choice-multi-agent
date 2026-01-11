# src/agents/rag/market_research_agent.py
import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from src.agents.tools.api_tools import MarketDataAPI
from src.core.schemas import Message
from src.rag.knowledge.market_research import MarketResearchDatabase
from src.utils.llm.prompt_templates import AgentRole

from .base_rag_agent import BaseRAGAgent


class MarketResearchAgent(BaseRAGAgent):
    """Specialized RAG agent for market research and competitive analysis"""

    def __init__(
        self,
        market_db: MarketResearchDatabase = None,
        market_api: MarketDataAPI = None,
        enable_realtime_data: bool = True,
        data_refresh_hours: int = 24,
    ):
        super().__init__(
            role=AgentRole.MARKET_RESEARCH,
            name="Market Research Analyst",
            description="Specialized in market trends, competitive analysis, and industry insights",
            capabilities=[
                "market_analysis",
                "competitive_intelligence",
                "trend_forecasting",
                "industry_research",
                "demographic_analysis",
                "pricing_analysis",
                "market_segmentation",
            ],
            collection_name="market_research",
            retriever_type="hybrid",
            embedding_model="text-embedding-3-small",
        )

        self.market_db = market_db or MarketResearchDatabase()
        self.market_api = market_api or MarketDataAPI()
        self.enable_realtime_data = enable_realtime_data
        self.data_refresh_hours = data_refresh_hours

        # Market research specific attributes
        self.industries = ["paper_products", "office_supplies", "packaging", "printing"]
        self.regions = ["north_america", "europe", "asia_pacific", "global"]

        # Data cache with expiration
        self.data_cache: Dict[str, Tuple[Any, datetime]] = {}

        # Competitor tracking
        self.competitors = [
            "International Paper",
            "Georgia-Pacific",
            "WestRock",
            "Domtar",
            "Sappi",
            "UPM",
            "Stora Enso",
        ]

        # Enhanced system prompt
        self.system_prompt = self._market_research_system_prompt()

        # Initialize market research tools
        self._initialize_market_tools()

        # Start background data refresh
        if enable_realtime_data:
            self._start_background_refresh()

    def _market_research_system_prompt(self) -> str:
        """Market research specific system prompt"""
        return f"""{super()._rag_system_prompt()}

You are a Market Research Analyst for Beaver's Choice Paper Company.
Your expertise includes:
1. MARKET TRENDS: Industry trends, growth patterns, market cycles
2. COMPETITIVE ANALYSIS: Competitor strategies, market share, SWOT analysis
3. PRICING INTELLIGENCE: Price trends, competitive pricing, value analysis
4. CONSUMER INSIGHTS: Demographics, preferences, buying patterns
5. INDUSTRY FORECASTING: Growth projections, risk assessment, opportunity identification
6. REGIONAL ANALYSIS: Geographic market variations, regional trends

Data Sources:
- Historical market data
- Competitor reports and filings
- Industry publications
- Government statistics
- Real-time market APIs (when available)

Always provide data-driven insights with clear sourcing.
"""

    def _initialize_market_tools(self):
        """Initialize market research tools"""
        self.add_tool(
            name="analyze_market_trends",
            tool_func=self._analyze_market_trends,
            description="Analyze market trends for specific products, regions, or time periods",
        )

        self.add_tool(
            name="competitive_analysis",
            tool_func=self._competitive_analysis,
            description="Perform competitive analysis including SWOT, market share, and strategy assessment",
        )

        self.add_tool(
            name="market_forecasting",
            tool_func=self._market_forecasting,
            description="Generate market forecasts based on historical data and trends",
        )

        self.add_tool(
            name="pricing_analysis",
            tool_func=self._pricing_analysis,
            description="Analyze pricing trends and competitive pricing strategies",
        )

        self.add_tool(
            name="customer_segmentation",
            tool_func=self._customer_segmentation,
            description="Analyze customer segments and demographic trends",
        )

        self.add_tool(
            name="industry_report",
            tool_func=self._generate_industry_report,
            description="Generate comprehensive industry analysis reports",
        )

        self.add_tool(
            name="market_opportunity_assessment",
            tool_func=self._market_opportunity_assessment,
            description="Assess market opportunities and entry strategies",
        )

    def _start_background_refresh(self):
        """Start background data refresh task"""

        async def refresh_task():
            while True:
                try:
                    await self._refresh_market_data()
                    await asyncio.sleep(
                        self.data_refresh_hours * 3600
                    )  # Hours to seconds
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Background data refresh failed: {e}")
                    await asyncio.sleep(3600)  # Wait an hour on error

        self.refresh_task = asyncio.create_task(refresh_task())

    async def _refresh_market_data(self):
        """Refresh market data from external sources"""
        try:
            logger.info("Refreshing market data...")

            # Refresh competitor data
            for competitor in self.competitors:
                data = await self.market_api.get_competitor_data(competitor)
                if data:
                    cache_key = f"competitor_{competitor}"
                    self.data_cache[cache_key] = (data, datetime.now())

            # Refresh market trends
            trends = await self.market_api.get_market_trends()
            if trends:
                cache_key = "market_trends"
                self.data_cache[cache_key] = (trends, datetime.now())

            # Refresh pricing data
            pricing = await self.market_api.get_pricing_data()
            if pricing:
                cache_key = "pricing_data"
                self.data_cache[cache_key] = (pricing, datetime.now())

            logger.info("Market data refresh completed")

        except Exception as e:
            logger.error(f"Failed to refresh market data: {e}")

    async def _analyze_market_trends(
        self,
        product_category: str = None,
        region: str = None,
        timeframe: str = "1y",
        metrics: List[str] = None,
    ) -> Dict[str, Any]:
        """Analyze market trends"""
        try:
            # Validate inputs
            if product_category and product_category not in self.industries:
                product_category = "paper_products"

            if region and region not in self.regions:
                region = "global"

            # Build query
            query_parts = []
            if product_category:
                query_parts.append(product_category)
            if region and region != "global":
                query_parts.append(region)
            query_parts.append("market trends")

            query = " ".join(query_parts)

            # Check cache
            cache_key = f"trends_{product_category}_{region}_{timeframe}"
            cached_data = self._get_cached_data(cache_key)

            if cached_data and self.enable_realtime_data:
                return cached_data

            # Retrieve from knowledge base
            results = await self.retrieve_information(query, top_k=10)

            # Get real-time data if enabled
            realtime_data = None
            if self.enable_realtime_data and self.market_api:
                realtime_data = await self.market_api.get_market_trends(
                    category=product_category, region=region, timeframe=timeframe
                )

            # Analyze trends
            trend_analysis = await self._analyze_trend_data(results, realtime_data)

            # Calculate metrics
            if metrics:
                calculated_metrics = await self._calculate_market_metrics(
                    trend_analysis, metrics
                )
                trend_analysis["metrics"] = calculated_metrics

            # Cache results
            if self.enable_realtime_data:
                self._cache_data(cache_key, trend_analysis)

            return trend_analysis

        except Exception as e:
            logger.error(f"Failed to analyze market trends: {e}")
            return {
                "error": f"Market trend analysis failed: {str(e)}",
                "product_category": product_category,
                "region": region,
                "timeframe": timeframe,
            }

    async def _analyze_trend_data(
        self,
        historical_results: List[Dict[str, Any]],
        realtime_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Analyze trend data from multiple sources"""
        # Extract trends from historical results
        historical_trends = []
        for result in historical_results:
            content = result.get("content", "")
            # Simple trend extraction (in production, use more sophisticated NLP)
            if any(
                word in content.lower()
                for word in ["growth", "increasing", "rising", "expanding"]
            ):
                trend_type = "growth"
            elif any(
                word in content.lower()
                for word in ["decline", "decreasing", "falling", "contracting"]
            ):
                trend_type = "decline"
            elif any(
                word in content.lower() for word in ["stable", "steady", "consistent"]
            ):
                trend_type = "stable"
            else:
                trend_type = "unknown"

            historical_trends.append(
                {
                    "content": content[:500],
                    "trend": trend_type,
                    "source": result.get("source", "historical"),
                    "confidence": result.get("score", 0),
                }
            )

        # Combine with real-time data
        combined_analysis = {
            "historical_trends": historical_trends,
            "realtime_data_available": realtime_data is not None,
            "overall_trend": await self._determine_overall_trend(
                historical_trends, realtime_data
            ),
            "key_insights": await self._extract_key_insights(
                historical_trends, realtime_data
            ),
            "sources_analyzed": len(historical_trends),
        }

        if realtime_data:
            combined_analysis["realtime_data"] = realtime_data

        return combined_analysis

    async def _determine_overall_trend(
        self,
        historical_trends: List[Dict[str, Any]],
        realtime_data: Optional[Dict[str, Any]],
    ) -> str:
        """Determine overall market trend"""
        # Count trend types
        trend_counts = {"growth": 0, "decline": 0, "stable": 0, "unknown": 0}

        for trend in historical_trends:
            trend_type = trend.get("trend", "unknown")
            confidence = trend.get("confidence", 0)

            if trend_type in trend_counts:
                trend_counts[trend_type] += confidence  # Weight by confidence

        # Consider real-time data
        if realtime_data:
            realtime_trend = realtime_data.get("trend", "unknown")
            if realtime_trend in trend_counts:
                trend_counts[realtime_trend] += 0.5  # Additional weight for real-time

        # Determine overall trend
        if trend_counts["growth"] > max(
            trend_counts["decline"], trend_counts["stable"]
        ):
            return "growth"
        elif trend_counts["decline"] > max(
            trend_counts["growth"], trend_counts["stable"]
        ):
            return "decline"
        elif trend_counts["stable"] > max(
            trend_counts["growth"], trend_counts["decline"]
        ):
            return "stable"
        else:
            return "mixed"

    async def _extract_key_insights(
        self,
        historical_trends: List[Dict[str, Any]],
        realtime_data: Optional[Dict[str, Any]],
    ) -> List[str]:
        """Extract key insights from trend data"""
        insights = []

        # Analyze historical trends for patterns
        high_confidence_trends = [
            t for t in historical_trends if t.get("confidence", 0) > 0.7
        ]

        if high_confidence_trends:
            growth_trends = [
                t for t in high_confidence_trends if t["trend"] == "growth"
            ]
            decline_trends = [
                t for t in high_confidence_trends if t["trend"] == "decline"
            ]

            if len(growth_trends) >= 3:
                insights.append(
                    "Strong growth signals detected across multiple sources"
                )
            if len(decline_trends) >= 3:
                insights.append("Multiple sources indicate market decline")

        # Add real-time insights
        if realtime_data:
            realtime_insight = realtime_data.get("insight")
            if realtime_insight:
                insights.append(f"Real-time data: {realtime_insight}")

        return insights[:5]  # Limit to top 5 insights

    async def _calculate_market_metrics(
        self, trend_analysis: Dict[str, Any], metrics: List[str]
    ) -> Dict[str, Any]:
        """Calculate market metrics"""
        calculated_metrics = {}

        for metric in metrics:
            if metric == "market_growth_rate":
                # Estimate growth rate based on trends
                if trend_analysis["overall_trend"] == "growth":
                    calculated_metrics[metric] = "2-5% annually (estimated)"
                elif trend_analysis["overall_trend"] == "decline":
                    calculated_metrics[metric] = "-1 to -3% annually (estimated)"
                else:
                    calculated_metrics[metric] = "0-2% annually (estimated)"

            elif metric == "market_size":
                calculated_metrics[metric] = "$150-200 billion (global paper products)"

            elif metric == "competitive_intensity":
                # Based on number of competitors and trend data
                intensity = "moderate"
                if (
                    len(
                        [
                            t
                            for t in trend_analysis.get("historical_trends", [])
                            if t["trend"] == "growth"
                        ]
                    )
                    > 5
                ):
                    intensity = "high"
                calculated_metrics[metric] = intensity

            elif metric == "innovation_rate":
                # Estimate innovation based on content analysis
                innovation_keywords = [
                    "innovation",
                    "new product",
                    "technology",
                    "development",
                ]
                innovation_count = sum(
                    1
                    for trend in trend_analysis.get("historical_trends", [])
                    if any(
                        keyword in trend.get("content", "").lower()
                        for keyword in innovation_keywords
                    )
                )

                if innovation_count >= 3:
                    calculated_metrics[metric] = "high"
                elif innovation_count >= 1:
                    calculated_metrics[metric] = "moderate"
                else:
                    calculated_metrics[metric] = "low"

        return calculated_metrics

    async def _competitive_analysis(
        self,
        competitors: List[str] = None,
        analysis_type: str = "swot",
        timeframe: str = "1y",
    ) -> Dict[str, Any]:
        """Perform competitive analysis"""
        try:
            competitors = competitors or self.competitors[:3]  # Default to top 3

            analysis_results = {}

            for competitor in competitors:
                # Retrieve competitor information
                query = f"{competitor} paper company strategy financial performance"
                results = await self.retrieve_information(query, top_k=8)

                # Get real-time data if available
                realtime_data = None
                if self.enable_realtime_data and self.market_api:
                    realtime_data = await self.market_api.get_competitor_data(
                        competitor
                    )

                # Perform specific analysis
                if analysis_type == "swot":
                    competitor_analysis = await self._perform_swot_analysis(
                        competitor, results, realtime_data
                    )
                elif analysis_type == "market_share":
                    competitor_analysis = await self._analyze_market_share(
                        competitor, results, realtime_data
                    )
                else:
                    competitor_analysis = await self._general_competitor_analysis(
                        competitor, results, realtime_data
                    )

                analysis_results[competitor] = competitor_analysis

            # Comparative analysis
            comparative_analysis = await self._compare_competitors(analysis_results)

            return {
                "competitors_analyzed": competitors,
                "analysis_type": analysis_type,
                "timeframe": timeframe,
                "individual_analyses": analysis_results,
                "comparative_analysis": comparative_analysis,
                "recommendations": await self._generate_competitive_recommendations(
                    analysis_results
                ),
            }

        except Exception as e:
            logger.error(f"Failed competitive analysis: {e}")
            return {
                "error": f"Competitive analysis failed: {str(e)}",
                "competitors": competitors,
            }

    async def _perform_swot_analysis(
        self,
        competitor: str,
        results: List[Dict[str, Any]],
        realtime_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Perform SWOT analysis for a competitor"""
        swot = {"strengths": [], "weaknesses": [], "opportunities": [], "threats": []}

        # Extract SWOT elements from results
        for result in results:
            content = result.get("content", "").lower()

            # Simple keyword-based extraction
            strength_indicators = [
                "strong",
                "leading",
                "expertise",
                "advantage",
                "dominant",
            ]
            weakness_indicators = ["weak", "challenge", "issue", "problem", "declining"]
            opportunity_indicators = [
                "opportunity",
                "growth",
                "potential",
                "emerging",
                "trend",
            ]
            threat_indicators = [
                "threat",
                "competition",
                "risk",
                "regulation",
                "disruption",
            ]

            # Extract sentences containing indicators
            sentences = content.split(".")
            for sentence in sentences:
                if any(indicator in sentence for indicator in strength_indicators):
                    swot["strengths"].append(sentence.strip())
                elif any(indicator in sentence for indicator in weakness_indicators):
                    swot["weaknesses"].append(sentence.strip())
                elif any(indicator in sentence for indicator in opportunity_indicators):
                    swot["opportunities"].append(sentence.strip())
                elif any(indicator in sentence for indicator in threat_indicators):
                    swot["threats"].append(sentence.strip())

        # Add real-time data insights
        if realtime_data:
            realtime_insights = realtime_data.get("insights", [])
            for insight in realtime_insights:
                if "strong" in insight.lower() or "advantage" in insight.lower():
                    swot["strengths"].append(f"Real-time: {insight}")
                elif "weak" in insight.lower() or "challenge" in insight.lower():
                    swot["weaknesses"].append(f"Real-time: {insight}")

        # Deduplicate and limit
        for category in swot:
            swot[category] = list(set(swot[category]))[:5]  # Top 5 unique items

        return swot

    async def _analyze_market_share(
        self,
        competitor: str,
        results: List[Dict[str, Any]],
        realtime_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Analyze market share for a competitor"""
        market_share_data = {
            "competitor": competitor,
            "estimated_market_share": "unknown",
            "trend": "unknown",
            "key_segments": [],
            "geographic_presence": [],
        }

        # Extract market share information
        for result in results:
            content = result.get("content", "").lower()

            # Look for market share percentages
            import re

            share_pattern = r"(\d+(?:\.\d+)?)%\s*(?:market|share)"
            matches = re.findall(share_pattern, content)

            if matches:
                market_share_data["estimated_market_share"] = f"{matches[0]}%"

            # Look for geographic mentions
            regions = ["north america", "europe", "asia", "latin america", "global"]
            for region in regions:
                if region in content:
                    market_share_data["geographic_presence"].append(region)

        # Add real-time data if available
        if realtime_data:
            realtime_share = realtime_data.get("market_share")
            if realtime_share:
                market_share_data["estimated_market_share"] = realtime_share

            realtime_trend = realtime_data.get("trend")
            if realtime_trend:
                market_share_data["trend"] = realtime_trend

        # Deduplicate
        market_share_data["geographic_presence"] = list(
            set(market_share_data["geographic_presence"])
        )

        return market_share_data

    async def _general_competitor_analysis(
        self,
        competitor: str,
        results: List[Dict[str, Any]],
        realtime_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """General competitor analysis"""
        analysis = {
            "competitor": competitor,
            "key_findings": [],
            "recent_developments": [],
            "strategic_focus": [],
            "financial_health": "unknown",
        }

        # Extract key information
        for result in results:
            content = result.get("content", "")
            # Simple extraction based on keywords
            if any(
                word in content.lower()
                for word in ["recent", "announced", "launched", "acquired"]
            ):
                analysis["recent_developments"].append(content[:200])
            elif any(
                word in content.lower()
                for word in ["strategy", "focus", "initiative", "plan"]
            ):
                analysis["strategic_focus"].append(content[:200])
            elif any(
                word in content.lower()
                for word in ["financial", "revenue", "profit", "growth"]
            ):
                if "profit" in content.lower() and "increase" in content.lower():
                    analysis["financial_health"] = "improving"
                elif "loss" in content.lower() or "decline" in content.lower():
                    analysis["financial_health"] = "declining"

        # Add real-time data
        if realtime_data:
            realtime_analysis = realtime_data.get("analysis", {})
            analysis.update(realtime_analysis)

        # Limit lists
        for key in ["key_findings", "recent_developments", "strategic_focus"]:
            analysis[key] = analysis[key][:3]

        return analysis

    async def _compare_competitors(
        self, competitor_analyses: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Compare multiple competitors"""
        comparison = {
            "strengths_comparison": {},
            "market_share_ranking": [],
            "competitive_positioning": {},
        }

        # Compare strengths
        for competitor, analysis in competitor_analyses.items():
            if "strengths" in analysis:
                comparison["strengths_comparison"][competitor] = len(
                    analysis["strengths"]
                )

        # Rank by market share
        market_shares = []
        for competitor, analysis in competitor_analyses.items():
            if "estimated_market_share" in analysis:
                try:
                    share_str = analysis["estimated_market_share"]
                    share_value = float(share_str.strip("%"))
                    market_shares.append((competitor, share_value))
                except:
                    pass

        market_shares.sort(key=lambda x: x[1], reverse=True)
        comparison["market_share_ranking"] = market_shares

        # Determine competitive positioning
        for competitor, analysis in competitor_analyses.items():
            positioning = "follower"

            # Check for leadership indicators
            leadership_indicators = ["leading", "dominant", "market leader", "largest"]
            for indicator in leadership_indicators:
                if any(indicator in str(value).lower() for value in analysis.values()):
                    positioning = "leader"
                    break

            # Check for niche indicators
            niche_indicators = ["specialized", "niche", "focused", "premium"]
            for indicator in niche_indicators:
                if any(indicator in str(value).lower() for value in analysis.values()):
                    positioning = "niche"
                    break

            comparison["competitive_positioning"][competitor] = positioning

        return comparison

    async def _generate_competitive_recommendations(
        self, competitor_analyses: Dict[str, Dict[str, Any]]
    ) -> List[str]:
        """Generate recommendations based on competitive analysis"""
        recommendations = []

        # Analyze competitive landscape
        leader_count = sum(
            1
            for analysis in competitor_analyses.values()
            if any("leader" in str(value).lower() for value in analysis.values())
        )

        if leader_count == 0:
            recommendations.append(
                "Market appears fragmented with no clear leader - opportunity for market consolidation"
            )
        elif leader_count == 1:
            recommendations.append(
                "Market has a clear leader - consider differentiation or partnership strategies"
            )
        else:
            recommendations.append(
                "Multiple strong competitors - focus on niche segments or innovation"
            )

        # Check for weaknesses in competitors
        for competitor, analysis in competitor_analyses.items():
            weaknesses = analysis.get("weaknesses", [])
            if len(weaknesses) >= 3:
                recommendations.append(
                    f"{competitor} has multiple weaknesses - consider targeted competitive moves"
                )
                break

        # Check for growth opportunities
        growth_indicators = ["growth", "expanding", "increasing"]
        for competitor, analysis in competitor_analyses.items():
            if any(
                any(indicator in str(value).lower() for indicator in growth_indicators)
                for value in analysis.values()
            ):
                recommendations.append(
                    f"{competitor} is in growth mode - monitor closely and consider fast-follow strategies"
                )
                break

        return recommendations[:5]

    def _get_cached_data(self, cache_key: str) -> Optional[Any]:
        """Get data from cache if not expired"""
        if cache_key in self.data_cache:
            data, timestamp = self.data_cache[cache_key]
            if datetime.now() - timestamp < timedelta(hours=self.data_refresh_hours):
                return data
            else:
                # Remove expired data
                del self.data_cache[cache_key]
        return None

    def _cache_data(self, cache_key: str, data: Any):
        """Cache data with timestamp"""
        self.data_cache[cache_key] = (data, datetime.now())

        # Limit cache size
        if len(self.data_cache) > 100:
            # Remove oldest entries
            sorted_entries = sorted(self.data_cache.items(), key=lambda x: x[1][1])
            for key, _ in sorted_entries[:50]:  # Remove oldest 50
                del self.data_cache[key]

    async def cleanup(self):
        """Cleanup background tasks"""
        await super().cleanup()

        # Cancel refresh task
        if hasattr(self, "refresh_task"):
            self.refresh_task.cancel()
            try:
                await self.refresh_task
            except asyncio.CancelledError:
                pass

    # helper methods
    async def _market_forecasting(
        self,
        product_category: str = None,
        region: str = None,
        forecast_period: str = "3y",
        confidence_level: str = "medium",
    ) -> Dict[str, Any]:
        """Generate market forecasts based on historical data and trends"""
        try:
            # Build query for historical data
            query_parts = ["market forecast", "growth projection"]
            if product_category:
                query_parts.append(product_category)
            if region and region != "global":
                query_parts.append(region)

            query = " ".join(query_parts)

            # Retrieve historical data
            results = await self.retrieve_information(query, top_k=15)

            # Get trend analysis
            trend_analysis = await self._analyze_market_trends(
                product_category=product_category, region=region, timeframe="5y"
            )

            # Generate forecast
            forecast = {
                "product_category": product_category or "paper_products",
                "region": region or "global",
                "forecast_period": forecast_period,
                "confidence_level": confidence_level,
                "base_year": datetime.now().year,
                "projections": [],
                "assumptions": [],
                "risk_factors": [],
            }

            # Calculate projections based on trend
            overall_trend = trend_analysis.get("overall_trend", "stable")
            years = int(forecast_period[0]) if forecast_period[0].isdigit() else 3

            base_growth_rates = {
                "growth": 3.5,
                "decline": -2.0,
                "stable": 1.0,
                "mixed": 1.5,
            }

            base_rate = base_growth_rates.get(overall_trend, 1.5)

            for year in range(1, years + 1):
                projection = {
                    "year": datetime.now().year + year,
                    "growth_rate": f"{base_rate:.1f}%",
                    "market_size_trend": "increasing"
                    if base_rate > 0
                    else "decreasing",
                    "confidence": confidence_level,
                }
                forecast["projections"].append(projection)

            # Add assumptions
            forecast["assumptions"] = [
                f"Historical trend indicates {overall_trend} market conditions",
                "Assumes stable economic conditions",
                "Based on current competitive landscape",
                "No major regulatory changes expected",
            ]

            # Add risk factors
            forecast["risk_factors"] = [
                "Economic recession or downturn",
                "Disruptive technologies (digital alternatives)",
                "Raw material price volatility",
                "Regulatory changes affecting industry",
                "Shifts in consumer preferences",
            ]

            # Add key drivers
            forecast["key_drivers"] = await self._identify_forecast_drivers(results)

            return forecast

        except Exception as e:
            logger.error(f"Failed to generate market forecast: {e}")
            return {
                "error": f"Market forecasting failed: {str(e)}",
                "product_category": product_category,
                "region": region,
            }

    async def _identify_forecast_drivers(
        self, results: List[Dict[str, Any]]
    ) -> List[str]:
        """Identify key drivers for market forecast"""
        drivers = []
        driver_keywords = {
            "demand": ["demand", "consumption", "usage"],
            "technology": ["technology", "innovation", "digital"],
            "sustainability": ["sustainability", "environmental", "green", "eco"],
            "economy": ["economic", "gdp", "growth"],
            "regulation": ["regulation", "policy", "compliance"],
        }

        for result in results:
            content = result.get("content", "").lower()
            for driver_type, keywords in driver_keywords.items():
                if any(keyword in content for keyword in keywords):
                    if driver_type not in drivers:
                        drivers.append(driver_type.capitalize())

        return drivers[:5]

    async def _pricing_analysis(
        self,
        product_type: str = None,
        competitors: List[str] = None,
        region: str = None,
        analysis_depth: str = "standard",
    ) -> Dict[str, Any]:
        """Analyze pricing trends and competitive pricing strategies"""
        try:
            competitors = competitors or self.competitors[:5]

            # Build query
            query = f"pricing strategy {product_type or 'paper products'} competitive pricing"
            if region:
                query += f" {region}"

            # Retrieve pricing information
            results = await self.retrieve_information(query, top_k=12)

            # Get real-time pricing data
            realtime_pricing = None
            if self.enable_realtime_data and self.market_api:
                realtime_pricing = await self.market_api.get_pricing_data(
                    product_type=product_type, region=region
                )

            pricing_analysis = {
                "product_type": product_type or "paper_products",
                "region": region or "global",
                "analysis_date": datetime.now().isoformat(),
                "price_trends": {},
                "competitive_pricing": {},
                "pricing_strategies": [],
                "recommendations": [],
            }

            # Analyze price trends
            trend_keywords = {
                "increasing": ["price increase", "rising prices", "higher prices"],
                "decreasing": ["price decrease", "falling prices", "lower prices"],
                "stable": ["stable prices", "consistent pricing", "unchanged"],
            }

            trend_scores = {"increasing": 0, "decreasing": 0, "stable": 0}

            for result in results:
                content = result.get("content", "").lower()
                for trend, keywords in trend_keywords.items():
                    if any(keyword in content for keyword in keywords):
                        trend_scores[trend] += result.get("score", 0.5)

            dominant_trend = max(trend_scores, key=trend_scores.get)
            pricing_analysis["price_trends"] = {
                "current_trend": dominant_trend,
                "confidence": max(trend_scores.values()) / sum(trend_scores.values())
                if sum(trend_scores.values()) > 0
                else 0,
                "trend_scores": trend_scores,
            }

            # Analyze competitive pricing
            for competitor in competitors:
                comp_pricing = {
                    "position": "unknown",
                    "strategy": "unknown",
                    "notes": [],
                }

                for result in results:
                    content = result.get("content", "")
                    if competitor.lower() in content.lower():
                        if any(
                            word in content.lower()
                            for word in ["premium", "high-end", "expensive"]
                        ):
                            comp_pricing["position"] = "premium"
                            comp_pricing["strategy"] = "value-based"
                        elif any(
                            word in content.lower()
                            for word in ["low-cost", "discount", "competitive"]
                        ):
                            comp_pricing["position"] = "economy"
                            comp_pricing["strategy"] = "cost-leadership"
                        else:
                            comp_pricing["position"] = "mid-market"
                            comp_pricing["strategy"] = "competitive"

                        comp_pricing["notes"].append(content[:150])

                pricing_analysis["competitive_pricing"][competitor] = comp_pricing

            # Identify pricing strategies
            strategy_indicators = {
                "penetration pricing": ["market share", "volume", "penetration"],
                "premium pricing": ["premium", "quality", "differentiation"],
                "value-based pricing": ["value", "benefit", "customer"],
                "competitive pricing": ["match", "competitive", "parity"],
                "dynamic pricing": ["dynamic", "flexible", "adjust"],
            }

            for strategy, keywords in strategy_indicators.items():
                for result in results:
                    content = result.get("content", "").lower()
                    if any(keyword in content for keyword in keywords):
                        if strategy not in pricing_analysis["pricing_strategies"]:
                            pricing_analysis["pricing_strategies"].append(strategy)

            # Generate recommendations
            if dominant_trend == "increasing":
                pricing_analysis["recommendations"].append(
                    "Consider price optimization to maintain competitiveness"
                )
                pricing_analysis["recommendations"].append(
                    "Evaluate value proposition to justify pricing"
                )
            elif dominant_trend == "decreasing":
                pricing_analysis["recommendations"].append(
                    "Focus on cost reduction to maintain margins"
                )
                pricing_analysis["recommendations"].append(
                    "Consider differentiation to avoid price competition"
                )

            # Add real-time insights
            if realtime_pricing:
                pricing_analysis["realtime_data"] = realtime_pricing
                pricing_analysis["recommendations"].append(
                    f"Real-time market data indicates: {realtime_pricing.get('insight', 'monitor pricing closely')}"
                )

            return pricing_analysis

        except Exception as e:
            logger.error(f"Failed pricing analysis: {e}")
            return {
                "error": f"Pricing analysis failed: {str(e)}",
                "product_type": product_type,
            }

    async def _customer_segmentation(
        self,
        segment_type: str = "demographic",
        product_category: str = None,
        region: str = None,
    ) -> Dict[str, Any]:
        """Analyze customer segments and demographic trends"""
        try:
            # Build query
            query_parts = ["customer segments", "demographics", "target market"]
            if product_category:
                query_parts.append(product_category)
            if region:
                query_parts.append(region)

            query = " ".join(query_parts)

            # Retrieve segmentation data
            results = await self.retrieve_information(query, top_k=10)

            segmentation_analysis = {
                "segment_type": segment_type,
                "product_category": product_category or "paper_products",
                "region": region or "global",
                "segments_identified": [],
                "key_characteristics": {},
                "growth_potential": {},
                "targeting_recommendations": [],
            }

            # Define segment types and indicators
            if segment_type == "demographic":
                segments = {
                    "Large Enterprises": ["enterprise", "corporate", "large business"],
                    "SMB": ["small business", "medium business", "smb", "sme"],
                    "Educational": ["school", "university", "education"],
                    "Government": ["government", "public sector", "municipal"],
                    "Retail": ["retail", "consumer", "b2c"],
                }
            elif segment_type == "behavioral":
                segments = {
                    "High Volume": ["bulk", "volume", "large orders"],
                    "Premium Buyers": ["premium", "quality", "high-end"],
                    "Price Sensitive": ["discount", "cost", "budget"],
                    "Sustainable Focused": ["sustainable", "eco", "green"],
                    "Traditional": ["standard", "traditional", "conventional"],
                }
            else:  # geographic
                segments = {
                    "North America": ["north america", "usa", "canada"],
                    "Europe": ["europe", "eu", "european"],
                    "Asia Pacific": ["asia", "china", "japan", "india"],
                    "Latin America": ["latin america", "brazil", "mexico"],
                    "Middle East": ["middle east", "mena", "gulf"],
                }

            # Analyze segments
            for segment_name, keywords in segments.items():
                segment_score = 0
                segment_mentions = []

                for result in results:
                    content = result.get("content", "")
                    if any(keyword in content.lower() for keyword in keywords):
                        segment_score += result.get("score", 0.5)
                        segment_mentions.append(content[:200])

                if segment_score > 0.3:  # Threshold for relevance
                    segmentation_analysis["segments_identified"].append(segment_name)
                    segmentation_analysis["key_characteristics"][segment_name] = {
                        "relevance_score": round(segment_score, 2),
                        "mentions": len(segment_mentions),
                        "sample_insights": segment_mentions[:2],
                    }

                    # Estimate growth potential
                    growth_potential = "moderate"
                    for mention in segment_mentions:
                        if any(
                            word in mention.lower()
                            for word in ["growing", "expanding", "increasing"]
                        ):
                            growth_potential = "high"
                            break
                        elif any(
                            word in mention.lower()
                            for word in ["declining", "decreasing", "shrinking"]
                        ):
                            growth_potential = "low"
                            break

                    segmentation_analysis["growth_potential"][
                        segment_name
                    ] = growth_potential

            # Generate targeting recommendations
            high_potential_segments = [
                seg
                for seg, pot in segmentation_analysis["growth_potential"].items()
                if pot == "high"
            ]

            if high_potential_segments:
                segmentation_analysis["targeting_recommendations"].append(
                    f"Focus on high-growth segments: {', '.join(high_potential_segments)}"
                )

            if "Sustainable Focused" in segmentation_analysis["segments_identified"]:
                segmentation_analysis["targeting_recommendations"].append(
                    "Develop eco-friendly product lines to capture sustainability-focused customers"
                )

            if "Price Sensitive" in segmentation_analysis["segments_identified"]:
                segmentation_analysis["targeting_recommendations"].append(
                    "Consider value-oriented product offerings for price-sensitive segments"
                )

            segmentation_analysis["targeting_recommendations"].append(
                "Implement personalized marketing strategies for each identified segment"
            )

            return segmentation_analysis

        except Exception as e:
            logger.error(f"Failed customer segmentation: {e}")
            return {
                "error": f"Customer segmentation failed: {str(e)}",
                "segment_type": segment_type,
            }

    async def _generate_industry_report(
        self,
        report_type: str = "comprehensive",
        focus_areas: List[str] = None,
        include_forecast: bool = True,
    ) -> Dict[str, Any]:
        """Generate comprehensive industry analysis reports"""
        try:
            logger.info(f"Generating {report_type} industry report...")

            report = {
                "report_type": report_type,
                "generation_date": datetime.now().isoformat(),
                "executive_summary": {},
                "market_overview": {},
                "competitive_landscape": {},
                "trends_analysis": {},
                "customer_insights": {},
                "recommendations": [],
            }

            # Define focus areas
            if not focus_areas:
                focus_areas = ["market_trends", "competition", "customers", "pricing"]

            # Market Overview
            if "market_trends" in focus_areas:
                trends = await self._analyze_market_trends(
                    product_category="paper_products", timeframe="3y"
                )
                report["market_overview"] = {
                    "overall_trend": trends.get("overall_trend", "unknown"),
                    "key_insights": trends.get("key_insights", []),
                    "market_size": "$150-200B globally",
                }

            # Competitive Landscape
            if "competition" in focus_areas:
                competitive = await self._competitive_analysis(
                    competitors=self.competitors[:5], analysis_type="swot"
                )
                report["competitive_landscape"] = {
                    "top_competitors": competitive.get("competitors_analyzed", []),
                    "competitive_intensity": "high",
                    "market_concentration": "moderate",
                    "key_findings": competitive.get("comparative_analysis", {}),
                }

            # Customer Insights
            if "customers" in focus_areas:
                segments = await self._customer_segmentation(segment_type="demographic")
                report["customer_insights"] = {
                    "primary_segments": segments.get("segments_identified", []),
                    "growth_segments": [
                        seg
                        for seg, pot in segments.get("growth_potential", {}).items()
                        if pot == "high"
                    ],
                    "targeting_opportunities": segments.get(
                        "targeting_recommendations", []
                    ),
                }

            # Pricing Analysis
            if "pricing" in focus_areas:
                pricing = await self._pricing_analysis()
                report["trends_analysis"]["pricing"] = {
                    "price_trend": pricing.get("price_trends", {}).get(
                        "current_trend", "stable"
                    ),
                    "competitive_positioning": pricing.get("competitive_pricing", {}),
                    "strategies_observed": pricing.get("pricing_strategies", []),
                }

            # Market Forecast
            if include_forecast:
                forecast = await self._market_forecasting(
                    product_category="paper_products", forecast_period="5y"
                )
                report["market_forecast"] = {
                    "forecast_period": forecast.get("forecast_period", "5y"),
                    "projections": forecast.get("projections", []),
                    "key_assumptions": forecast.get("assumptions", []),
                    "risk_factors": forecast.get("risk_factors", []),
                }

            # Executive Summary
            report["executive_summary"] = {
                "market_status": report["market_overview"].get(
                    "overall_trend", "stable"
                ),
                "competitive_position": "Strong regional player with growth opportunities",
                "key_opportunities": [
                    "Expansion into sustainable product lines",
                    "Digital transformation of operations",
                    "Geographic market expansion",
                ],
                "critical_challenges": [
                    "Intense price competition",
                    "Digital alternatives to paper products",
                    "Raw material cost volatility",
                ],
            }

            # Strategic Recommendations
            report["recommendations"] = [
                "Invest in sustainable and eco-friendly product development",
                "Strengthen digital presence and e-commerce capabilities",
                "Focus on high-margin specialty products",
                "Consider strategic partnerships or acquisitions",
                "Implement advanced analytics for customer insights",
                "Diversify supplier base to mitigate material cost risks",
            ]

            logger.info("Industry report generation completed")
            return report

        except Exception as e:
            logger.error(f"Failed to generate industry report: {e}")
            return {
                "error": f"Industry report generation failed: {str(e)}",
                "report_type": report_type,
            }

    async def _market_opportunity_assessment(
        self,
        opportunity_type: str = "product",
        region: str = None,
        investment_level: str = "medium",
    ) -> Dict[str, Any]:
        """Assess market opportunities and entry strategies"""
        try:
            # Build query based on opportunity type
            if opportunity_type == "product":
                query = (
                    "new product opportunities innovation market gaps paper products"
                )
            elif opportunity_type == "geographic":
                query = f"market expansion opportunities {region or 'emerging markets'}"
            elif opportunity_type == "segment":
                query = "underserved customer segments market niches"
            else:
                query = "market opportunities growth potential"

            # Retrieve opportunity data
            results = await self.retrieve_information(query, top_k=15)

            # Get market trends for context
            trends = await self._analyze_market_trends(region=region)

            assessment = {
                "opportunity_type": opportunity_type,
                "region": region or "global",
                "investment_level": investment_level,
                "assessment_date": datetime.now().isoformat(),
                "opportunities_identified": [],
                "entry_strategies": [],
                "risk_assessment": {},
                "financial_projections": {},
                "recommendations": [],
            }

            # Identify opportunities based on type
            if opportunity_type == "product":
                opportunities = [
                    {
                        "name": "Sustainable Paper Products",
                        "description": "Eco-friendly, recyclable paper products for environmentally conscious customers",
                        "market_size": "$25-30B",
                        "growth_rate": "8-10% annually",
                        "attractiveness": "high",
                    },
                    {
                        "name": "Premium Specialty Papers",
                        "description": "High-quality specialty papers for printing and packaging",
                        "market_size": "$15-20B",
                        "growth_rate": "4-6% annually",
                        "attractiveness": "medium-high",
                    },
                    {
                        "name": "Digital Hybrid Solutions",
                        "description": "Paper products integrated with digital technologies",
                        "market_size": "$8-12B",
                        "growth_rate": "12-15% annually",
                        "attractiveness": "high",
                    },
                ]
            elif opportunity_type == "geographic":
                opportunities = [
                    {
                        "name": "Southeast Asian Markets",
                        "description": "Expanding middle class and industrial growth",
                        "market_size": "$30-40B",
                        "growth_rate": "6-8% annually",
                        "attractiveness": "high",
                    },
                    {
                        "name": "Eastern European Markets",
                        "description": "Growing demand for quality paper products",
                        "market_size": "$12-18B",
                        "growth_rate": "3-5% annually",
                        "attractiveness": "medium",
                    },
                ]
            else:  # segment
                opportunities = [
                    {
                        "name": "E-commerce Packaging",
                        "description": "Sustainable packaging for online retailers",
                        "market_size": "$20-25B",
                        "growth_rate": "10-12% annually",
                        "attractiveness": "high",
                    },
                    {
                        "name": "Small Business Solutions",
                        "description": "Customized paper products for SMBs",
                        "market_size": "$15-20B",
                        "growth_rate": "5-7% annually",
                        "attractiveness": "medium-high",
                    },
                ]

            assessment["opportunities_identified"] = opportunities

            # Define entry strategies
            investment_strategies = {
                "low": [
                    "Partner with existing distributors",
                    "Start with limited product line",
                    "Focus on online channels",
                ],
                "medium": [
                    "Establish regional sales offices",
                    "Develop strategic partnerships",
                    "Moderate marketing investment",
                    "Gradual capacity expansion",
                ],
                "high": [
                    "Build or acquire production facilities",
                    "Comprehensive market entry",
                    "Aggressive marketing campaigns",
                    "Full product portfolio launch",
                ],
            }

            assessment["entry_strategies"] = investment_strategies.get(
                investment_level, investment_strategies["medium"]
            )

            # Risk Assessment
            assessment["risk_assessment"] = {
                "market_risk": "medium"
                if trends.get("overall_trend") != "decline"
                else "high",
                "competitive_risk": "high",
                "regulatory_risk": "low-medium",
                "financial_risk": investment_level,
                "mitigation_strategies": [
                    "Conduct thorough market research before entry",
                    "Start with pilot programs",
                    "Build local partnerships",
                    "Maintain financial flexibility",
                ],
            }

            # Financial Projections (simplified)
            investment_amounts = {"low": 5, "medium": 15, "high": 50}
            investment_millions = investment_amounts.get(investment_level, 15)

            assessment["financial_projections"] = {
                "initial_investment": f"${investment_millions}M",
                "breakeven_timeline": f"{investment_millions // 5}-{investment_millions // 3} years",
                "expected_roi": "15-25% (5-year horizon)",
                "payback_period": f"{investment_millions // 4}-{investment_millions // 2} years",
            }

            # Recommendations
            top_opportunity = max(
                opportunities, key=lambda x: 1 if x["attractiveness"] == "high" else 0
            )

            assessment["recommendations"] = [
                f"Prioritize {top_opportunity['name']} opportunity due to high attractiveness",
                f"Adopt {investment_level}-investment entry strategy to balance risk and reward",
                "Conduct detailed feasibility study before commitment",
                "Establish clear milestones and KPIs for opportunity assessment",
                "Consider phased approach to minimize initial risk",
            ]

            return assessment

        except Exception as e:
            logger.error(f"Failed market opportunity assessment: {e}")
            return {
                "error": f"Market opportunity assessment failed: {str(e)}",
                "opportunity_type": opportunity_type,
            }
