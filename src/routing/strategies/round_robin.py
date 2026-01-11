# src/routing/strategies/__init__.py
"""
Routing strategies for agent selection
"""

import random
from collections import defaultdict

# src/routing/strategies/round_robin.py
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.schemas import AgentRole
from src.routing.core.route import Route

logger = get_logger(__name__)


class RoundRobinStrategy:
    """Round-robin routing strategy for load balancing"""

    def __init__(self):
        self.agent_selection_count: Dict[AgentRole, int] = defaultdict(int)
        self.last_selected: Dict[AgentRole, int] = {}
        self.rotation_index = 0

    async def select_routes(
        self,
        candidate_routes: List[Route],
        agent_load: Dict[AgentRole, int],
        context: Any,
    ) -> List[Route]:
        """
        Select routes using round-robin strategy
        """
        if not candidate_routes:
            return []

        # Group routes by agent role
        routes_by_role: Dict[AgentRole, List[Route]] = defaultdict(list)
        for route in candidate_routes:
            routes_by_role[route.agent_role].append(route)

        # Apply round-robin selection
        selected_routes = []

        # If we need to select multiple agents
        if len(candidate_routes) > 1:
            # Sort agent roles by last selection time
            sorted_roles = sorted(
                routes_by_role.keys(), key=lambda role: self.last_selected.get(role, 0)
            )

            # Select one route from each role in round-robin order
            for agent_role in sorted_roles:
                if routes_by_role[agent_role]:
                    # Take the highest confidence route for this role
                    best_route = max(
                        routes_by_role[agent_role], key=lambda r: r.confidence
                    )
                    selected_routes.append(best_route)

                    # Update selection tracking
                    self.agent_selection_count[agent_role] += 1
                    self.last_selected[agent_role] = self.rotation_index
                    self.rotation_index += 1

                    # Limit number of selected routes
                    if len(selected_routes) >= 3:  # Max 3 agents in parallel
                        break
        else:
            # Single route available
            selected_routes = candidate_routes

        # Consider load balancing
        selected_routes = await self._apply_load_balancing(selected_routes, agent_load)

        logger.debug(f"Round-robin selected {len(selected_routes)} routes")
        return selected_routes

    async def _apply_load_balancing(
        self, selected_routes: List[Route], agent_load: Dict[AgentRole, int]
    ) -> List[Route]:
        """
        Apply load balancing to selected routes by filtering out overloaded agents
        and adjusting route priorities based on current agent load.
        """
        if not selected_routes or len(selected_routes) <= 1:
            return selected_routes

        # Define load thresholds
        OVERLOAD_THRESHOLD = 10
        HIGH_LOAD_THRESHOLD = 5

        # Sort routes by agent load (ascending) and confidence (descending)
        routes_with_load = [
            (route, agent_load.get(route.agent_role, 0)) for route in selected_routes
        ]

        # Filter out severely overloaded agents if alternatives exist
        acceptable_routes = [
            (route, load)
            for route, load in routes_with_load
            if load < OVERLOAD_THRESHOLD
        ]

        # If all agents are overloaded, keep them but with warnings
        if not acceptable_routes:
            logger.warning("All candidate agents are overloaded, proceeding anyway")
            acceptable_routes = routes_with_load

        # Sort by load (ascending), then by confidence (descending)
        acceptable_routes.sort(key=lambda x: (x[1], -x[0].confidence))

        # Build balanced route list with adjustments
        balanced_routes = []
        for route, load in acceptable_routes:
            # Create a copy to avoid modifying original
            adjusted_route = route

            # Adjust based on load level
            if load >= OVERLOAD_THRESHOLD:
                adjusted_route.estimated_processing_time *= 2.0
                adjusted_route.reason += " (agent severely overloaded)"
                logger.warning(
                    f"Agent {route.agent_role.value} is severely overloaded (load: {load})"
                )
            elif load >= HIGH_LOAD_THRESHOLD:
                adjusted_route.estimated_processing_time *= 1.3
                adjusted_route.reason += " (agent under high load)"
                logger.debug(
                    f"Agent {route.agent_role.value} under high load (load: {load})"
                )

            balanced_routes.append(adjusted_route)

        logger.debug(
            f"Load balancing: selected {len(balanced_routes)} routes "
            f"(filtered {len(selected_routes) - len(balanced_routes)} overloaded)"
        )

        return balanced_routes

    def get_selection_stats(self) -> Dict[str, Any]:
        """Get round-robin selection statistics"""
        total_selections = sum(self.agent_selection_count.values())

        if total_selections == 0:
            return {"total_selections": 0}

        stats = {
            "total_selections": total_selections,
            "agent_distribution": {
                agent_role.value: count
                for agent_role, count in self.agent_selection_count.items()
            },
            "distribution_percentage": {
                agent_role.value: (count / total_selections * 100)
                for agent_role, count in self.agent_selection_count.items()
            },
            "current_rotation_index": self.rotation_index,
        }

        return stats

    def reset_counts(self):
        """Reset selection counts (useful for testing or periodic reset)"""
        self.agent_selection_count.clear()
        self.last_selected.clear()
        self.rotation_index = 0
        logger.info("RoundRobinStrategy counts reset")
