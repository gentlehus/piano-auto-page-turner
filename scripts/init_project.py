#!/usr/bin/env python3
"""Initialize the project structure."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent


def create_dir(path: str):
    """Create directory if not exists."""
    full_path = PROJECT_ROOT / path
    full_path.mkdir(parents=True, exist_ok=True)
    print(f"✓ Created {path}/")


def main():
    """Create all project directories."""
    dirs = [
        "data/scores",
        "data/midi",
        "data/cache",
        "data/temp",
        "frontend/public",
        "backend/logs",
        "scripts",
        "tests",
    ]

    for d in dirs:
        create_dir(d)

    # Create placeholder files
    placeholder = PROJECT_ROOT / "data" / ".gitkeep"
    placeholder.touch()

    print("\n✓ Project structure initialized")


if __name__ == "__main__":
    main()