"""Local explicit entry point for the EXP009 configuration."""

import sys

from qwen_swe_trajectory_generation import main


sys.argv = [
    sys.argv[0],
    "--run",
    "--max-tasks",
    "29",
    "--max-turns",
    "100",
    "--max-tool-calls",
    "28",
    "--task-time-limit-seconds",
    "600",
    "--command-timeout-seconds",
    "240",
    "--request-timeout-seconds",
    "90",
    "--max-output-tokens",
    "16384",
    "--output-dir",
    "/kaggle/working/exp009",
]
main()
