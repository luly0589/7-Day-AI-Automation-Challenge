"""Run a minimal search and Gemini research check without image generation or email."""
# 1. Imports
import tempfile
from pathlib import Path

from newsletter import ROOT, research


# 2. Run the diagnostic
def main():
    """Generate a small sourced edition and report whether the check succeeded."""
    directory = Path(tempfile.mkdtemp(prefix="research-check-", dir=ROOT / ".tmp"))
    try:
        edition = research("NASA Moon Artemis latest updates", "general readers", "English", directory)
        print(f"Research succeeded with {len(edition['sources'])} search sources.")
    finally:
        print(f"Research diagnostic files: {directory}")


# 3. Script entry point
if __name__ == "__main__":
    main()
