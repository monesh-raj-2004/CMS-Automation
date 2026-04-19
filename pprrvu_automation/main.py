"""
CMS PFS Relative Value (PPRRVU) Automation — CLI Entry Point
Run this script to execute the pipeline: python main.py
"""
import sys
import os

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from processor import run_pipeline


def main():
    print()
    print("+" + "=" * 63 + "+")
    print("|   CMS PFS Relative Value (PPRRVU) Automation Pipeline       |")
    print("|   Downloading, extracting, and deduplicating nonQPP data    |")
    print("+" + "=" * 63 + "+")
    print()

    result = run_pipeline()

    if result["status"] == "success":
        print("\n[OK] Pipeline completed successfully!")
    else:
        print(f"\n[ERROR] Pipeline finished with issues: {result.get('message', '')}")
        sys.exit(1)


if __name__ == "__main__":
    main()
