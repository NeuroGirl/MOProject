"""Точка входа: python src/main.py --input data/example_input.json"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from provisioning.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
