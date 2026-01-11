#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Performance Test Script
Tests system performance under various loads and scenarios.
"""

import asyncio
import sys
import json
import time
import statistics
from datetime import datetime
from typing import Dict, List, Any, Optional
import logging
from pathlib import Path
import random
import aiohttp
from concurrent.futures import ThreadPoolExecutor

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class PerformanceTester:
    """Performance testing for the multi-agent system"""

    def __init__(self):
        self.base_url = "http://localhost:8000"
        self.results = {}
        self.test_scenarios = {}

        # Load test scenarios
        self._load_test_scenarios()

    def _load_test_scenarios(self):
        """Load performance test scenarios"""
        self.test_scenarios = {
            "health_check": {
                "endpoint": "/health",
                "method": "GET",
                "payload": None,
                "description": "Basic health check endpoint",
            },
            "agent_status": {
                "endpoint": "/api/v1/agents/status",
                "method": "GET",
                "payload": None,
                "description": "Get agent status",
            },
            "sales_inquiry": {
                "endpoint": "/api/v1/sales/inquire",
                "method": "POST",
                "payload": {
                    "message": "I need 100 reams of A4 paper for my office",
                    "customer_id": "CUST-00001",
                    "priority": "normal",
                },
                "description": "Sales inquiry processing",
            },
            "product_search": {
                "endpoint": "/api/v1/products/search",
                "method": "POST",
                "payload": {
                    "query": "recycled paper 80gsm",
                    "category": "Office Paper",
                    "limit": 10,
                },
                "description": "Product search with RAG",
            },
            "quote_request": {
                "endpoint": "/api/v1/sales/quote",
                "method": "POST",
                "payload": {
                    "customer_id": "CUST-00001",
                    "items": [
                        {"sku": "BCP-OFF-0001", "quantity": 50},
                        {"sku": "BCP-OFF-0002", "quantity": 25},
                    ],
                    "urgency": "standard",
                },
                "description": "Quote generation",
            },
            "order_status": {
                "endpoint": "/api/v1/orders/status",
                "method": "POST",
                "payload": {
                    "order_number": "ORD-2024-000001",
                    "customer_id": "CUST-00001",
                },
                "description": "Order status check",
            },
            "multi_agent_workflow": {
                "endpoint": "/api/v1/workflows/execute",
                "method": "POST",
                "payload": {
                    "workflow_type": "sales_process",
                    "input": {
                        "customer_query": "I need paper for a large conference with specific sustainability requirements",
                        "budget": 5000,
                        "deadline": "2024-12-31",
                    },
                },
                "description": "Complex multi-agent workflow",
            },
        }

    async def test_single_request(
        self, scenario_name: str, timeout: int = 30
    ) -> Dict[str, Any]:
        """Test a single request to a specific endpoint"""
        scenario = self.test_scenarios.get(scenario_name)
        if not scenario:
            raise ValueError(f"Unknown scenario: {scenario_name}")

        start_time = time.time()

        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.base_url}{scenario['endpoint']}"

                if scenario["method"] == "GET":
                    async with session.get(
                        url, timeout=aiohttp.ClientTimeout(total=timeout)
                    ) as response:
                        status = response.status
                        response_time = time.time() - start_time

                        if status == 200:
                            data = await response.json()
                        else:
                            data = {"error": f"Status {status}"}

                elif scenario["method"] == "POST":
                    async with session.post(
                        url,
                        json=scenario["payload"],
                        timeout=aiohttp.ClientTimeout(total=timeout),
                    ) as response:
                        status = response.status
                        response_time = time.time() - start_time

                        if status == 200:
                            data = await response.json()
                        else:
                            data = {"error": f"Status {status}"}

                else:
                    raise ValueError(f"Unsupported method: {scenario['method']}")

                return {
                    "scenario": scenario_name,
                    "success": status == 200,
                    "status_code": status,
                    "response_time": response_time,
                    "data": data if status == 200 else None,
                    "error": (
                        None if status == 200 else data.get("error", "Unknown error")
                    ),
                }

        except asyncio.TimeoutError:
            response_time = time.time() - start_time
            return {
                "scenario": scenario_name,
                "success": False,
                "status_code": 408,
                "response_time": response_time,
                "data": None,
                "error": f"Timeout after {response_time:.2f}s",
            }

        except Exception as e:
            response_time = time.time() - start_time
            return {
                "scenario": scenario_name,
                "success": False,
                "status_code": 500,
                "response_time": response_time,
                "data": None,
                "error": str(e),
            }

    async def test_concurrent_requests(
        self,
        scenario_name: str,
        concurrent_users: int = 10,
        requests_per_user: int = 5,
        delay_between_requests: float = 0.1,
    ) -> Dict[str, Any]:
        """Test concurrent requests to simulate multiple users"""
        scenario = self.test_scenarios.get(scenario_name)
        if not scenario:
            raise ValueError(f"Unknown scenario: {scenario_name}")

        logger.info(
            f"Testing {scenario_name} with {concurrent_users} concurrent users, "
            f"{requests_per_user} requests each"
        )

        all_results = []
        start_time = time.time()

        async def user_simulation(user_id: int):
            user_results = []
            for i in range(requests_per_user):
                # Add small random delay between requests
                if delay_between_requests > 0:
                    await asyncio.sleep(
                        delay_between_requests * random.uniform(0.8, 1.2)
                    )

                result = await self.test_single_request(scenario_name)
                result["user_id"] = user_id
                result["request_id"] = i
                user_results.append(result)

            return user_results

        # Create tasks for all users
        tasks = []
        for user_id in range(concurrent_users):
            tasks.append(user_simulation(user_id))

        # Run all user simulations concurrently
        user_results = await asyncio.gather(*tasks)

        # Flatten results
        for ur in user_results:
            all_results.extend(ur)

        total_time = time.time() - start_time
        total_requests = len(all_results)
        successful_requests = sum(1 for r in all_results if r["success"])
        failed_requests = total_requests - successful_requests

        # Calculate statistics
        response_times = [r["response_time"] for r in all_results if r["success"]]

        stats = {
            "min_response_time": min(response_times) if response_times else 0,
            "max_response_time": max(response_times) if response_times else 0,
            "avg_response_time": (
                statistics.mean(response_times) if response_times else 0
            ),
            "median_response_time": (
                statistics.median(response_times) if response_times else 0
            ),
            "p95_response_time": (
                statistics.quantiles(response_times, n=20)[18]
                if len(response_times) >= 20
                else 0
            ),
            "p99_response_time": (
                statistics.quantiles(response_times, n=100)[98]
                if len(response_times) >= 100
                else 0
            ),
        }

        # Calculate throughput
        throughput = total_requests / total_time if total_time > 0 else 0

        # Calculate error rate
        error_rate = failed_requests / total_requests if total_requests > 0 else 0

        return {
            "scenario": scenario_name,
            "concurrent_users": concurrent_users,
            "requests_per_user": requests_per_user,
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "failed_requests": failed_requests,
            "error_rate": error_rate,
            "total_time": total_time,
            "throughput": throughput,
            "throughput_per_second": throughput,
            "statistics": stats,
            "results_sample": all_results[:10],  # Sample of first 10 results
        }

    async def test_load_increasing(
        self,
        scenario_name: str,
        max_concurrent_users: int = 100,
        step_size: int = 10,
        requests_per_user: int = 5,
    ) -> Dict[str, Any]:
        """Test with increasing load to find breaking point"""
        logger.info(
            f"Testing {scenario_name} with increasing load up to {max_concurrent_users} users"
        )

        steps = []
        breaking_point = None

        for concurrent_users in range(step_size, max_concurrent_users + 1, step_size):
            logger.info(f"Testing with {concurrent_users} concurrent users...")

            result = await self.test_concurrent_requests(
                scenario_name=scenario_name,
                concurrent_users=concurrent_users,
                requests_per_user=requests_per_user,
                delay_between_requests=0.05,  # Small delay to avoid overwhelming
            )

            steps.append({"concurrent_users": concurrent_users, "result": result})

            # Check if we've hit a breaking point
            if result["error_rate"] > 0.1:  # 10% error rate threshold
                breaking_point = concurrent_users
                logger.warning(
                    f"Breaking point reached at {concurrent_users} users "
                    f"(error rate: {result['error_rate']:.2%})"
                )
                break

            # Check if response times are degrading significantly
            if len(steps) > 1:
                prev_avg = steps[-2]["result"]["statistics"]["avg_response_time"]
                curr_avg = result["statistics"]["avg_response_time"]

                if curr_avg > prev_avg * 2:  # Response time doubled
                    breaking_point = concurrent_users
                    logger.warning(
                        f"Performance degradation at {concurrent_users} users "
                        f"(response time increased from {prev_avg:.2f}s to {curr_avg:.2f}s)"
                    )
                    break

        return {
            "scenario": scenario_name,
            "max_concurrent_users": max_concurrent_users,
            "step_size": step_size,
            "breaking_point": breaking_point,
            "steps": steps,
            "summary": self._summarize_load_test(steps),
        }

    def _summarize_load_test(self, steps: List[Dict]) -> Dict[str, Any]:
        """Summarize load test results"""
        if not steps:
            return {}

        # Find optimal concurrency (highest throughput with low error rate)
        optimal_step = None
        max_throughput = 0

        for step in steps:
            result = step["result"]
            if result["error_rate"] < 0.05 and result["throughput"] > max_throughput:
                max_throughput = result["throughput"]
                optimal_step = step

        # Calculate performance degradation
        if len(steps) > 1:
            first_step = steps[0]["result"]
            last_step = steps[-1]["result"]

            response_time_increase = (
                last_step["statistics"]["avg_response_time"]
                / first_step["statistics"]["avg_response_time"]
                if first_step["statistics"]["avg_response_time"] > 0
                else 0
            )
        else:
            response_time_increase = 1

        return {
            "optimal_concurrent_users": (
                optimal_step["concurrent_users"] if optimal_step else None
            ),
            "max_throughput": max_throughput,
            "response_time_increase": response_time_increase,
            "steps_tested": len(steps),
        }

    async def test_endurance(
        self,
        scenario_name: str,
        duration_seconds: int = 300,
        concurrent_users: int = 20,
        request_rate: float = 2.0,
    ) -> Dict[str, Any]:
        """Endurance test: sustained load over time"""
        logger.info(
            f"Running endurance test for {scenario_name} for {duration_seconds} seconds"
        )

        start_time = time.time()
        end_time = start_time + duration_seconds

        all_results = []
        time_windows = []

        # Create time windows for analysis
        window_size = 30  # seconds
        num_windows = duration_seconds // window_size

        for i in range(num_windows):
            time_windows.append(
                {
                    "window": i,
                    "start": start_time + i * window_size,
                    "end": start_time + (i + 1) * window_size,
                    "results": [],
                }
            )

        async def worker(worker_id: int):
            worker_results = []
            while time.time() < end_time:
                # Calculate delay based on request rate
                delay = 1.0 / request_rate

                # Add jitter
                delay *= random.uniform(0.8, 1.2)

                await asyncio.sleep(delay)

                # Make request
                result = await self.test_single_request(scenario_name)
                result["worker_id"] = worker_id
                result["timestamp"] = time.time()

                worker_results.append(result)

                # Add to appropriate time window
                for window in time_windows:
                    if window["start"] <= result["timestamp"] < window["end"]:
                        window["results"].append(result)
                        break

            return worker_results

        # Create workers
        tasks = []
        for worker_id in range(concurrent_users):
            tasks.append(worker(worker_id))

        # Run all workers
        worker_results = await asyncio.gather(*tasks)

        # Combine all results
        for wr in worker_results:
            all_results.extend(wr)

        total_requests = len(all_results)
        successful_requests = sum(1 for r in all_results if r["success"])

        # Analyze time windows
        window_analysis = []
        for window in time_windows:
            window_results = window["results"]
            if window_results:
                response_times = [
                    r["response_time"] for r in window_results if r["success"]
                ]
                successful = sum(1 for r in window_results if r["success"])
                total = len(window_results)

                window_analysis.append(
                    {
                        "window": window["window"],
                        "start_time": window["start"],
                        "end_time": window["end"],
                        "requests": total,
                        "successful": successful,
                        "error_rate": (total - successful) / total if total > 0 else 0,
                        "avg_response_time": (
                            statistics.mean(response_times) if response_times else 0
                        ),
                        "throughput": total / window_size,
                    }
                )

        # Check for degradation over time
        degradation_detected = False
        if len(window_analysis) > 3:
            first_half = window_analysis[: len(window_analysis) // 2]
            second_half = window_analysis[len(window_analysis) // 2 :]

            first_avg_response = statistics.mean(
                [w["avg_response_time"] for w in first_half]
            )
            second_avg_response = statistics.mean(
                [w["avg_response_time"] for w in second_half]
            )

            if second_avg_response > first_avg_response * 1.5:  # 50% increase
                degradation_detected = True

        return {
            "scenario": scenario_name,
            "duration_seconds": duration_seconds,
            "concurrent_users": concurrent_users,
            "request_rate": request_rate,
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "error_rate": (
                (total_requests - successful_requests) / total_requests
                if total_requests > 0
                else 0
            ),
            "degradation_detected": degradation_detected,
            "window_analysis": window_analysis,
            "average_throughput": total_requests / duration_seconds,
        }

    async def run_comprehensive_test(
        self, scenarios: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Run comprehensive performance tests"""
        if scenarios is None:
            scenarios = list(self.test_scenarios.keys())

        logger.info(
            f"Running comprehensive performance tests for scenarios: {scenarios}"
        )

        results = {}

        # Test each scenario
        for scenario in scenarios:
            if scenario not in self.test_scenarios:
                logger.warning(f"Skipping unknown scenario: {scenario}")
                continue

            logger.info(f"Testing scenario: {scenario}")

            scenario_results = {}

            # 1. Single request baseline
            logger.info("  Running single request test...")
            single_result = await self.test_single_request(scenario)
            scenario_results["single_request"] = single_result

            # 2. Concurrent requests (normal load)
            logger.info("  Running concurrent requests test...")
            concurrent_result = await self.test_concurrent_requests(
                scenario_name=scenario, concurrent_users=20, requests_per_user=10
            )
            scenario_results["concurrent_requests"] = concurrent_result

            # 3. Load test (find breaking point)
            logger.info("  Running load test...")
            load_result = await self.test_load_increasing(
                scenario_name=scenario, max_concurrent_users=50, step_size=10
            )
            scenario_results["load_test"] = load_result

            # 4. Endurance test (for critical scenarios)
            if scenario in ["sales_inquiry", "multi_agent_workflow"]:
                logger.info("  Running endurance test...")
                endurance_result = await self.test_endurance(
                    scenario_name=scenario,
                    duration_seconds=180,  # 3 minutes for quick test
                    concurrent_users=10,
                    request_rate=1.0,
                )
                scenario_results["endurance_test"] = endurance_result

            results[scenario] = scenario_results

        # Generate summary
        summary = self._generate_summary(results)

        return {
            "timestamp": datetime.now().isoformat(),
            "scenarios_tested": scenarios,
            "results": results,
            "summary": summary,
        }

    def _generate_summary(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a summary of all test results"""
        summary = {
            "total_scenarios": len(results),
            "scenario_summaries": {},
            "overall_health": "good",
            "recommendations": [],
        }

        for scenario_name, scenario_results in results.items():
            # Analyze single request
            single = scenario_results.get("single_request", {})

            # Analyze concurrent requests
            concurrent = scenario_results.get("concurrent_requests", {})

            # Analyze load test
            load = scenario_results.get("load_test", {})

            # Determine scenario health
            health = "good"
            issues = []

            if not single.get("success", False):
                health = "poor"
                issues.append("Single request failed")

            if concurrent.get("error_rate", 0) > 0.05:
                health = "warning" if health != "poor" else "poor"
                issues.append(
                    f"High error rate under load: {concurrent['error_rate']:.2%}"
                )

            if concurrent["statistics"]["avg_response_time"] > 5.0:
                health = "warning" if health != "poor" else "poor"
                issues.append(
                    f"Slow response time: {concurrent['statistics']['avg_response_time']:.2f}s"
                )

            if load.get("breaking_point") and load["breaking_point"] < 30:
                health = "warning" if health != "poor" else "poor"
                issues.append(
                    f"Low breaking point: {load['breaking_point']} concurrent users"
                )

            summary["scenario_summaries"][scenario_name] = {
                "health": health,
                "single_request_success": single.get("success", False),
                "single_response_time": single.get("response_time", 0),
                "concurrent_error_rate": concurrent.get("error_rate", 0),
                "avg_response_time": concurrent["statistics"]["avg_response_time"],
                "throughput": concurrent.get("throughput", 0),
                "breaking_point": load.get("breaking_point"),
                "issues": issues,
            }

            # Add recommendations
            if health == "poor":
                summary["recommendations"].append(
                    f"CRITICAL: Fix {scenario_name} - {', '.join(issues)}"
                )
            elif health == "warning":
                summary["recommendations"].append(
                    f"WARNING: Improve {scenario_name} - {', '.join(issues[:1])}"
                )

        # Determine overall health
        poor_count = sum(
            1 for s in summary["scenario_summaries"].values() if s["health"] == "poor"
        )
        warning_count = sum(
            1
            for s in summary["scenario_summaries"].values()
            if s["health"] == "warning"
        )

        if poor_count > 0:
            summary["overall_health"] = "poor"
        elif warning_count > 0:
            summary["overall_health"] = "warning"

        return summary

    def generate_report(self, results: Dict[str, Any]) -> str:
        """Generate a human-readable performance report"""
        report = []

        report.append("=" * 70)
        report.append("Beaver's Choice Paper Company - Performance Test Report")
        report.append("=" * 70)
        report.append(f"Timestamp: {results.get('timestamp', 'Unknown')}")
        report.append(f"Scenarios Tested: {len(results.get('scenarios_tested', []))}")
        report.append("")

        summary = results.get("summary", {})

        report.append("OVERALL SUMMARY:")
        report.append(f"  Health: {summary.get('overall_health', 'unknown').upper()}")
        report.append("")

        # Scenario details
        for scenario_name, scenario_summary in summary.get(
            "scenario_summaries", {}
        ).items():
            health = scenario_summary["health"]
            health_symbol = (
                "✓" if health == "good" else "⚠" if health == "warning" else "✗"
            )

            report.append(f"{health_symbol} {scenario_name.upper()}:")
            report.append(
                f"  Single Request: {scenario_summary['single_response_time']:.3f}s "
                f"({'success' if scenario_summary['single_request_success'] else 'failed'})"
            )
            report.append(
                f"  Avg Response (20 users): {scenario_summary['avg_response_time']:.3f}s"
            )
            report.append(
                f"  Error Rate: {scenario_summary['concurrent_error_rate']:.2%}"
            )
            report.append(f"  Throughput: {scenario_summary['throughput']:.1f} req/s")

            if scenario_summary.get("breaking_point"):
                report.append(
                    f"  Breaking Point: {scenario_summary['breaking_point']} users"
                )

            if scenario_summary["issues"]:
                report.append(f"  Issues: {', '.join(scenario_summary['issues'])}")

            report.append("")

        # Recommendations
        recommendations = summary.get("recommendations", [])
        if recommendations:
            report.append("RECOMMENDATIONS:")
            for rec in recommendations:
                report.append(f"  • {rec}")
            report.append("")

        # Detailed results available
        report.append("Note: Detailed results are available in the JSON output.")

        return "\n".join(report)


async def main():
    """Main performance test function"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Performance Test"
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Single test command
    single_parser = subparsers.add_parser("single", help="Test a single scenario")
    single_parser.add_argument("scenario", help="Scenario to test")

    # Load test command
    load_parser = subparsers.add_parser("load", help="Run load test")
    load_parser.add_argument("scenario", help="Scenario to test")
    load_parser.add_argument(
        "--users", type=int, default=50, help="Maximum concurrent users"
    )

    # Comprehensive test command
    comprehensive_parser = subparsers.add_parser(
        "comprehensive", help="Run comprehensive tests"
    )
    comprehensive_parser.add_argument(
        "--scenarios", nargs="+", help="Scenarios to test (default: all)"
    )

    # Endurance test command
    endurance_parser = subparsers.add_parser("endurance", help="Run endurance test")
    endurance_parser.add_argument("scenario", help="Scenario to test")
    endurance_parser.add_argument(
        "--duration", type=int, default=300, help="Test duration in seconds"
    )

    # Common arguments
    for subparser in [
        single_parser,
        load_parser,
        comprehensive_parser,
        endurance_parser,
    ]:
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

    tester = PerformanceTester()

    try:
        if args.command == "single":
            result = await tester.test_single_request(args.scenario)
            results = {"single_test": result}

        elif args.command == "load":
            result = await tester.test_load_increasing(
                scenario_name=args.scenario, max_concurrent_users=args.users
            )
            results = {"load_test": result}

        elif args.command == "endurance":
            result = await tester.test_endurance(
                scenario_name=args.scenario, duration_seconds=args.duration
            )
            results = {"endurance_test": result}

        elif args.command == "comprehensive":
            results = await tester.run_comprehensive_test(scenarios=args.scenarios)

        # Output results
        if args.output in ["text", "both"]:
            if args.command == "comprehensive":
                print(tester.generate_report(results))
            else:
                # Simple output for single tests
                print(json.dumps(results, indent=2))

        if args.output in ["json", "both"]:
            print(json.dumps(results, indent=2))

        # Save results if requested
        if args.save:
            with open(args.save, "w") as f:
                json.dump(results, f, indent=2)
            print(f"\nResults saved to: {args.save}")

        return 0

    except Exception as e:
        logger.error(f"Performance test failed: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
