# The YAML subset

`hive-check` and `hive-run` parse YAML with a small built-in parser (`tools/hivelib/miniyaml.py`) so that
they run on a clean machine with no packages. The parser accepts a documented subset and rejects the rest
with a line-numbered error. Anything outside the subset is an error, not a guess.

## Supported

```yaml
# comments (a # preceded by whitespace, outside quotes)
key: value                         # plain scalar
quoted: "a \"quoted\" string"      # double quotes: \n \t \" \\ \/ \uXXXX
single: 'it''s'                    # single quotes: '' for a quote
number: 12                         # integers, floats, 1e3, .nan, .inf, -.inf
flag: true                         # true / false
nothing: null                      # null, ~ or empty
when: 2026-12-02T10:00:00Z         # unquoted timestamp -> a date-time; 2026-12-02 -> a date
nested:
  child: 1
list:
  - item
  - key: value                     # list of mappings
    other: value
same_indent_list:
- a
- b
flow_map: { by: "agent/1.0", at: "2026-06-20T22:53:05Z" }
flow_list: [1, 2, { k: v }]
```

Quoted values always stay strings: `"2026-06-30"` is a string, `2026-06-30` is a date.

## Rejected

Tab indentation, duplicate keys, anchors and aliases (`&x`, `*x`), tags (`!x`), block scalars (`|` and `>`),
multi-line plain scalars, several documents in one file, a top level that does not start at column 0.

Use a quoted single-line string where you would have used a block scalar.

## Frontmatter

A Markdown file may start with a `---` line, a YAML-subset mapping and a closing `---` line. Errors report
the line number in the whole file.

## Why not a full YAML library

The validator must run from a clean clone with no manual steps, and the documents it reads are small and
regular. A strict subset is easier to reason about than a permissive library, and its limits are written
down. The cost is that you cannot use the full language in Hive documents. `tools/tests/testyaml.py` covers
the supported and rejected cases.
