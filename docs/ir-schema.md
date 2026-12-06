# Intermediate model (IR) — schema v1.0

The IR is the contract between parsers, the agent and backends. It is defined with pydantic in
`src/mastercad/core/ir.py`; the generated JSON Schema is [`schema.json`](schema.json)
(regenerate with `mastercad schema > docs/schema.json`).

Units: millimetres and degrees.

## Part

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `name` | string | part name |
| `units` | `"mm"` | only millimetres in v1 |
| `material` | string or null | free text |
| `parameters` | `{name: number}` | named dimensions; names are identifiers (`hole_d`, `thickness`) |
| `features` | list | applied in order; the first must add material |
| `source`, `notes` | string, list | provenance and parser remarks |

Numeric feature values can be a number or a `"$name"` reference to `parameters`.

## Sketch

| Field | Type | Meaning |
|---|---|---|
| `plane` | `"XY"`, `"XZ"`, `"YZ"` | base plane |
| `offset` | number / `"$p"` | plane offset along its normal |
| `loops` | list of loops | closed contours; nested loops become holes |
| `constraints` | list | stored for constraint-aware backends (not enforced yet) |

A **loop** is either a single `circle` or a chain of `line` / `arc` entities where each entity starts where the
previous one ends (tolerance 0.001 mm).

```json
{"type": "line",   "start": [0, 0], "end": [100, 0]}
{"type": "arc",    "center": [90, 10], "start": [90, 0], "end": [100, 10], "ccw": true}
{"type": "circle", "center": [50, 25], "radius": 5}
```

## Features

### extrude
```json
{"type": "extrude", "id": "base", "operation": "add", "distance": "$thickness",
 "direction": "normal", "sketch": {...}}
```
* `operation`: `add` or `cut`
* `distance`: number, `"$param"` or `"through"` (cuts through everything, both directions)
* `direction`: `normal`, `reverse` or `symmetric`

### revolve
```json
{"type": "revolve", "id": "body", "operation": "add", "angle": 360,
 "axis_start": [0, 0], "axis_end": [1, 0], "sketch": {...}}
```
The axis is given in sketch coordinates and must lie in the sketch plane.

## Versioning

Additive changes (new optional fields, new feature types) bump the minor version (`1.1`).
Breaking changes bump the major version and come with a migration function in `mastercad.core`.
