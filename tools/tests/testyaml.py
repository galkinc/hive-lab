"""Tests for the YAML-subset parser. Run: python3 -m unittest discover -s tools/tests -p "test*.py"."""

import datetime as dt
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from hivelib import miniyaml  # noqa: E402
from hivelib.miniyaml import YamlError, loads, split_frontmatter  # noqa: E402


class ScalarTests(unittest.TestCase):
    def test_scalar_types(self):
        data = loads(
            "a: 1\nb: -2\nc: 1.5\nd: true\ne: False\nf: null\ng: ~\nh:\ni: plain words here\n"
            "j: .nan\nk: .inf\nl: -.inf\nm: 1e3\n"
        )
        self.assertEqual(data["a"], 1)
        self.assertEqual(data["b"], -2)
        self.assertEqual(data["c"], 1.5)
        self.assertIs(data["d"], True)
        self.assertIs(data["e"], False)
        self.assertIsNone(data["f"])
        self.assertIsNone(data["g"])
        self.assertIsNone(data["h"])
        self.assertEqual(data["i"], "plain words here")
        self.assertTrue(math.isnan(data["j"]))
        self.assertEqual(data["k"], math.inf)
        self.assertEqual(data["l"], -math.inf)
        self.assertEqual(data["m"], 1000.0)

    def test_quoted_strings_stay_strings(self):
        data = loads('a: "12"\nb: \'true\'\nc: "2026-06-30"\nd: "say \\"hi\\"\\n"\ne: \'it\'\'s\'\n')
        self.assertEqual(data["a"], "12")
        self.assertEqual(data["b"], "true")
        self.assertEqual(data["c"], "2026-06-30")
        self.assertEqual(data["d"], 'say "hi"\n')
        self.assertEqual(data["e"], "it's")

    def test_unicode_escape(self):
        self.assertEqual(loads('a: "caf\\u00e9"')["a"], "caf\u00e9")

    def test_timestamps(self):
        data = loads(
            "d: 2026-06-30\nt: 2026-06-30T14:00:00Z\no: 2026-06-30T14:00:00+02:00\nn: 2026-06-30T14:00:00\n"
            "f: 2026-06-30T14:00:00.250Z\nbad: 2026-13-45\n"
        )
        self.assertEqual(data["d"], dt.date(2026, 6, 30))
        self.assertEqual(data["t"], dt.datetime(2026, 6, 30, 14, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(data["o"].utcoffset(), dt.timedelta(hours=2))
        self.assertIsNone(data["n"].tzinfo)
        self.assertEqual(data["f"].microsecond, 250000)
        self.assertEqual(data["bad"], "2026-13-45")

    def test_parse_timestamp_helper(self):
        self.assertIsNone(miniyaml.parse_timestamp("tomorrow"))
        self.assertEqual(miniyaml.parse_timestamp("2026-01-02"), dt.date(2026, 1, 2))

    def test_comments(self):
        data = loads("# header\na: 1  # trailing\nb: \"x # not a comment\"\nc: http://host/a#frag\n")
        self.assertEqual(data["a"], 1)
        self.assertEqual(data["b"], "x # not a comment")
        self.assertEqual(data["c"], "http://host/a#frag")

    def test_apostrophe_in_plain_scalar(self):
        self.assertEqual(loads("a: don't stop # comment")["a"], "don't stop")


class StructureTests(unittest.TestCase):
    def test_nested_maps_and_lists(self):
        data = loads(
            "proposal:\n  hypothesis: h\n  budget:\n    agent_hours: 2\n    human_minutes: 0\n"
            "  stop_rule:\n    - \"a -> b\"\n    - c -> d\nafter: 1\n"
        )
        self.assertEqual(data["proposal"]["budget"], {"agent_hours": 2, "human_minutes": 0})
        self.assertEqual(data["proposal"]["stop_rule"], ["a -> b", "c -> d"])
        self.assertEqual(data["after"], 1)

    def test_list_at_same_indent_as_key(self):
        data = loads("items:\n- a\n- b\nnext: 1\n")
        self.assertEqual(data, {"items": ["a", "b"], "next": 1})

    def test_list_of_mappings(self):
        data = loads("dod:\n  - field: hypothesis\n    result: PASS\n  - field: budget\n    result: FAIL\n")
        self.assertEqual(data["dod"], [{"field": "hypothesis", "result": "PASS"}, {"field": "budget", "result": "FAIL"}])

    def test_flow_collections(self):
        data = loads(
            'a: {x: 1, y: "two", z: [1, 2, {k: v}]}\nb: []\nc: {}\n'
            'generated: { by: agent/1.0, at: "2026-06-20T22:53:05Z" }\n'
            "verified:\n  - { by: \"human:ann\", at: 2026-06-25T09:00:00Z }\n"
        )
        self.assertEqual(data["a"]["z"][2], {"k": "v"})
        self.assertEqual(data["b"], [])
        self.assertEqual(data["c"], {})
        self.assertEqual(data["generated"]["by"], "agent/1.0")
        self.assertEqual(data["verified"][0]["by"], "human:ann")

    def test_nested_list_of_lists_and_empty_item(self):
        data = loads("a:\n  -\n    - 1\n    - 2\n  - x\n")
        self.assertEqual(data["a"], [[1, 2], "x"])

    def test_empty_document(self):
        self.assertIsNone(loads(""))
        self.assertIsNone(loads("# only a comment\n"))

    def test_quoted_key(self):
        self.assertEqual(loads('"a b": 1\n')["a b"], 1)


class ErrorTests(unittest.TestCase):
    def assert_error(self, text, line, fragment):
        with self.assertRaises(YamlError) as ctx:
            loads(text)
        self.assertEqual(ctx.exception.line, line, str(ctx.exception))
        self.assertIn(fragment, ctx.exception.message)

    def test_tab_indentation(self):
        self.assert_error("a:\n\tb: 1\n", 2, "tabs")

    def test_duplicate_key(self):
        self.assert_error("a: 1\nb: 2\na: 3\n", 3, "duplicate key")

    def test_duplicate_key_in_flow_map(self):
        self.assert_error("a: {x: 1, x: 2}\n", 1, "duplicate key")

    def test_block_scalar_rejected(self):
        self.assert_error("a: |\n  text\n", 1, "block scalars")

    def test_anchor_rejected(self):
        self.assert_error("a: &x 1\n", 1, "anchors")

    def test_alias_rejected(self):
        self.assert_error("a: *x\n", 1, "anchors")

    def test_unterminated_quote(self):
        self.assert_error('a: "oops\n', 1, "unterminated")

    def test_unterminated_flow(self):
        self.assert_error("a: [1, 2\n", 1, "unterminated")

    def test_bad_indentation(self):
        self.assert_error("a: 1\n  b: 2\n", 2, "unexpected indentation")

    def test_not_a_mapping_entry(self):
        self.assert_error("a: 1\njust text\n", 2, "key: value")

    def test_document_marker_inside(self):
        self.assert_error("a: 1\n---\nb: 2\n", 2, "document markers")

    def test_garbage_after_value(self):
        self.assert_error('a: "x" y\n', 1, "unexpected text")

    def test_error_line_is_offset_by_first_line(self):
        with self.assertRaises(YamlError) as ctx:
            loads("a: 1\na: 2\n", first_line=10)
        self.assertEqual(ctx.exception.line, 11)


class FrontmatterTests(unittest.TestCase):
    def test_split(self):
        meta, body, first = split_frontmatter("---\ntype: Note\nstale_after: 2026-09-23\n---\n# Title\ntext\n")
        self.assertEqual(meta["type"], "Note")
        self.assertEqual(meta["stale_after"], dt.date(2026, 9, 23))
        self.assertTrue(body.startswith("# Title"))
        self.assertEqual(first, 5)

    def test_no_frontmatter(self):
        meta, body, first = split_frontmatter("# Title\n")
        self.assertIsNone(meta)
        self.assertEqual(first, 1)

    def test_empty_frontmatter(self):
        meta, _, _ = split_frontmatter("---\n---\nbody\n")
        self.assertEqual(meta, {})

    def test_unterminated(self):
        with self.assertRaises(YamlError):
            split_frontmatter("---\na: 1\nbody\n")

    def test_error_line_numbers_refer_to_file(self):
        with self.assertRaises(YamlError) as ctx:
            split_frontmatter("---\na: 1\na: 2\n---\nbody\n")
        self.assertEqual(ctx.exception.line, 3)

    def test_non_mapping_frontmatter(self):
        with self.assertRaises(YamlError):
            split_frontmatter("---\n- a\n- b\n---\n")


if __name__ == "__main__":
    unittest.main()
