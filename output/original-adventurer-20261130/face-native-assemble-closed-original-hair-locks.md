# Exact Blender transfer of Tarin’s three closed hair locks

Use `ckpt_127` at SHA-256 `0ee5c1fcd6c637c5983365be4f83c6cae91d3118890a5a5ff86512d0fb2f149f` through the existing native OpenCode character sculpting and Blender MCP workflow. The requested submission is an exact transfer of the already tested Blender geometry. Load `face-native-c127-baked-closed-hair-lock-controls.json` with Python in Blender using `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c127-baked-closed-hair-lock-controls.json'`. Verify its SHA-256 `3281ba9ba42389b57bcab4e746e2fbccf8a1ac565e8513bd86be85b266c58bd7` and parse with `json.loads`. If the file or digest is unavailable, raise a useful error before modifying anything. Do not synthesize alternative hair geometry. These arrays represent the original Tarin sculpt rebuilt as three separate nonintersecting locks.

The only scoped objects are `SM_Hair_CrownRoll`, `SM_Hair_BrowRoll` and `SM_Hair_NapeRoll`. The matching key in the JSON for each object contains:

```text
vertices_local_m = 2030 XYZ rows expressed in original object local metres.
polygons = 2080 face index rows in the proven orientation.
loop_uv = 8216 UV rows in the exact mesh face loop order.
nearest_previous_vertices = 2030 integers indexing the original native mesh.
baked_rebuild_uses_legacy_modifiers_dormant = original modifier names, captured modes, and viewport/render status.
```

For each object, cache its original mesh data, material slots, existing active UV name, and vertex groups. Create a new `bpy.data.meshes.new` mesh and use `from_pydata` with the literal nested arrays. Add the prior material slots and existing UV layer name, write every UV, and use smooth shading. Assign it to the same object with its transform, parent, and collections preserved. Transfer any weights from the listed original vertex IDs. Preserve the original mesh data with a fake user. For exactly the two listed legacy modifiers on each object, keep the modifier object and set `show_viewport=False` and `show_render=False` on the new saved revision. The replacement surfaces are fully modeled and closed. The old fairing subdivision and underside solidify otherwise generate folded duplicate surfaces on this already closed mesh. Do not apply or delete them. The existing cropped scalp, optics, body and wardrobe remain unchanged and protected. The fixed nine rendered comparisons go to three new independent GPT-6.2 Sol reviewers. See `face-native-c127-baked-closed-hair-lock-selection.json` for the actual Blender diagnostic and silhouette fit.
