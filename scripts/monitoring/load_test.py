#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Load Test Script
Simulates high user load to test system scalability and resilience.
"""

import asyncio
import sys
import json
import time
import random
from datetime import datetime
from typing import Dict, List, Any, Optional
import logging
from pathlib import Path
import aiohttp
import statistics
from collections import defaultdict

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class LoadTestSimulator:
    """Simulates realistic user load for the multi-agent system"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session = None
        self.user_profiles = self._create_user_profiles()
        self.product_skus = self._load_product_skus()

        # Test scenarios with weights (for random selection)
        self.scenarios = [
            {"type": "product_inquiry", "weight": 0.3},
            {"type": "price_check", "weight": 0.25},
            {"type": "order_status", "weight": 0.15},
            {"type": "quote_request", "weight": 0.2},
            {"type": "technical_support", "weight": 0.1},
        ]

    def _create_user_profiles(self) -> List[Dict[str, Any]]:
        """Create realistic user profiles for simulation"""
        return [
            {
                "id": "user_1",
                "type": "small_business",
                "customer_id": "CUST-00001",
                "behavior": {"patience": 5.0, "frequency": 2.0},
                "typical_queries": [
                    "office paper supplies",
                    "printer paper 80gsm",
                    "recycled paper",
                ],
            },
            {
                "id": "user_2",
                "type": "large_enterprise",
                "customer_id": "CUST-00002",
                "behavior": {"patience": 10.0, "frequency": 0.5},
                "typical_queries": [
                    "bulk paper order",
                    "corporate stationery",
                    "custom printing paper",
                ],
            },
            {
                "id": "user_3",
                "type": "educational",
                "customer_id": "CUST-00003",
                "behavior": {"patience": 8.0, "frequency": 1.0},
                "typical_queries": [
                    "school paper supplies",
                    "construction paper",
                    "art paper bulk",
                ],
            },
            {
                "id": "user_4",
                "type": "government",
                "customer_id": "CUST-00004",
                "behavior": {"patience": 12.0, "frequency": 0.3},
                "typical_queries": [
                    "government contract paper",
                    "secure document paper",
                    "archive quality paper",
                ],
            },
        ]

    def _load_product_skus(self) -> List[str]:
        """Load or generate product SKUs for testing"""
        # In a real system, this would load from a file or database
        return [
            "BCP-OFF-0001",
            "BCP-OFF-0002",
            "BCP-OFF-0003",
            "BCP-PKG-0001",
            "BCP-PKG-0002",
            "BCP-SPC-0001",
            "BCP-SPC-0002",
            "BCP-SPC-0003",
            "BCP-REC-0001",
            "BCP-REC-0002",
            "BCP-IND-0001",
            "BCP-IND-0002",
            "BCP-ART-0001",
            "BCP-ART-0002",
            "BCP-ART-0003",
        ]

    def _select_scenario(self) -> Dict[str, Any]:
        """Select a random scenario based on weights"""
        total_weight = sum(s["weight"] for s in self.scenarios)
        r = random.uniform(0, total_weight)
        cumulative = 0

        for scenario in self.scenarios:
            cumulative += scenario["weight"]
            if r <= cumulative:
                return scenario

        return self.scenarios[0]  # Fallback

    def _generate_query(
        self, user_profile: Dict[str, Any], scenario_type: str
    ) -> Dict[str, Any]:
        """Generate a realistic query based on user profile and scenario"""
        query_templates = {
            "product_inquiry": [
                "I'm looking for {product_type} paper for {use_case}",
                "What {product_type} paper options do you have?",
                "Need recommendations for {product_type} paper",
            ],
            "price_check": [
                "What's the price for {sku}?",
                "How much for {quantity} of {sku}?",
                "Price check for {product_type} paper",
            ],
            "order_status": [
                "Status of order {order_number}",
                "Where is my order {order_number}?",
                "Tracking for order {order_number}",
            ],
            "quote_request": [
                "Need a quote for {quantity} of {sku}",
                "Can you provide a quote for {product_type} paper?",
                "Requesting quote for bulk order",
            ],
            "technical_support": [
                "Having issues with {product_type} paper",
                "Technical question about {sku}",
                "Need support with paper specifications",
            ],
        }

        # Select random template
        templates = query_templates.get(scenario_type, ["General inquiry"])
        template = random.choice(templates)

        # Fill template with realistic data
        product_type = random.choice(
            ["office", "packaging", "specialty", "recycled", "industrial", "art"]
        )
        sku = random.choice(self.product_skus)
        quantity = random.randint(1, 1000)
        order_number = f"ORD-2024-{random.randint(100000, 999999)}"
        use_case = random.choice(
            ["printing", "packaging", "archiving", "presentations", "art projects"]
        )

        query_text = template.format(
            product_type=product_type,
            sku=sku,
            quantity=quantity,
            order_number=order_number,
            use_case=use_case,
        )

        # Add some user-specific context
        if user_profile["type"] in ["large_enterprise", "government"]:
            query_text += " for corporate use"
        elif user_profile["type"] == "educational":
            query_text += " for educational purposes"

        return {
            "message": query_text,
            "customer_id": user_profile["customer_id"],
            "priority": (
                "high"
                if user_profile["type"] in ["large_enterprise", "government"]
                else "normal"
            ),
            "scenario": scenario_type,
            "user_type": user_profile["type"],
        }

    async def _make_api_request(
        self, endpoint: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Make an API request and return timing information"""
        start_time = time.time()

        try:
            if not self.session:
                timeout = aiohttp.ClientTimeout(total=30)
                self.session = aiohttp.ClientSession(timeout=timeout)

            async with self.session.post(
                f"{self.base_url}{endpoint}",
                json=payload,
                headers={"Content-Type": "application/json"},
            ) as response:
                response_time = time.time() - start_time

                if response.status == 200:
                    data = await response.json()
                    return {
                        "success": True,
                        "status_code": response.status,
                        "response_time": response_time,
                        "data": data,
                    }
                else:
                    return {
                        "success": False,
                        "status_code": response.status,
                        "response_time": response_time,
                        "error": f"HTTP {response.status}",
                    }

        except asyncio.TimeoutError:
            response_time = time.time() - start_time
            return {
                "success": False,
                "status_code": 408,
                "response_time": response_time,
                "error": f"Timeout after {response_time:.2f}s",
            }

        except Exception as e:
            response_time = time.time() - start_time
            return {
                "success": False,
                "status_code": 500,
                "response_time": response_time,
                "error": str(e),
            }

    async def simulate_user_session(
        self,
        user_profile: Dict[str, Any],
        session_duration: float = 60.0,
        max_requests: int = 10,
    ) -> Dict[str, Any]:
        """Simulate a complete user session"""
        session_start = time.time()
        session_end = session_start + session_duration

        requests = []
        request_count = 0

        # User thinks for a bit before first request
        await asyncio.sleep(random.uniform(1.0, 3.0))

        while time.time() < session_end and request_count < max_requests:
            # Select scenario and generate query
            scenario = self._select_scenario()
            query = self._generate_query(user_profile, scenario["type"])

            # Make API request
            endpoint = "/api/v1/sales/inquire"
            result = await self._make_api_request(endpoint, query)

            # Add context to result
            result.update(
                {
                    "request_id": request_count,
                    "scenario": scenario["type"],
                    "user_type": user_profile["type"],
                    "query": query["message"][:100],  # First 100 chars
                }
            )

            requests.append(result)
            request_count += 1

            # User thinks before next request (based on user type)
            think_time = random.uniform(
                user_profile["behavior"]["patience"] * 0.5,
                user_profile["behavior"]["patience"] * 1.5,
            )

            # Don't think too long if session is ending
            if time.time() + think_time > session_end:
                break

            await asyncio.sleep(think_time)

        # Calculate session statistics
        successful_requests = sum(1 for r in requests if r["success"])
        response_times = [r["response_time"] for r in requests if r["success"]]

        return {
            "user_id": user_profile["id"],
            "user_type": user_profile["type"],
            "session_duration": time.time() - session_start,
            "total_requests": len(requests),
            "successful_requests": successful_requests,
            "failed_requests": len(requests) - successful_requests,
            "avg_response_time": (
                statistics.mean(response_times) if response_times else 0
            ),
            "min_response_time": min(response_times) if response_times else 0,
            "max_response_time": max(response_times) if response_times else 0,
            "requests": requests,
        }

    async def run_load_test(
        self,
        concurrent_users: int = 50,
        test_duration: float = 300.0,
        ramp_up_time: float = 30.0,
    ) -> Dict[str, Any]:
        """Run a complete load test with multiple concurrent users"""
        logger.info(
            f"Starting load test with {concurrent_users} concurrent users "
            f"for {test_duration} seconds"
        )

        test_start = time.time()
        test_end = test_start + test_duration

        # Distribute users across available profiles
        user_sessions = []
        user_tasks = []

        # Create user sessions
        for user_id in range(concurrent_users):
            # Select user profile (round-robin)
            profile_idx = user_id % len(self.user_profiles)
            user_profile = self.user_profiles[profile_idx].copy()
            user_profile["id"] = f"sim_user_{user_id}"

            # Randomize session start time during ramp-up
            start_delay = random.uniform(0, ramp_up_time)

            user_sessions.append({"profile": user_profile, "start_delay": start_delay})

        # Start user sessions
        async def start_user_session(session_info: Dict[str, Any]):
            # Wait for ramp-up delay
            await asyncio.sleep(session_info["start_delay"])

            # Calculate remaining test time for this user
            remaining_time = test_end - time.time()
            if remaining_time <= 0:
                return None

            # Simulate user session
            return await self.simulate_user_session(
                user_profile=session_info["profile"],
                session_duration=min(remaining_time, 120.0),  # Max 2 min per session
                max_requests=15,
            )

        # Start all user sessions
        tasks = []
        for session_info in user_sessions:
            task = asyncio.create_task(start_user_session(session_info))
            tasks.append(task)

        # Wait for all sessions to complete or test to end
        session_results = []
        for task in asyncio.as_completed(tasks):
            try:
                result = await task
                if result:
                    session_results.append(result)
            except Exception as e:
                logger.error(f"User session failed: {e}")

        # Calculate overall statistics
        total_requests = sum(s["total_requests"] for s in session_results)
        successful_requests = sum(s["successful_requests"] for s in session_results)
        failed_requests = sum(s["failed_requests"] for s in session_results)

        all_response_times = []
        for session in session_results:
            for request in session["requests"]:
                if request["success"]:
                    all_response_times.append(request["response_time"])

        # Group statistics by user type
        stats_by_user_type = defaultdict(
            lambda: {
                "count": 0,
                "total_requests": 0,
                "successful_requests": 0,
                "response_times": [],
            }
        )

        for session in session_results:
            user_type = session["user_type"]
            stats = stats_by_user_type[user_type]
            stats["count"] += 1
            stats["total_requests"] += session["total_requests"]
            stats["successful_requests"] += session["successful_requests"]

            for request in session["requests"]:
                if request["success"]:
                    stats["response_times"].append(request["response_time"])

        # Calculate percentiles
        if all_response_times:
            sorted_times = sorted(all_response_times)
            p50_idx = int(len(sorted_times) * 0.5)
            p90_idx = int(len(sorted_times) * 0.9)
            p95_idx = int(len(sorted_times) * 0.95)
            p99_idx = int(len(sorted_times) * 0.99)

            percentiles = {
                "p50": sorted_times[p50_idx] if p50_idx < len(sorted_times) else 0,
                "p90": sorted_times[p90_idx] if p90_idx < len(sorted_times) else 0,
                "p95": sorted_times[p95_idx] if p95_idx < len(sorted_times) else 0,
                "p99": sorted_times[p99_idx] if p99_idx < len(sorted_times) else 0,
            }
        else:
            percentiles = {}

        # Calculate throughput
        actual_duration = time.time() - test_start
        throughput = total_requests / actual_duration if actual_duration > 0 else 0

        # Determine system health
        error_rate = failed_requests / total_requests if total_requests > 0 else 0

        if error_rate > 0.1:
            health = "poor"
        elif error_rate > 0.05:
            health = "warning"
        else:
            health = "good"

        # Check for slow responses
        if all_response_times:
            avg_response = statistics.mean(all_response_times)
            if avg_response > 10.0:
                health = "poor"
            elif avg_response > 5.0:
                health = "warning" if health != "poor" else "poor"

        return {
            "test_start": datetime.fromtimestamp(test_start).isoformat(),
            "test_end": datetime.fromtimestamp(time.time()).isoformat(),
            "duration": actual_duration,
            "concurrent_users": concurrent_users,
            "total_sessions": len(session_results),
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "failed_requests": failed_requests,
            "error_rate": error_rate,
            "throughput": throughput,
            "health": health,
            "response_time_stats": {
                "average": (
                    statistics.mean(all_response_times) if all_response_times else 0
                ),
                "min": min(all_response_times) if all_response_times else 0,
                "max": max(all_response_times) if all_response_times else 0,
                "percentiles": percentiles,
            },
            "user_type_stats": {
                ut: {
                    "user_count": stats["count"],
                    "request_count": stats["total_requests"],
                    "success_rate": (
                        stats["successful_requests"] / stats["total_requests"]
                        if stats["total_requests"] > 0
                        else 0
                    ),
                    "avg_response_time": (
                        statistics.mean(stats["response_times"])
                        if stats["response_times"]
                        else 0
                    ),
                }
                for ut, stats in stats_by_user_type.items()
            },
            "sample_sessions": session_results[
                :5
            ],  # Include first 5 sessions as sample
        }

    async def run_stress_test(
        self,
        max_concurrent_users: int = 200,
        step_size: int = 20,
        step_duration: float = 60.0,
    ) -> Dict[str, Any]:
        """Run stress test with increasing load"""
        logger.info(f"Starting stress test up to {max_concurrent_users} users")

        steps = []
        breaking_point = None

        for concurrent_users in range(step_size, max_concurrent_users + 1, step_size):
            logger.info(f"Testing with {concurrent_users} concurrent users...")

            step_start = time.time()

            result = await self.run_load_test(
                concurrent_users=concurrent_users,
                test_duration=step_duration,
                ramp_up_time=10.0,
            )

            step_duration_actual = time.time() - step_start

            step_result = {
                "concurrent_users": concurrent_users,
                "duration": step_duration_actual,
                "result": result,
            }

            steps.append(step_result)

            # Check if we've hit a breaking point
            if result["health"] == "poor":
                breaking_point = concurrent_users
                logger.warning(f"Breaking point reached at {concurrent_users} users")
                break

            # Check for significant degradation
            if len(steps) > 1:
                prev_result = steps[-2]["result"]
                curr_result = result

                # If error rate doubled or response time tripled
                if (
                    curr_result["error_rate"] > prev_result["error_rate"] * 2
                    or curr_result["response_time_stats"]["average"]
                    > prev_result["response_time_stats"]["average"] * 3
                ):

                    breaking_point = concurrent_users
                    logger.warning(
                        f"Performance degradation at {concurrent_users} users"
                    )
                    break

        # Analyze results
        analysis = self._analyze_stress_test(steps, breaking_point)

        return {
            "test_type": "stress",
            "max_concurrent_users": max_concurrent_users,
            "step_size": step_size,
            "step_duration": step_duration,
            "breaking_point": breaking_point,
            "steps": steps,
            "analysis": analysis,
        }

    def _analyze_stress_test(
        self, steps: List[Dict], breaking_point: Optional[int]
    ) -> Dict[str, Any]:
        """Analyze stress test results"""
        if not steps:
            return {}

        # Find optimal concurrency
        optimal_step = None
        best_efficiency = 0

        for step in steps:
            result = step["result"]

            # Efficiency score: throughput / (response_time * (1 + error_rate))
            throughput = result["throughput"]
            response_time = result["response_time_stats"]["average"]
            error_rate = result["error_rate"]

            if response_time > 0:
                efficiency = throughput / (response_time * (1 + error_rate))

                if efficiency > best_efficiency:
                    best_efficiency = efficiency
                    optimal_step = step

        # Calculate scalability
        if len(steps) > 1:
            first_step = steps[0]["result"]
            last_good_step = (
                steps[-1]["result"] if breaking_point is None else steps[-2]["result"]
            )

            throughput_scalability = (
                last_good_step["throughput"] / first_step["throughput"]
                if first_step["throughput"] > 0
                else 0
            )

            response_time_degradation = (
                last_good_step["response_time_stats"]["average"]
                / first_step["response_time_stats"]["average"]
                if first_step["response_time_stats"]["average"] > 0
                else 0
            )
        else:
            throughput_scalability = 1
            response_time_degradation = 1

        return {
            "optimal_concurrent_users": (
                optimal_step["concurrent_users"] if optimal_step else None
            ),
            "optimal_throughput": (
                optimal_step["result"]["throughput"] if optimal_step else 0
            ),
            "optimal_response_time": (
                optimal_step["result"]["response_time_stats"]["average"]
                if optimal_step
                else 0
            ),
            "throughput_scalability": throughput_scalability,
            "response_time_degradation": response_time_degradation,
            "max_sustainable_users": (
                breaking_point - 1 if breaking_point else steps[-1]["concurrent_users"]
            ),
            "recommendations": self._generate_recommendations(steps, breaking_point),
        }

    def _generate_recommendations(
        self, steps: List[Dict], breaking_point: Optional[int]
    ) -> List[str]:
        """Generate recommendations based on test results"""
        recommendations = []

        if not steps:
            return ["No test data available"]

        last_step = steps[-1]["result"]

        # Error rate recommendations
        if last_step["error_rate"] > 0.1:
            recommendations.append(
                f"CRITICAL: High error rate ({last_step['error_rate']:.2%}). "
                "Investigate system stability and error handling."
            )
        elif last_step["error_rate"] > 0.05:
            recommendations.append(
                f"WARNING: Elevated error rate ({last_step['error_rate']:.2%}). "
                "Monitor closely and improve error resilience."
            )

        # Response time recommendations
        avg_response = last_step["response_time_stats"]["average"]
        if avg_response > 10.0:
            recommendations.append(
                f"CRITICAL: Slow response times ({avg_response:.2f}s average). "
                "Optimize database queries and API endpoints."
            )
        elif avg_response > 5.0:
            recommendations.append(
                f"WARNING: Response times are high ({avg_response:.2f}s average). "
                "Consider caching and performance optimizations."
            )

        # Throughput recommendations
        if breaking_point:
            recommendations.append(
                f"System breaks at {breaking_point} concurrent users. "
                "Consider horizontal scaling and load balancing."
            )

        # Check specific user types
        for user_type, stats in last_step.get("user_type_stats", {}).items():
            if stats["success_rate"] < 0.9:
                recommendations.append(
                    f"Low success rate for {user_type} users ({stats['success_rate']:.2%}). "
                    "Investigate user type specific issues."
                )

        if not recommendations:
            recommendations.append(
                "System performance is good. Continue monitoring and regular testing."
            )

        return recommendations

    def generate_report(self, results: Dict[str, Any]) -> str:
        """Generate a human-readable load test report"""
        report = []

        report.append("=" * 70)
        report.append("Beaver's Choice Paper Company - Load Test Report")
        report.append("=" * 70)

        test_type = results.get("test_type", "load")

        if test_type == "stress":
            report.append(f"Test Type: Stress Test")
            report.append(f"Max Users Tested: {results.get('max_concurrent_users', 0)}")
            report.append(
                f"Breaking Point: {results.get('breaking_point', 'Not reached')}"
            )
            report.append("")

            analysis = results.get("analysis", {})
            report.append("ANALYSIS:")
            report.append(
                f"  Optimal Concurrency: {analysis.get('optimal_concurrent_users', 'N/A')} users"
            )
            report.append(
                f"  Optimal Throughput: {analysis.get('optimal_throughput', 0):.1f} req/s"
            )
            report.append(
                f"  Max Sustainable Users: {analysis.get('max_sustainable_users', 'N/A')}"
            )
            report.append(
                f"  Throughput Scalability: {analysis.get('throughput_scalability', 0):.2f}x"
            )
            report.append(
                f"  Response Time Degradation: {analysis.get('response_time_degradation', 0):.2f}x"
            )
            report.append("")

            # Step summary
            report.append("STEP SUMMARY:")
            for step in results.get("steps", [])[:5]:  # First 5 steps
                result = step["result"]
                report.append(
                    f"  {step['concurrent_users']} users: "
                    f"{result['throughput']:.1f} req/s, "
                    f"{result['response_time_stats']['average']:.2f}s avg, "
                    f"{result['error_rate']:.2%} errors"
                )

            if len(results.get("steps", [])) > 5:
                report.append(
                    f"  ... and {len(results.get('steps', [])) - 5} more steps"
                )

            report.append("")

        else:
            # Regular load test
            report.append(f"Test Type: Load Test")
            report.append(f"Concurrent Users: {results.get('concurrent_users', 0)}")
            report.append(f"Test Duration: {results.get('duration', 0):.1f}s")
            report.append(f"Total Requests: {results.get('total_requests', 0)}")
            report.append("")

            report.append("PERFORMANCE SUMMARY:")
            report.append(f"  Health: {results.get('health', 'unknown').upper()}")
            report.append(
                f"  Throughput: {results.get('throughput', 0):.1f} requests/second"
            )
            report.append(f"  Error Rate: {results.get('error_rate', 0):.2%}")
            report.append("")

            stats = results.get("response_time_stats", {})
            report.append("RESPONSE TIME STATISTICS:")
            report.append(f"  Average: {stats.get('average', 0):.3f}s")
            report.append(f"  Minimum: {stats.get('min', 0):.3f}s")
            report.append(f"  Maximum: {stats.get('max', 0):.3f}s")

            percentiles = stats.get("percentiles", {})
            if percentiles:
                report.append(f"  50th percentile: {percentiles.get('p50', 0):.3f}s")
                report.append(f"  90th percentile: {percentiles.get('p90', 0):.3f}s")
                report.append(f"  95th percentile: {percentiles.get('p95', 0):.3f}s")
                report.append(f"  99th percentile: {percentiles.get('p99', 0):.3f}s")

            report.append("")

        # Recommendations
        recommendations = []
        if test_type == "stress":
            recommendations = results.get("analysis", {}).get("recommendations", [])
        elif results.get("health") == "poor":
            recommendations = [
                "CRITICAL: System performance is poor under load. "
                "Immediate investigation required."
            ]
        elif results.get("health") == "warning":
            recommendations = [
                "WARNING: System showing signs of strain. "
                "Monitor closely and consider optimizations."
            ]

        if recommendations:
            report.append("RECOMMENDATIONS:")
            for rec in recommendations:
                report.append(f"  • {rec}")
            report.append("")

        report.append(
            "Note: Detailed results and session samples available in JSON output."
        )

        return "\n".join(report)


async def main():
    """Main load test function"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Load Test"
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Load test command
    load_parser = subparsers.add_parser("load", help="Run standard load test")
    load_parser.add_argument(
        "--users", type=int, default=50, help="Number of concurrent users"
    )
    load_parser.add_argument(
        "--duration", type=float, default=300.0, help="Test duration in seconds"
    )

    # Stress test command
    stress_parser = subparsers.add_parser("stress", help="Run stress test")
    stress_parser.add_argument(
        "--max-users", type=int, default=200, help="Maximum concurrent users"
    )
    stress_parser.add_argument(
        "--step-size", type=int, default=20, help="Users increment per step"
    )
    stress_parser.add_argument(
        "--step-duration", type=float, default=60.0, help="Duration per step in seconds"
    )

    # Common arguments
    for subparser in [load_parser, stress_parser]:
        subparser.add_argument(
            "--base-url",
            default="http://localhost:8000",
            help="Base URL of the application",
        )
        subparser.add_argument(
            "--output",
            choices=["json", "text", "both"],
            default="text",
            help="Output format",
        )
        subparser.add_argument("--save", metavar="FILE", help="Save results to file")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    simulator = LoadTestSimulator(base_url=args.base_url)

    try:
        if args.command == "load":
            results = await simulator.run_load_test(
                concurrent_users=args.users, test_duration=args.duration
            )

        elif args.command == "stress":
            results = await simulator.run_stress_test(
                max_concurrent_users=args.max_users,
                step_size=args.step_size,
                step_duration=args.step_duration,
            )

        # Output results
        if args.output in ["text", "both"]:
            print(simulator.generate_report(results))

        if args.output in ["json", "both"]:
            print(json.dumps(results, indent=2))

        # Save results if requested
        if args.save:
            with open(args.save, "w") as f:
                json.dump(results, f, indent=2)
            print(f"\nResults saved to: {args.save}")

        # Return appropriate exit code based on health
        health = results.get("health", "unknown")
        if health == "poor":
            return 1
        elif health == "warning":
            return 2
        else:
            return 0

    except Exception as e:
        logger.error(f"Load test failed: {e}")
        import traceback

        traceback.print_exc()
        return 1

    finally:
        # Clean up session
        if simulator.session:
            await simulator.session.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
