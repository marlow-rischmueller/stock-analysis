"""Entry point: `python -m research.ui [--api-url URL] [--port 8501]`."""

import subprocess
import sys

from .launcher import LaunchError, build_launch


def main(argv: list[str]) -> int:
    try:
        launch = build_launch(argv)
    except LaunchError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    return subprocess.run(launch.command, env=launch.env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
