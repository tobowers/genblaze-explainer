import unittest

from app.main import (
    choose_most_specific_candidate,
    identification_prompt,
    normalize_identification,
)


class SubjectScopeTests(unittest.TestCase):
    def test_named_book_stays_a_named_book(self) -> None:
        result = normalize_identification(
            {
                "object_label": "Book",
                "story_subject": "Beloved by Toni Morrison",
                "specific_identity": "Beloved",
                "specificity_level": "named_subject",
                "subject_ladder": [
                    "Beloved by Toni Morrison",
                    "Beloved (novel)",
                    "novels",
                    "books",
                ],
                "scope_reason": "The title and author are readable.",
                "confidence": 0.9,
                "evidence": ["readable title", "readable author"],
                "caveat": "The history of this physical copy is unknown.",
                "search_queries": ["Beloved novel", "Toni Morrison Beloved", "novel history"],
            }
        )

        self.assertEqual(result["story_subject"], "Beloved by Toni Morrison")
        self.assertEqual(result["subject_ladder"][0], "Beloved by Toni Morrison")
        self.assertNotIn("Oprah", result["subject_ladder"])

    def test_credible_variant_beats_broader_high_confidence_vote(self) -> None:
        selected = choose_most_specific_candidate(
            [
                {
                    "result": {
                        "story_subject": "soft-drink cans",
                        "specificity_level": "category",
                        "confidence": 0.96,
                    }
                },
                {
                    "result": {
                        "story_subject": "6 fl oz Coca-Cola steel can",
                        "specificity_level": "variant",
                        "confidence": 0.88,
                    }
                },
            ]
        )

        self.assertEqual(selected["story_subject"], "6 fl oz Coca-Cola steel can")

    def test_prompt_distinguishes_concept_from_physical_provenance(self) -> None:
        prompt = identification_prompt("")

        self.assertIn("most specific conceptual subject", prompt)
        self.assertIn("book-club", prompt)
        self.assertIn("6 fl oz Coca-Cola steel can", prompt)
        self.assertIn("Zooming out is a fallback", prompt)


if __name__ == "__main__":
    unittest.main()
