"""Source compatibility entry point for the offline observation tool."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kinet.observations import analyze, encode, main, sha

if __name__ == "__main__":
    main()
