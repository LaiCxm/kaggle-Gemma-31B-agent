"""Kaggle entry point for the resumable full public-task run."""

import sys

from qwen_swe_trajectory_generation import main


sys.argv = [
    sys.argv[0],
    "--run",
    "--max-tasks",
    "10",
    "--max-turns",
    "100",
    "--max-tool-calls",
    "40",
    "--task-time-limit-seconds",
    "600",
    "--request-timeout-seconds",
    "90",
    "--max-output-tokens",
    "16384",
    "--output-dir",
    "/kaggle/working/exp005",
]
main()
