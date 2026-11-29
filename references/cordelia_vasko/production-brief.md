# Cordelia Vasko production brief

Cordelia Vasko is a stylized adult human character for an engine-neutral desktop game benchmark. Qwen authored the original design. ImageGen illustrated it as a two-dimensional reference. The approved asset uses a 1.70 m scale, floor pivot, neutral A-pose, up to 60,000 triangles, and up to 1K textures where texture maps are needed. The release target is an editable Blender asset, plus GLB with idle, walk, and run animations. [Original design](design.json) · [Reference provenance](provenance.json) · [Turnaround](turnaround.png)

## Reference analysis

The first three panels show front, right side, and back, aligned to the same crown and sole heights. The last panel is a head-and-shoulders enlargement. Use the front and rear projections for width and breaks at the neck, sleeves, apron hem, and boots. Use the right profile for sagittal depth and hair projection. The visible head including hair is approximately one seventh to one eighth of the figure height. The primary shapes are the compact hair mass, a fitted torso, the apron with a straight mid-thigh hem, tapered trousers, and low work boots.

The head has rounded ears and angular jaw and cheek contours. Keep the braided band close to the cranium and preserve a distinct swept top volume from the face close-up. The art shows short ends from the centered apron knot. Use the pictured ends and keep them flush to the apron. The design palette includes teal `#1E474F`, oatmeal `#D9C7A3`, saddle tan `#A8763F`, dark walnut `#4A382B`, charcoal `#2C2C31`, and auburn copper `#8B4A28`.

Use the harness's standardized front, rear, side and three-quarter cameras with matched framing and evidence hashes. Use clay for the shape gate and look development renders for material QA. The image shows fairly even lighting, with shading that reveals contour. Measurements are approximate and the producer derives the construction plan from the supplied images.

## Production routing

- Start with `blender-director`, `character-artist`, `stylized-style`, and the reference-image workflow. Verify the approved CC0 base and start an isolated Blender MCP scene.
- Use `sculpting`, `retopology`, `hair-groom`, `cloth-sim`, and `qa-review` as their respective phases become eligible. This fitted costume needs wearable surface construction and deformation checks. It has no loose cloth simulation deliverable.
- Follow with `uv-workflow`, `materials`, `rigging`, `animation`, `rendering`, and `export-pipeline` as the gates permit. Environment, prop, engine-specific, and VFX workflows are outside the asset brief.

The OpenCode producer operates in isolated sessions with tool discovery disabled. The harness supplies the selected skill guidance and records execution evidence. Blender MCP discovery, scene changes, checkpoints, render evidence and independent review are required along the production path.
