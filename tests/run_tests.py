# tests/run_tests.py
#!/usr/bin/env python3
"""Test runner script with different configurations"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def run_tests(test_type, coverage=False, parallel=False, output_dir=None):
    """Run tests with specified configuration"""

    if output_dir is None:
        output_dir = "test-results"

    # Create output directory
    Path(output_dir).mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Base pytest command
    cmd = [
        "pytest",
        f"tests/{test_type}/",
        "-v",
        "--tb=short",
        f"--junitxml={output_dir}/junit_{test_type}_{timestamp}.xml",
    ]

    if coverage:
        cmd.extend(
            [
                "--cov=src",
                f"--cov-report=html:{output_dir}/coverage_{test_type}_{timestamp}",
                f"--cov-report=xml:{output_dir}/coverage_{test_type}_{timestamp}.xml",
            ]
        )

    if parallel:
        cmd.extend(["-n", "auto"])

    # Test type specific markers
    if test_type == "unit":
        cmd.append("-m unit")
    elif test_type == "integration":
        cmd.append("-m integration")
    elif test_type == "e2e":
        cmd.append("-m e2e")
        cmd.append("--timeout=300")  # Longer timeout for E2E tests

    print(f"\nRunning {test_type} tests...")
    print(f"Command: {' '.join(cmd)}\n")

    # Run tests
    result = subprocess.run(cmd, capture_output=True, text=True)

    # Print output
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)

    # Save detailed output
    with open(f"{output_dir}/test_output_{test_type}_{timestamp}.txt", "w") as f:
        f.write(result.stdout)
        if result.stderr:
            f.write("\n\nSTDERR:\n")
            f.write(result.stderr)

    return result.returncode


def generate_test_report(output_dir="test-results"):
    """Generate consolidated test report"""
    import glob

    report = {
        "generated_at": datetime.now().isoformat(),
        "test_runs": [],
        "summary": {
            "total_tests": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "success_rate": 0.0,
        },
    }

    # Find all JUnit XML files
    xml_files = glob.glob(f"{output_dir}/junit_*.xml")

    for xml_file in xml_files:
        # Parse XML and extract metrics (simplified)
        # In production, use xml.etree.ElementTree or junitparser
        test_type = Path(xml_file).stem.split("_")[1]

        # For now, just record file info
        report["test_runs"].append(
            {
                "file": xml_file,
                "type": test_type,
                "size_kb": os.path.getsize(xml_file) / 1024,
            }
        )

    # Save report
    report_file = (
        f"{output_dir}/test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    with open(report_file, "w") as f:
        json.dump(report, f, indent=2)

    print(f"\nTest report saved to: {report_file}")
    return report_file


def main():
    parser = argparse.ArgumentParser(
        description="Run tests for Beaver's Choice Multi-Agent System"
    )
    parser.add_argument(
        "--type",
        choices=["unit", "integration", "e2e", "all"],
        default="unit",
        help="Type of tests to run",
    )
    parser.add_argument(
        "--coverage", action="store_true", help="Generate coverage report"
    )
    parser.add_argument("--parallel", action="store_true", help="Run tests in parallel")
    parser.add_argument(
        "--output-dir", default="test-results", help="Output directory for reports"
    )
    parser.add_argument(
        "--report", action="store_true", help="Generate consolidated test report"
    )

    args = parser.parse_args()

    if args.type == "all":
        test_types = ["unit", "integration", "e2e"]
    else:
        test_types = [args.type]

    exit_codes = []

    for test_type in test_types:
        exit_code = run_tests(
            test_type=test_type,
            coverage=args.coverage,
            parallel=args.parallel,
            output_dir=args.output_dir,
        )
        exit_codes.append(exit_code)

    if args.report:
        generate_test_report(args.output_dir)

    # Return non-zero if any test type failed
    final_exit_code = 0 if all(code == 0 for code in exit_codes) else 1
    sys.exit(final_exit_code)


if __name__ == "__main__":
    main()
