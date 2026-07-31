import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import main


class StoryDirectoryTests(unittest.TestCase):
    def test_hidden_legacy_story_stays_out_of_public_directory(self) -> None:
        hidden_id = next(iter(main.HIDDEN_DIRECTORY_STORY_IDS))
        visible_id = "judge-ready-story"

        def write_story(root: Path, story_id: str, title: str) -> None:
            directory = root / story_id
            directory.mkdir()
            (directory / "story.json").write_text(
                json.dumps(
                    {
                        "id": story_id,
                        "title": title,
                        "dek": "A finished story.",
                        "category": "Object",
                        "era": "Contemporary",
                        "created_at": "2026-07-31T12:00:00+00:00",
                        "photo_url": f"/generated/{story_id}/source.jpg",
                        "visual_plates": [],
                        "identification": {"confidence": 0.95},
                    }
                ),
                encoding="utf-8",
            )

        with tempfile.TemporaryDirectory() as directory:
            generated = Path(directory)
            write_story(generated, hidden_id, "Hidden legacy story")
            write_story(generated, visible_id, "Judge-ready story")

            with patch.object(main, "GENERATED", generated):
                stories = main.list_stories()["stories"]

        self.assertEqual([story["id"] for story in stories], [visible_id])


if __name__ == "__main__":
    unittest.main()
