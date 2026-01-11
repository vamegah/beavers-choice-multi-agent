# src/agents/rag/sales_history_agent.py
import json
import logging
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from src.core.schemas import Message
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.sales_repository import SalesRepository
from src.utils.helpers.datetime_helpers import DateRange, TimePeriod
from src.utils.llm.prompt_templates import AgentRole

from .base_rag_agent import BaseRAGAgent

logger = logging.getLogger(__name__)


class SalesHistoryAgent(BaseRAGAgent):
    """Specialized RAG agent for sales history analysis and insights"""

    def __init__(
        self,
        sales_repo: SalesRepository = None,
        customer_repo: CustomerRepository = None,
        enable_predictive_analytics: bool = True,
        forecast_horizon: int = 90,  # days
    ):
        super().__init__(
            role=AgentRole.SALES_HISTORY,
            name="Sales History Analyst",
            description="Specialized in sales data analysis, trend identification, and performance insights",
            capabilities=[
                "sales_trend_analysis",
                "performance_analytics",
                "customer_behavior_analysis",
                "product_performance",
                "seasonality_analysis",
                "predictive_forecasting",
                "kpi_tracking",
            ],
            collection_name="sales_history",
            retriever_type="hybrid",
            embedding_model="text-embedding-3-small",
        )

        self.sales_repo = sales_repo or SalesRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.enable_predictive_analytics = enable_predictive_analytics
        self.forecast_horizon = forecast_horizon

        # Sales analysis periods
        self.analysis_periods = {
            "daily": 1,
            "weekly": 7,
            "monthly": 30,
            "quarterly": 90,
            "yearly": 365,
        }

        # Key metrics definitions
        self.metrics_definitions = {
            "revenue": "Total sales revenue",
            "units_sold": "Total number of units sold",
            "average_order_value": "Average value per order",
            "customer_count": "Number of unique customers",
            "repeat_rate": "Percentage of returning customers",
            "conversion_rate": "Percentage of leads converted to sales",
        }

        # Enhanced system prompt
        self.system_prompt = self._sales_history_system_prompt()

        # Initialize sales analysis tools
        self._initialize_sales_tools()

        # Performance benchmarks
        self.benchmarks = self._load_performance_benchmarks()

    def _sales_history_system_prompt(self) -> str:
        """Sales history specific system prompt"""
        return f"""{super()._rag_system_prompt()}

You are a Sales History Analyst for Beaver's Choice Paper Company.
Your expertise includes:
1. SALES TREND ANALYSIS: Identify patterns, growth trends, and seasonal variations
2. PERFORMANCE ANALYTICS: Calculate KPIs, benchmarks, and performance metrics
3. CUSTOMER INSIGHTS: Analyze buying patterns, customer segmentation, and retention
4. PRODUCT PERFORMANCE: Identify top-selling products, margins, and product lifecycle
5. PREDICTIVE ANALYSIS: Forecast future sales based on historical patterns
6. COMPETITIVE BENCHMARKING: Compare performance against industry standards

Data Sources:
- Historical sales transactions
- Customer purchase history
- Product performance data
- Market comparison data

Always provide data-driven insights with actionable recommendations.
"""

    def _load_performance_benchmarks(self) -> Dict[str, Any]:
        """Load performance benchmarks for comparison"""
        return {
            "industry_averages": {
                "conversion_rate": 0.15,  # 15%
                "repeat_customer_rate": 0.30,  # 30%
                "average_order_value": 250.00,
                "sales_growth_monthly": 0.02,  # 2% monthly growth
            },
            "excellent_performance": {
                "conversion_rate": 0.25,
                "repeat_customer_rate": 0.45,
                "average_order_value": 400.00,
                "sales_growth_monthly": 0.05,
            },
        }

    def _initialize_sales_tools(self):
        """Initialize sales analysis tools"""
        self.add_tool(
            name="analyze_sales_trends",
            tool_func=self._analyze_sales_trends,
            description="Analyze sales trends over time with granular period analysis",
        )

        self.add_tool(
            name="customer_segmentation_analysis",
            tool_func=self._customer_segmentation_analysis,
            description="Analyze customer segments and buying patterns",
        )

        self.add_tool(
            name="product_performance_analysis",
            tool_func=self._product_performance_analysis,
            description="Analyze product performance including sales, margins, and trends",
        )

        self.add_tool(
            name="seasonality_analysis",
            tool_func=self._seasonality_analysis,
            description="Analyze seasonal patterns and their impact on sales",
        )

        self.add_tool(
            name="predict_sales_forecast",
            tool_func=self._predict_sales_forecast,
            description="Generate sales forecasts based on historical data and trends",
        )

        self.add_tool(
            name="calculate_kpis",
            tool_func=self._calculate_kpis,
            description="Calculate key performance indicators and compare against benchmarks",
        )

        self.add_tool(
            name="identify_opportunities",
            tool_func=self._identify_opportunities,
            description="Identify sales opportunities and growth areas",
        )

        self.add_tool(
            name="analyze_sales_funnel",
            tool_func=self._analyze_sales_funnel,
            description="Analyze sales funnel performance and conversion rates",
        )

    async def _analyze_sales_trends(
        self,
        period: str = "monthly",
        date_range: Dict[str, str] = None,
        product_category: str = None,
        customer_segment: str = None,
    ) -> Dict[str, Any]:
        """Analyze sales trends with advanced period analysis"""
        try:
            # Validate period
            if period not in self.analysis_periods:
                period = "monthly"

            # Parse date range
            start_date, end_date = self._parse_date_range(date_range)

            # Retrieve sales data
            sales_data = await self.sales_repo.get_sales_data(
                start_date=start_date,
                end_date=end_date,
                product_category=product_category,
                customer_segment=customer_segment,
            )

            if not sales_data:
                return {
                    "error": "No sales data found for the specified criteria",
                    "period": period,
                    "date_range": {"start": start_date, "end": end_date},
                }

            # Aggregate data by period
            aggregated_data = self._aggregate_sales_by_period(sales_data, period)

            # Calculate trends
            trend_analysis = await self._calculate_trends(aggregated_data, period)

            # Identify patterns
            patterns = await self._identify_sales_patterns(aggregated_data, period)

            # Compare with benchmarks
            benchmark_comparison = await self._compare_with_benchmarks(trend_analysis)

            return {
                "analysis_period": period,
                "date_range": {"start": start_date, "end": end_date},
                "total_records": len(sales_data),
                "aggregated_data": aggregated_data,
                "trend_analysis": trend_analysis,
                "identified_patterns": patterns,
                "benchmark_comparison": benchmark_comparison,
                "key_insights": await self._generate_trend_insights(
                    trend_analysis, patterns
                ),
            }

        except Exception as e:
            logger.error(f"Failed to analyze sales trends: {e}")
            return {"error": f"Sales trend analysis failed: {str(e)}", "period": period}

    def _parse_date_range(self, date_range: Dict[str, str] = None) -> tuple:
        """Parse date range or use defaults"""
        if date_range and "start" in date_range and "end" in date_range:
            try:
                start = datetime.fromisoformat(date_range["start"])
                end = datetime.fromisoformat(date_range["end"])
                return start, end
            except:
                pass

        # Default to last 90 days
        end_date = datetime.now()
        start_date = end_date - timedelta(days=90)
        return start_date, end_date

    def _aggregate_sales_by_period(
        self, sales_data: List[Dict[str, Any]], period: str
    ) -> List[Dict[str, Any]]:
        """Aggregate sales data by time period"""
        period_data = defaultdict(
            lambda: {
                "revenue": 0,
                "units": 0,
                "orders": 0,
                "customers": set(),
                "products": set(),
            }
        )

        for sale in sales_data:
            sale_date = (
                datetime.fromisoformat(sale["sale_date"])
                if isinstance(sale["sale_date"], str)
                else sale["sale_date"]
            )

            # Determine period key
            if period == "daily":
                period_key = sale_date.strftime("%Y-%m-%d")
            elif period == "weekly":
                period_key = sale_date.strftime("%Y-W%W")
            elif period == "monthly":
                period_key = sale_date.strftime("%Y-%m")
            elif period == "quarterly":
                quarter = (sale_date.month - 1) // 3 + 1
                period_key = f"{sale_date.year}-Q{quarter}"
            else:  # yearly
                period_key = str(sale_date.year)

            # Aggregate data
            period_data[period_key]["revenue"] += sale.get("revenue", 0)
            period_data[period_key]["units"] += sale.get("quantity", 0)
            period_data[period_key]["orders"] += 1
            period_data[period_key]["customers"].add(sale.get("customer_id"))
            period_data[period_key]["products"].add(sale.get("product_id"))

        # Convert to list format
        aggregated = []
        for period_key, data in sorted(period_data.items()):
            aggregated.append(
                {
                    "period": period_key,
                    "revenue": round(data["revenue"], 2),
                    "units_sold": data["units"],
                    "order_count": data["orders"],
                    "unique_customers": len(data["customers"]),
                    "unique_products": len(data["products"]),
                    "average_order_value": (
                        round(data["revenue"] / data["orders"], 2)
                        if data["orders"] > 0
                        else 0
                    ),
                }
            )

        return aggregated

    async def _calculate_trends(
        self, aggregated_data: List[Dict[str, Any]], period: str
    ) -> Dict[str, Any]:
        """Calculate sales trends from aggregated data"""
        if len(aggregated_data) < 2:
            return {
                "trend": "insufficient_data",
                "message": "Need at least 2 periods for trend analysis",
            }

        # Extract revenue values
        revenues = [item["revenue"] for item in aggregated_data]
        periods = [item["period"] for item in aggregated_data]

        # Calculate basic statistics
        avg_revenue = statistics.mean(revenues)
        max_revenue = max(revenues)
        min_revenue = min(revenues)

        # Calculate growth rates
        growth_rates = []
        for i in range(1, len(revenues)):
            if revenues[i - 1] != 0:
                growth = (revenues[i] - revenues[i - 1]) / revenues[i - 1]
                growth_rates.append(growth)

        avg_growth = statistics.mean(growth_rates) if growth_rates else 0

        # Determine trend direction
        if len(revenues) >= 3:
            # Use linear regression for trend
            import numpy as np

            x = np.arange(len(revenues))
            y = np.array(revenues)

            # Simple linear regression
            coeff = np.polyfit(x, y, 1)
            slope = coeff[0]

            if slope > 0:
                trend_direction = "upward"
                trend_strength = (
                    "strong" if abs(slope) > avg_revenue * 0.1 else "moderate"
                )
            elif slope < 0:
                trend_direction = "downward"
                trend_strength = (
                    "strong" if abs(slope) > avg_revenue * 0.1 else "moderate"
                )
            else:
                trend_direction = "stable"
                trend_strength = "weak"
        else:
            # Simple comparison
            if revenues[-1] > revenues[0]:
                trend_direction = "upward"
                trend_strength = "moderate"
            elif revenues[-1] < revenues[0]:
                trend_direction = "downward"
                trend_strength = "moderate"
            else:
                trend_direction = "stable"
                trend_strength = "weak"

        # Calculate volatility
        if len(revenues) >= 3:
            volatility = (
                statistics.stdev(revenues) / avg_revenue if avg_revenue != 0 else 0
            )
        else:
            volatility = 0

        return {
            "trend_direction": trend_direction,
            "trend_strength": trend_strength,
            "average_revenue": round(avg_revenue, 2),
            "peak_revenue": round(max_revenue, 2),
            "lowest_revenue": round(min_revenue, 2),
            "average_growth_rate": round(avg_growth, 4),
            "volatility": round(volatility, 4),
            "period_count": len(aggregated_data),
            "latest_period": periods[-1],
            "latest_revenue": revenues[-1],
        }

    async def _identify_sales_patterns(
        self, aggregated_data: List[Dict[str, Any]], period: str
    ) -> List[Dict[str, Any]]:
        """Identify patterns in sales data"""
        patterns = []

        if len(aggregated_data) < 4:
            return patterns

        revenues = [item["revenue"] for item in aggregated_data]

        # Check for consistent growth
        increasing_count = 0
        for i in range(1, len(revenues)):
            if revenues[i] > revenues[i - 1]:
                increasing_count += 1

        if increasing_count >= len(revenues) * 0.7:  # 70% of periods show growth
            patterns.append(
                {
                    "type": "consistent_growth",
                    "confidence": "high",
                    "description": "Sales show consistent growth across most periods",
                }
            )

        # Check for seasonality (simple detection)
        if len(revenues) >= 12 and period in ["monthly", "quarterly"]:
            # Look for repeating patterns
            pattern_length = 12 if period == "monthly" else 4
            if len(revenues) >= pattern_length * 2:
                # Compare corresponding periods
                seasonal_patterns = []
                for i in range(pattern_length):
                    base_idx = i
                    compare_idx = i + pattern_length
                    if compare_idx < len(revenues):
                        similarity = min(
                            revenues[base_idx], revenues[compare_idx]
                        ) / max(revenues[base_idx], revenues[compare_idx])
                        if similarity > 0.8:  # 80% similar
                            seasonal_patterns.append(True)

                if len(seasonal_patterns) >= pattern_length * 0.6:  # 60% seasonal match
                    patterns.append(
                        {
                            "type": "seasonality_detected",
                            "confidence": "medium",
                            "description": f"Possible {period} seasonality pattern detected",
                        }
                    )

        # Check for outliers
        if len(revenues) >= 3:
            avg = statistics.mean(revenues)
            stdev = statistics.stdev(revenues)

            for i, revenue in enumerate(revenues):
                if abs(revenue - avg) > 2 * stdev:  # 2 standard deviations
                    patterns.append(
                        {
                            "type": "outlier_detected",
                            "period": aggregated_data[i]["period"],
                            "value": revenue,
                            "deviation": round((revenue - avg) / stdev, 2),
                            "description": f"Unusual sales activity in period {aggregated_data[i]['period']}",
                        }
                    )

        # Check for weekend vs weekday patterns (if daily data)
        if period == "daily" and len(aggregated_data) >= 14:
            weekday_revenue = 0
            weekend_revenue = 0
            weekday_count = 0
            weekend_count = 0

            for item in aggregated_data:
                try:
                    date = datetime.strptime(item["period"], "%Y-%m-%d")
                    if date.weekday() < 5:  # Weekday
                        weekday_revenue += item["revenue"]
                        weekday_count += 1
                    else:  # Weekend
                        weekend_revenue += item["revenue"]
                        weekend_count += 1
                except:
                    continue

            if weekday_count > 0 and weekend_count > 0:
                weekday_avg = weekday_revenue / weekday_count
                weekend_avg = weekend_revenue / weekend_count

                if weekend_avg > weekday_avg * 1.3:  # 30% higher on weekends
                    patterns.append(
                        {
                            "type": "weekend_peak",
                            "confidence": "medium",
                            "description": "Sales are significantly higher on weekends",
                        }
                    )
                elif weekday_avg > weekend_avg * 1.3:
                    patterns.append(
                        {
                            "type": "weekday_peak",
                            "confidence": "medium",
                            "description": "Sales are significantly higher on weekdays",
                        }
                    )

        return patterns[:10]  # Limit to 10 patterns

    async def _compare_with_benchmarks(
        self, trend_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Compare sales performance with benchmarks"""
        comparison = {
            "industry_benchmark": {},
            "performance_level": "average",
            "areas_for_improvement": [],
        }

        avg_growth = trend_analysis.get("average_growth_rate", 0)
        industry_growth = self.benchmarks["industry_averages"]["sales_growth_monthly"]

        # Compare growth rate
        if (
            avg_growth
            > self.benchmarks["excellent_performance"]["sales_growth_monthly"]
        ):
            comparison["growth_comparison"] = "excellent"
            comparison["performance_level"] = "excellent"
        elif avg_growth > industry_growth:
            comparison["growth_comparison"] = "above_average"
            comparison["performance_level"] = "above_average"
        elif avg_growth > 0:
            comparison["growth_comparison"] = "average"
        else:
            comparison["growth_comparison"] = "below_average"
            comparison["performance_level"] = "below_average"
            comparison["areas_for_improvement"].append(
                "Sales growth is below industry average"
            )

        # Add growth gap analysis
        growth_gap = avg_growth - industry_growth
        comparison["growth_gap_vs_industry"] = round(growth_gap, 4)

        if growth_gap < -0.02:  # 2% below industry
            comparison["areas_for_improvement"].append(
                f"Sales growth is {abs(growth_gap*100):.1f}% below industry average"
            )

        return comparison

    async def _generate_trend_insights(
        self, trend_analysis: Dict[str, Any], patterns: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate insights from trend analysis and patterns"""
        insights = []

        trend_direction = trend_analysis.get("trend_direction")
        trend_strength = trend_analysis.get("trend_strength")

        if trend_direction == "upward":
            insights.append(f"Sales show {trend_strength} upward trend")
        elif trend_direction == "downward":
            insights.append(
                f"Sales show {trend_strength} downward trend - attention needed"
            )
        else:
            insights.append("Sales trend is relatively stable")

        # Add pattern insights
        for pattern in patterns:
            if pattern["type"] == "consistent_growth":
                insights.append(
                    "Consistent growth pattern identified - consider expansion"
                )
            elif pattern["type"] == "seasonality_detected":
                insights.append(
                    "Seasonal patterns detected - plan inventory accordingly"
                )
            elif pattern["type"] == "outlier_detected":
                insights.append(f"Outlier detected: {pattern['description']}")

        # Add volatility insight
        volatility = trend_analysis.get("volatility", 0)
        if volatility > 0.3:
            insights.append(
                "High sales volatility - consider risk mitigation strategies"
            )
        elif volatility < 0.1:
            insights.append("Low sales volatility - stable business pattern")

        return insights[:5]

    async def _customer_segmentation_analysis(
        self,
        date_range: Dict[str, str] = None,
        min_purchases: int = 1,
    ) -> Dict[str, Any]:
        """Analyze customer segments and buying patterns"""
        try:
            start_date, end_date = self._parse_date_range(date_range)

            # Get customer purchase data
            customer_data = await self.sales_repo.get_customer_purchase_summary(
                start_date=start_date,
                end_date=end_date,
                min_purchases=min_purchases,
            )

            if not customer_data:
                return {"error": "No customer data found", "segments": []}

            # Segment customers by purchase frequency
            segments = {
                "high_value": [],  # Top 20% by revenue
                "frequent": [],  # 5+ purchases
                "occasional": [],  # 2-4 purchases
                "one_time": [],  # 1 purchase
            }

            # Calculate revenue threshold for high-value customers
            revenues = [c.get("total_revenue", 0) for c in customer_data]
            revenues_sorted = sorted(revenues, reverse=True)
            high_value_threshold = (
                revenues_sorted[int(len(revenues_sorted) * 0.2)]
                if revenues_sorted
                else 0
            )

            for customer in customer_data:
                purchase_count = customer.get("purchase_count", 0)
                revenue = customer.get("total_revenue", 0)

                if revenue >= high_value_threshold:
                    segments["high_value"].append(customer)

                if purchase_count >= 5:
                    segments["frequent"].append(customer)
                elif purchase_count >= 2:
                    segments["occasional"].append(customer)
                else:
                    segments["one_time"].append(customer)

            # Calculate segment metrics
            segment_metrics = {}
            for segment_name, customers in segments.items():
                if customers:
                    total_revenue = sum(c.get("total_revenue", 0) for c in customers)
                    avg_order_value = sum(
                        c.get("average_order_value", 0) for c in customers
                    ) / len(customers)

                    segment_metrics[segment_name] = {
                        "customer_count": len(customers),
                        "total_revenue": round(total_revenue, 2),
                        "average_order_value": round(avg_order_value, 2),
                        "revenue_percentage": round(
                            total_revenue / sum(revenues) * 100, 2
                        )
                        if sum(revenues) > 0
                        else 0,
                    }

            return {
                "date_range": {"start": start_date, "end": end_date},
                "total_customers": len(customer_data),
                "segments": segment_metrics,
                "insights": self._generate_segmentation_insights(segment_metrics),
            }

        except Exception as e:
            logger.error(f"Customer segmentation analysis failed: {e}")
            return {"error": str(e)}

    async def _product_performance_analysis(
        self,
        date_range: Dict[str, str] = None,
        top_n: int = 10,
        category: str = None,
    ) -> Dict[str, Any]:
        """Analyze product performance including sales, margins, and trends"""
        try:
            start_date, end_date = self._parse_date_range(date_range)

            # Get product sales data
            product_data = await self.sales_repo.get_product_performance(
                start_date=start_date,
                end_date=end_date,
                category=category,
            )

            if not product_data:
                return {"error": "No product data found"}

            # Sort by revenue
            product_data_sorted = sorted(
                product_data, key=lambda x: x.get("revenue", 0), reverse=True
            )

            # Top performers
            top_products = product_data_sorted[:top_n]
            bottom_products = (
                product_data_sorted[-top_n:] if len(product_data_sorted) > top_n else []
            )

            # Calculate overall metrics
            total_revenue = sum(p.get("revenue", 0) for p in product_data)
            total_units = sum(p.get("units_sold", 0) for p in product_data)

            # Analyze product lifecycle
            lifecycle_analysis = {}
            for product in product_data:
                trend = product.get("sales_trend", "stable")
                lifecycle_analysis[product.get("product_id")] = {
                    "stage": self._determine_lifecycle_stage(product),
                    "trend": trend,
                }

            return {
                "date_range": {"start": start_date, "end": end_date},
                "total_products": len(product_data),
                "total_revenue": round(total_revenue, 2),
                "total_units_sold": total_units,
                "top_performers": [
                    {
                        "product_id": p.get("product_id"),
                        "product_name": p.get("product_name"),
                        "revenue": round(p.get("revenue", 0), 2),
                        "units_sold": p.get("units_sold", 0),
                        "revenue_share": round(
                            p.get("revenue", 0) / total_revenue * 100, 2
                        )
                        if total_revenue > 0
                        else 0,
                    }
                    for p in top_products
                ],
                "underperformers": [
                    {
                        "product_id": p.get("product_id"),
                        "product_name": p.get("product_name"),
                        "revenue": round(p.get("revenue", 0), 2),
                        "units_sold": p.get("units_sold", 0),
                    }
                    for p in bottom_products
                ],
                "insights": self._generate_product_insights(
                    product_data_sorted, total_revenue
                ),
            }

        except Exception as e:
            logger.error(f"Product performance analysis failed: {e}")
            return {"error": str(e)}

    def _determine_lifecycle_stage(self, product: Dict[str, Any]) -> str:
        """Determine product lifecycle stage"""
        units_sold = product.get("units_sold", 0)
        revenue = product.get("revenue", 0)
        trend = product.get("sales_trend", "stable")

        if trend == "growing" and units_sold > 100:
            return "growth"
        elif trend == "growing":
            return "introduction"
        elif trend == "stable" and units_sold > 500:
            return "maturity"
        elif trend == "declining":
            return "decline"
        else:
            return "stable"

    async def _seasonality_analysis(
        self,
        date_range: Dict[str, str] = None,
    ) -> Dict[str, Any]:
        """Analyze seasonal patterns and their impact on sales"""
        try:
            # Need at least 12 months for seasonality analysis
            end_date = datetime.now()
            start_date = end_date - timedelta(days=365)

            if date_range:
                start_date, end_date = self._parse_date_range(date_range)

            # Get monthly sales data
            sales_data = await self.sales_repo.get_sales_data(
                start_date=start_date,
                end_date=end_date,
            )

            if not sales_data:
                return {"error": "Insufficient data for seasonality analysis"}

            # Aggregate by month
            monthly_data = defaultdict(lambda: {"revenue": 0, "orders": 0})

            for sale in sales_data:
                sale_date = (
                    datetime.fromisoformat(sale["sale_date"])
                    if isinstance(sale["sale_date"], str)
                    else sale["sale_date"]
                )
                month_key = sale_date.strftime("%m")  # Just month number

                monthly_data[month_key]["revenue"] += sale.get("revenue", 0)
                monthly_data[month_key]["orders"] += 1

            # Calculate monthly averages
            monthly_averages = []
            for month in sorted(monthly_data.keys()):
                monthly_averages.append(
                    {
                        "month": month,
                        "month_name": datetime.strptime(month, "%m").strftime("%B"),
                        "average_revenue": round(monthly_data[month]["revenue"], 2),
                        "average_orders": monthly_data[month]["orders"],
                    }
                )

            # Identify peak and low seasons
            if monthly_averages:
                revenues = [m["average_revenue"] for m in monthly_averages]
                peak_month = monthly_averages[revenues.index(max(revenues))]
                low_month = monthly_averages[revenues.index(min(revenues))]

                avg_revenue = statistics.mean(revenues)
                seasonality_index = (
                    (max(revenues) - min(revenues)) / avg_revenue
                    if avg_revenue > 0
                    else 0
                )

                return {
                    "date_range": {"start": start_date, "end": end_date},
                    "monthly_patterns": monthly_averages,
                    "peak_season": peak_month,
                    "low_season": low_month,
                    "seasonality_strength": round(seasonality_index, 2),
                    "insights": [
                        f"Peak sales occur in {peak_month['month_name']}",
                        f"Lowest sales in {low_month['month_name']}",
                        f"Seasonality index: {seasonality_index:.2f} ({'strong' if seasonality_index > 0.5 else 'moderate' if seasonality_index > 0.3 else 'weak'} seasonal variation)",
                    ],
                }

            return {"error": "Unable to calculate seasonality patterns"}

        except Exception as e:
            logger.error(f"Seasonality analysis failed: {e}")
            return {"error": str(e)}

    async def _predict_sales_forecast(
        self,
        forecast_days: int = None,
        product_id: str = None,
    ) -> Dict[str, Any]:
        """Generate sales forecasts based on historical data and trends"""
        try:
            if not self.enable_predictive_analytics:
                return {"error": "Predictive analytics not enabled"}

            forecast_days = forecast_days or self.forecast_horizon

            # Get historical data (at least 90 days)
            end_date = datetime.now()
            start_date = end_date - timedelta(days=max(90, forecast_days * 2))

            sales_data = await self.sales_repo.get_sales_data(
                start_date=start_date,
                end_date=end_date,
                product_id=product_id,
            )

            if not sales_data or len(sales_data) < 30:
                return {"error": "Insufficient historical data for forecasting"}

            # Aggregate by day
            daily_sales = self._aggregate_sales_by_period(sales_data, "daily")

            if len(daily_sales) < 30:
                return {"error": "Need at least 30 days of data for forecasting"}

            # Simple moving average forecast
            revenues = [d["revenue"] for d in daily_sales[-30:]]  # Last 30 days
            avg_daily_revenue = statistics.mean(revenues)

            # Calculate trend
            trend = (
                (revenues[-1] - revenues[0]) / len(revenues) if revenues[0] != 0 else 0
            )

            # Generate forecast
            forecast = []
            current_forecast = revenues[-1]

            for day in range(1, forecast_days + 1):
                current_forecast = current_forecast * (1 + trend)
                forecast_date = end_date + timedelta(days=day)

                forecast.append(
                    {
                        "date": forecast_date.strftime("%Y-%m-%d"),
                        "forecasted_revenue": round(current_forecast, 2),
                        "confidence": "medium" if day <= 30 else "low",
                    }
                )

            total_forecasted = sum(f["forecasted_revenue"] for f in forecast)

            return {
                "forecast_period_days": forecast_days,
                "historical_period_days": len(daily_sales),
                "average_daily_revenue": round(avg_daily_revenue, 2),
                "trend_rate": round(trend, 4),
                "total_forecasted_revenue": round(total_forecasted, 2),
                "daily_forecast": forecast,
                "methodology": "moving_average_with_trend",
                "confidence_level": "medium",
                "notes": [
                    "Forecast based on 30-day moving average",
                    "Confidence decreases for longer time horizons",
                    "External factors may impact actual results",
                ],
            }

        except Exception as e:
            logger.error(f"Sales forecast failed: {e}")
            return {"error": str(e)}

    async def _calculate_kpis(
        self,
        date_range: Dict[str, str] = None,
    ) -> Dict[str, Any]:
        """Calculate key performance indicators and compare against benchmarks"""
        try:
            start_date, end_date = self._parse_date_range(date_range)

            # Get sales and customer data
            sales_data = await self.sales_repo.get_sales_data(
                start_date=start_date,
                end_date=end_date,
            )

            if not sales_data:
                return {"error": "No data available for KPI calculation"}

            # Calculate KPIs
            total_revenue = sum(s.get("revenue", 0) for s in sales_data)
            total_orders = len(sales_data)
            unique_customers = len(set(s.get("customer_id") for s in sales_data))
            total_units = sum(s.get("quantity", 0) for s in sales_data)

            # Get repeat customer count
            customer_purchases = defaultdict(int)
            for sale in sales_data:
                customer_purchases[sale.get("customer_id")] += 1

            repeat_customers = sum(
                1 for count in customer_purchases.values() if count > 1
            )

            kpis = {
                "total_revenue": round(total_revenue, 2),
                "total_orders": total_orders,
                "unique_customers": unique_customers,
                "total_units_sold": total_units,
                "average_order_value": round(total_revenue / total_orders, 2)
                if total_orders > 0
                else 0,
                "repeat_customer_rate": round(repeat_customers / unique_customers, 2)
                if unique_customers > 0
                else 0,
                "units_per_order": round(total_units / total_orders, 2)
                if total_orders > 0
                else 0,
            }

            # Compare with benchmarks
            benchmark_comparison = {}
            benchmarks = self.benchmarks["industry_averages"]

            if (
                kpis["average_order_value"]
                >= self.benchmarks["excellent_performance"]["average_order_value"]
            ):
                benchmark_comparison["aov_performance"] = "excellent"
            elif kpis["average_order_value"] >= benchmarks["average_order_value"]:
                benchmark_comparison["aov_performance"] = "above_average"
            else:
                benchmark_comparison["aov_performance"] = "below_average"

            if (
                kpis["repeat_customer_rate"]
                >= self.benchmarks["excellent_performance"]["repeat_customer_rate"]
            ):
                benchmark_comparison["retention_performance"] = "excellent"
            elif kpis["repeat_customer_rate"] >= benchmarks["repeat_customer_rate"]:
                benchmark_comparison["retention_performance"] = "above_average"
            else:
                benchmark_comparison["retention_performance"] = "below_average"

            return {
                "date_range": {"start": start_date, "end": end_date},
                "kpis": kpis,
                "benchmark_comparison": benchmark_comparison,
                "performance_summary": self._summarize_kpi_performance(
                    kpis, benchmark_comparison
                ),
            }

        except Exception as e:
            logger.error(f"KPI calculation failed: {e}")
            return {"error": str(e)}

    def _summarize_kpi_performance(
        self, kpis: Dict[str, Any], comparison: Dict[str, Any]
    ) -> List[str]:
        """Generate summary of KPI performance"""
        summary = []

        if comparison.get("aov_performance") == "excellent":
            summary.append(
                f"Average Order Value (${kpis['average_order_value']:.2f}) is excellent"
            )
        elif comparison.get("aov_performance") == "below_average":
            summary.append(f"Average Order Value needs improvement")

        if comparison.get("retention_performance") == "excellent":
            summary.append(
                f"Customer retention ({kpis['repeat_customer_rate']*100:.1f}%) is excellent"
            )
        elif comparison.get("retention_performance") == "below_average":
            summary.append(f"Focus needed on customer retention")

        return summary

    async def _identify_opportunities(
        self,
        date_range: Dict[str, str] = None,
    ) -> Dict[str, Any]:
        """Identify sales opportunities and growth areas"""
        try:
            start_date, end_date = self._parse_date_range(date_range)

            opportunities = []

            # Get various analytics
            kpis = await self._calculate_kpis(date_range)
            product_performance = await self._product_performance_analysis(date_range)
            customer_segments = await self._customer_segmentation_analysis(date_range)

            # Identify opportunities from KPIs
            if not kpis.get("error"):
                aov = kpis["kpis"].get("average_order_value", 0)
                benchmark_aov = self.benchmarks["industry_averages"][
                    "average_order_value"
                ]

                if aov < benchmark_aov:
                    gap = benchmark_aov - aov
                    potential_revenue = gap * kpis["kpis"].get("total_orders", 0)
                    opportunities.append(
                        {
                            "type": "increase_order_value",
                            "priority": "high",
                            "description": "Average order value below industry benchmark",
                            "potential_impact": f"${potential_revenue:.2f} additional revenue",
                            "recommendations": [
                                "Implement upselling strategies",
                                "Create product bundles",
                                "Offer volume discounts",
                            ],
                        }
                    )

            # Identify opportunities from customer segments
            if not customer_segments.get("error"):
                segments = customer_segments.get("segments", {})
                one_time_customers = segments.get("one_time", {}).get(
                    "customer_count", 0
                )
                total_customers = customer_segments.get("total_customers", 1)

                if one_time_customers / total_customers > 0.5:
                    opportunities.append(
                        {
                            "type": "customer_retention",
                            "priority": "high",
                            "description": f"{one_time_customers} one-time customers with retention potential",
                            "potential_impact": "Significant revenue growth through repeat purchases",
                            "recommendations": [
                                "Launch customer loyalty program",
                                "Implement follow-up email campaigns",
                                "Offer first repeat purchase discount",
                            ],
                        }
                    )

            # Identify opportunities from product performance
            if not product_performance.get("error"):
                underperformers = product_performance.get("underperformers", [])
                if len(underperformers) > 5:
                    opportunities.append(
                        {
                            "type": "product_optimization",
                            "priority": "medium",
                            "description": f"{len(underperformers)} underperforming products",
                            "potential_impact": "Improved inventory efficiency and margins",
                            "recommendations": [
                                "Review pricing strategy for underperformers",
                                "Consider discontinuing low-margin products",
                                "Bundle slow-moving items with popular products",
                            ],
                        }
                    )

            return {
                "date_range": {"start": start_date, "end": end_date},
                "opportunities_identified": len(opportunities),
                "opportunities": opportunities,
            }

        except Exception as e:
            logger.error(f"Opportunity identification failed: {e}")
            return {"error": str(e)}

    async def _analyze_sales_funnel(
        self,
        date_range: Dict[str, str] = None,
    ) -> Dict[str, Any]:
        """Analyze sales funnel performance and conversion rates"""
        try:
            start_date, end_date = self._parse_date_range(date_range)

            # Get funnel data from repository
            funnel_data = await self.sales_repo.get_sales_funnel_data(
                start_date=start_date,
                end_date=end_date,
            )

            if not funnel_data:
                return {"error": "No funnel data available"}

            # Calculate conversion rates
            leads = funnel_data.get("leads", 0)
            prospects = funnel_data.get("prospects", 0)
            opportunities = funnel_data.get("opportunities", 0)
            closed_won = funnel_data.get("closed_won", 0)

            funnel_stages = {
                "leads": leads,
                "prospects": prospects,
                "opportunities": opportunities,
                "closed_won": closed_won,
            }

            conversion_rates = {
                "lead_to_prospect": round(prospects / leads, 3) if leads > 0 else 0,
                "prospect_to_opportunity": round(opportunities / prospects, 3)
                if prospects > 0
                else 0,
                "opportunity_to_closed": round(closed_won / opportunities, 3)
                if opportunities > 0
                else 0,
                "overall_conversion": round(closed_won / leads, 3) if leads > 0 else 0,
            }

            # Identify bottlenecks
            bottlenecks = []
            benchmark_conversion = self.benchmarks["industry_averages"][
                "conversion_rate"
            ]

            if conversion_rates["overall_conversion"] < benchmark_conversion:
                bottlenecks.append(
                    {
                        "stage": "overall_funnel",
                        "issue": "Overall conversion rate below industry average",
                        "current_rate": conversion_rates["overall_conversion"],
                        "benchmark": benchmark_conversion,
                    }
                )

            return {
                "date_range": {"start": start_date, "end": end_date},
                "funnel_stages": funnel_stages,
                "conversion_rates": conversion_rates,
                "bottlenecks": bottlenecks,
                "recommendations": self._generate_funnel_recommendations(
                    conversion_rates
                ),
            }

        except Exception as e:
            logger.error(f"Sales funnel analysis failed: {e}")
            return {"error": str(e)}

    def _generate_funnel_recommendations(
        self, conversion_rates: Dict[str, float]
    ) -> List[str]:
        """Generate recommendations for improving funnel performance"""
        recommendations = []

        if conversion_rates["lead_to_prospect"] < 0.3:
            recommendations.append(
                "Improve lead qualification process to increase prospect conversion"
            )

        if conversion_rates["prospect_to_opportunity"] < 0.5:
            recommendations.append(
                "Enhance prospect engagement and nurturing strategies"
            )

        if conversion_rates["opportunity_to_closed"] < 0.4:
            recommendations.append("Focus on closing techniques and objection handling")

        if not recommendations:
            recommendations.append(
                "Funnel performing well - maintain current strategies"
            )

        return recommendations

    def _generate_segmentation_insights(
        self, segment_metrics: Dict[str, Any]
    ) -> List[str]:
        """Generate insights from customer segmentation"""
        insights = []

        high_value = segment_metrics.get("high_value", {})
        if high_value.get("customer_count", 0) > 0:
            insights.append(
                f"Top 20% customers generate {high_value.get('revenue_percentage', 0):.1f}% of revenue"
            )

        one_time = segment_metrics.get("one_time", {})
        if one_time.get("customer_count", 0) > 0:
            insights.append(
                f"{one_time.get('customer_count')} one-time customers represent retention opportunity"
            )

        return insights

    def _generate_product_insights(
        self, products: List[Dict[str, Any]], total_revenue: float
    ) -> List[str]:
        """Generate insights from product performance"""
        insights = []

        if products:
            top_product = products[0]
            top_revenue_share = (
                (top_product.get("revenue", 0) / total_revenue * 100)
                if total_revenue > 0
                else 0
            )

            if top_revenue_share > 30:
                insights.append(
                    f"High revenue concentration: Top product accounts for {top_revenue_share:.1f}% of sales"
                )

            # Check for product diversity
            top_5_revenue = sum(p.get("revenue", 0) for p in products[:5])
            top_5_share = (
                (top_5_revenue / total_revenue * 100) if total_revenue > 0 else 0
            )

            if top_5_share > 80:
                insights.append(
                    "Consider diversifying product portfolio - 80% revenue from top 5 products"
                )

        return insights
