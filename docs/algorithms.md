# Choosing an algorithm

There is no single best method for every image. Compare faces, lettering,
diagonals, thin circuitry, and transparent edges at a matched display size.

| Method | Behavior | Common tradeoff |
| --- | --- | --- |
| Pixelpure | Exact colored vector rectangles | Scalable, but preserves square pixels |
| Plain scale | Changes SVG viewport dimensions, preserving vector geometry | Adds no detail; pixel shapes stay blocky |
| Nearest-neighbor | Repeats pixels into larger blocks | Exact palette, visible stair steps |
| Bicubic | Blends neighborhoods | Softer edges, possible blur |
| Lanczos | Sharper interpolation filter | Can ring around high-contrast edges |
| Scale2x/4x | Neighborhood rules copy existing colors | Reshapes corners without adding palette colors |
| HQ2x/4x | HQx pattern-table blending | Smoother contours, changed colors/details |
| xBRZ | Rule-based edge-aware pixel-art scaling | Can simplify tiny features |
| Smooth | VTracer color regions and spline fitting | May distort lettering or narrow shapes |
| Depixelization | Kopf–Lischinski similarity graph and splines | True vector regions, slower for complex inputs |

SVG is a container for geometry, not a promise of extra detail. An SVG made from
pixel squares is still pixel art. An interpolated image written as SVG rectangles
is still a resampled pixel grid. Only tracing/depixelization reconstruct curves.

Generated text is preserved by pixelpure, including errors. Tracing cannot infer
correct spelling. For card production, generate artwork without text, then add
proper vector lettering in the layout stage. This app does not edit typography.

For transparent images inspect both light and dark backgrounds. Some scalers
blend alpha, so the shape may change slightly at its boundary. JPEG has no alpha
and introduces compression artifacts; PNG originals are preferable.

`detail` trace uses VTracer filter 0, 8-bit color precision, layer difference 0.
`soft` uses filter 4, 6-bit color precision, layer difference 16. Both use spline
mode, stacked regions and no extra simplification. `--pre-scale 3 --preset soft`
reproduces bicubic enlargement before tracing; it retains input logical size.

Depixelization uses libdepixelize's `splines` method with curve weight 1,
islands weight 5, sparse pixel multiplier 1 and radius 4. Optimization defaults
off; enabling it adds randomized relaxation work. There is a 180-second backend
timeout. GPU/AI restoration and Real-ESRGAN are not included.

Sources, pinned backend versions and licenses are in [Third-party notices](../THIRD_PARTY.md).
