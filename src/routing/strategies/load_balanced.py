# src/routing/strategies/load_balanced.py
import statistics
from collections import defaultdict
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.schemas import AgentRole
from src.routing.core.route import Route

logger = get_logger(__name__)


class LoadBalancedStrategy:
    """Load-balanced routing strategy"""

    def __init__(self):
        self.agent_performance = defaultdict(list)
        self.load_thresholds = self._load_thresholds()
        self.performance_window = 100  # Track last 100 performances

    def _load_thresholds(self) -> Dict[str, int]:
        """Load thresholds for load balancing"""
        return {"light_load": 5, "medium_load": 10, "heavy_load": 15, "overloaded": 20}

    async def select_routes(
        self,
        candidate_routes: List[Route],
        agent_load: Dict[AgentRole, int],
        context: Any,
    ) -> List[Route]:
        """
        Select routes with load balancing considerations
        """
        if not candidate_routes:
            return []

        # Group candidates by load level
        candidates_by_load = self._group_by_load_level(candidate_routes, agent_load)

        # Prefer lightly loaded agents
        selected_routes = []

        # Try light load agents first
        if candidates_by_load["light"]:
            selected_routes.extend(
                await self._select_from_load_group(
                    candidates_by_load["light"], "light", context
                )
            )

        # If not enough, try medium load
        if len(selected_routes) < 2 and candidates_by_load["medium"]:
            additional = await self._select_from_load_group(
                candidates_by_load["medium"], "medium", context
            )
            selected_routes.extend(additional[: 2 - len(selected_routes)])

        # If still not enough, consider heavy load (with caution)
        if len(selected_routes) < 1 and candidates_by_load["heavy"]:
            additional = await self._select_from_load_group(
                candidates_by_load["heavy"], "heavy", context
            )
            selected_routes.extend(additional[:1])

        # Sort by load (lightest first)
        selected_routes.sort(key=lambda r: agent_load.get(r.agent_role, 0))

        # Update performance tracking
        await self._update_performance_tracking(selected_routes, agent_load)

        logger.debug(f"Load-balanced selected {len(selected_routes)} routes")
        return selected_routes

    def _group_by_load_level(
        self, candidate_routes: List[Route], agent_load: Dict[AgentRole, int]
    ) -> Dict[str, List[Route]]:
        """Group candidate routes by load level"""
        groups = {"light": [], "medium": [], "heavy": [], "overloaded": []}

        for route in candidate_routes:
            load = agent_load.get(route.agent_role, 0)

            if load <= self.load_thresholds["light_load"]:
                groups["light"].append(route)
            elif load <= self.load_thresholds["medium_load"]:
                groups["medium"].append(route)
            elif load <= self.load_thresholds["heavy_load"]:
                groups["heavy"].append(route)
            else:
                groups["overloaded"].append(route)

        return groups

    async def _select_from_load_group(
        self, routes: List[Route], load_level: str, context: Any
    ) -> List[Route]:
        """Select routes from a specific load group"""
        if not routes:
            return []

        # Score routes within this load group
        scored_routes = []
        for route in routes:
            score = await self._calculate_load_aware_score(route, load_level, context)
            scored_routes.append((score, route))

        # Sort by score (descending)
        scored_routes.sort(key=lambda x: x[0], reverse=True)

        # Select top routes
        max_from_group = self._get_max_from_group(load_level)
        selected = [route for score, route in scored_routes[:max_from_group]]

        return selected

    async def _calculate_load_aware_score(
        self, route: Route, load_level: str, context: Any
    ) -> float:
        """Calculate score with load awareness"""
        base_score = route.confidence

        # Load level adjustments
        load_adjustments = {
            "light": 0.2,  # Bonus for light load
            "medium": 0.0,  # No adjustment
            "heavy": -0.1,  # Penalty for heavy load
            "overloaded": -0.3,  # Significant penalty
        }

        base_score += load_adjustments.get(load_level, 0.0)

        # Performance history adjustment
        perf_score = await self._get_performance_score(route.agent_role)
        base_score += perf_score * 0.1

        # Priority adjustment
        if hasattr(context, "priority") and context.priority >= 4:
            # For high priority, prefer reliable agents over lightly loaded ones
            base_score += perf_score * 0.2
            base_score -= load_adjustments.get(load_level, 0) * 0.5

        return max(0.0, min(1.0, base_score))

    async def _get_performance_score(self, agent_role: AgentRole) -> float:
        """Get performance score for an agent role"""
        performances = self.agent_performance.get(agent_role, [])

        if not performances:
            return 0.7  # Default score

        # Calculate average performance
        return statistics.mean(performances[-self.performance_window :])

    def _get_max_from_group(self, load_level: str) -> int:
        """Get maximum number of routes to select from a load group"""
        limits = {
            "light": 3,
            "medium": 2,
            "heavy": 1,
            "overloaded": 0,  # Don't select from overloaded
        }

        return limits.get(load_level, 1)

    async def _update_performance_tracking(
        self, selected_routes: List[Route], agent_load: Dict[AgentRole, int]
    ):
        """Update performance tracking for selected routes"""
        # This would normally be updated based on actual performance metrics
        # For now, simulate based on load levels

        for route in selected_routes:
            load = agent_load.get(route.agent_role, 0)

            # Simulate performance metric (higher load = lower performance)
            if load <= self.load_thresholds["light_load"]:
                performance = 0.9
            elif load <= self.load_thresholds["medium_load"]:
                performance = 0.8
            elif load <= self.load_thresholds["heavy_load"]:
                performance = 0.7
            else:
                performance = 0.6

            # Add to performance history
            self.agent_performance[route.agent_role].append(performance)

            # Keep history size limited
            if len(self.agent_performance[route.agent_role]) > self.performance_window:
                self.agent_performance[route.agent_role] = self.agent_performance[
                    route.agent_role
                ][-self.performance_window :]

    def get_load_stats(self) -> Dict[str, Any]:
        """Get load balancing statistics"""
        stats = {
            "load_thresholds": self.load_thresholds,
            "performance_window": self.performance_window,
            "agent_performance": {},
        }

        for agent_role, performances in self.agent_performance.items():
            if performances:
                stats["agent_performance"][agent_role.value] = {
                    "average": statistics.mean(performances),
                    "std_dev": (
                        statistics.stdev(performances) if len(performances) > 1 else 0
                    ),
                    "sample_size": len(performances),
                }

        return stats

    def get_recommended_threshold_adjustments(self) -> List[Dict[str, Any]]:
        """Get recommended threshold adjustments based on performance"""
        recommendations = []

        for agent_role, performances in self.agent_performance.items():
            if len(performances) < 50:
                continue

            avg_performance = statistics.mean(performances)

            if avg_performance < 0.7:
                recommendations.append(
                    {
                        "agent_role": agent_role.value,
                        "issue": "Low performance",
                        "recommendation": "Consider lowering load threshold",
                        "current_avg_performance": avg_performance,
                        "priority": "high",
                    }
                )
            elif avg_performance > 0.9:
                recommendations.append(
                    {
                        "agent_role": agent_role.value,
                        "issue": "High performance with current load",
                        "recommendation": "Consider increasing load threshold",
                        "current_avg_performance": avg_performance,
                        "priority": "low",
                    }
                )

        return recommendations
