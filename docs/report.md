# JSON contract · schema 1

Run `repometer --format json`. The JSON object is written to stdout on exit 0
or 1. On exit 2, consume stderr instead. No timestamps, usernames or absolute
checkout paths are added. Paths are repository-relative; they can still reveal
private information. Invalid UTF-8 Git path bytes use Python surrogateescape
and are serialized with ASCII escapes.

| Key | Type | Meaning |
| --- | --- | --- |
| `schema` | integer | 1 |
| `ok` | boolean | Every check passed, true for an empty checks array |
| `current` | summary | Current index or selected revision |
| `comparison` | object or null | Present as an object only with a base |
| `largest` | ranking | Largest regular files |
| `checks` | array | One record per enabled budget |

A summary has integer fields `bytes`, `files`, `excluded`, `symlinks` and
`submodules`. Exclusions are evaluated first. A ranking is an array of
`{"path":"a.txt","bytes":5}` entries sorted by descending bytes and then
ascending decoded path. The top limit applies independently to each ranking.

Each check has `metric` (flag name with underscores and no leading dashes),
`actual`, `limit`, `ok`, and `path`. Units are bytes except for `max_files`.
The path identifies the worst file for per-path checks, or is null if no
candidate exists or the check covers the entire tree.

A comparison has `base` (summary), `added_files`, `removed_files`, `net_bytes`,
`growth_bytes`, `saved_bytes`, `largest_growth` and `largest_savings`. Both
rankings contain **absolute change magnitudes**, not final file sizes.

~~~text
net_bytes = current.bytes - base.bytes = growth_bytes - saved_bytes
current.files - base.files = added_files - removed_files
~~~

Only net_bytes (and the actual measurement of max_growth) can be negative.
Consumers should tolerate new keys within schema 1. A breaking semantic change
requires a new schema version.
