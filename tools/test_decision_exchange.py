"""Offline replay regressions. Only synthetic roles and text."""
import unittest
from decision_exchange import Conflict, concurrence, distance_vote, probe, strands_tail


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.labels = {"one": "Nia", "two": "Tamsin"}
        self.row = Conflict("x", ("one", "two"), "y", "one")
        self.case = {"direct": ["Nia", "Tamsin"], "ordered": ["one", "two"],
                     "clue": "one", "window": '<X>"Stop!"</X>\n\n"Why?"\n\n<Y>"The ice!"</Y>'}

    def choose(self, **args):
        options = dict(blocked=False, current=None, scores={"one": .9}, labels=self.labels)
        options.update(args)
        return self.row.suggest(**options)

    def test_adjacent_interlocutor_is_subtracted(self):
        self.assertEqual(distance_vote({-2: ["two", "one"], 1: ["two"]}), "one")

    def test_two_anchors_can_disagree(self):
        self.assertIsNone(distance_vote({-2: ["one"], 2: ["two"]}))

    def test_no_carry_from_distant_scene(self):
        self.assertIsNone(distance_vote({-3: ["one"]}))

    def test_exclude_self_witness(self):
        self.row = Conflict("x", ("one", "two"), "x", "one")
        self.assertIsNone(self.choose())

    def test_score_is_for_this_role(self):
        self.assertIsNone(self.choose(scores={"two": 1}))
        self.assertEqual(self.choose(), "one")

    def test_not_allowed_to_replace_first_guess(self):
        self.assertIsNone(self.choose(current="two"))

    def test_low_or_corrupt_score(self):
        for score in (None, False, True, .899, float("nan"), 1.1):
            with self.subTest(score=score):
                self.assertIsNone(self.choose(scores={"one": score}))

    def test_blocked_input(self):
        self.assertIsNone(self.choose(blocked=True))

    def test_overlapping_names_are_not_an_alias_license(self):
        self.labels["two"] = "NIA Cross"
        self.assertIsNone(self.choose(disjoint_names=True))
        self.labels["two"] = "Niall"
        self.assertEqual(self.choose(disjoint_names=True), "one")

    def test_punctuation_is_part_of_the_reading(self):
        self.assertTrue(strands_tail('Why "there"?', 11))
        self.assertFalse(strands_tail('Why "there?"', 12))
        self.assertFalse(strands_tail('"Yes" and no.', 5))

    def test_relation_does_not_get_the_candidate_menu(self):
        self.assertNotIn("Nia", str(probe(self.case, "link")))

    def test_order_control(self):
        original = probe(self.case, "name")
        swapped = probe(self.case, "swap")
        self.assertEqual(original[0][1], swapped[0][1])
        self.assertEqual(original[1], swapped[1])
        self.assertNotEqual(original[0][0], swapped[0][0])

    def test_third_speaker_and_abstention(self):
        for link, name in (("different", "B"), ("same", "neither"), ("unknown", "A"), ("same", "B")):
            self.assertIsNone(concurrence(self.case, link, name))
        self.assertEqual(concurrence(self.case, "same", "A"), "one")


if __name__ == "__main__":
    unittest.main()
