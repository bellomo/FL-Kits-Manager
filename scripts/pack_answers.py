"""Writes flkm/fantasy/data/answers.zip, the web's answers that come with the app, from a folder of kept answers:

.venv\\Scripts\\python scripts\\pack_answers.py <folder>\\brands_cache
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from flkm.fantasy import answers  # noqa: E402

if __name__ == "__main__":
    file = answers.pack(Path(sys.argv[1]), answers.SHIPPED)
    print(f"{file}: {file.stat().st_size / 1e6:.1f} MB, {len(answers.Ready(file).names)} answers")
