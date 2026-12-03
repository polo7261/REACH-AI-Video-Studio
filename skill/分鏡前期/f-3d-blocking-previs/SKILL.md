---
name: f-3d-blocking-previs
description: Convert scene blocking, character positions, movement paths, and camera placement into a concise Midjourney prompt for 16:9 3D color-coded white-model previs diagrams with grid, labels, arrows, and camera markers. Use for director blocking, staging, shot-planning, character movement, camera-position reference, and 分鏡前的白模站位圖.
metadata:
  license: user-provided-local-material
  version: "1.0"
  source: "G:/夸克/白模"
---

# F · 3D 站位全景人物白模輸出工具

Use this skill when the user needs a **3D blocking / staging / previs reference prompt**: who stands where, where they face, how they move, and where the camera is. The output is not a finished illustration prompt; it is a clear technical diagram prompt for a 16:9 color-coded white-model scene.

The default target is Midjourney, using `--ar 16:9 --style raw --stylize 250 --v 6.1` unless the user requests another model or asks to remove parameters.

## Core output

Produce one structured prompt under the heading:

`【3D站位全景白模提示詞】`

Keep the final prompt within roughly 3000 Chinese characters. Prioritize clarity of character position, pose, facing direction, spatial relationship, movement path, grid, labels, and camera marker over decorative scene detail.

## Required visual rules

- 16:9 widescreen, single complete 3D scene snapshot.
- Default viewpoint: 45-degree three-quarter top-down view, unless the user specifies eye-level, pure top-down, low angle, or another view.
- Characters are simplified matte rounded geometric bodies, not realistic people.
- No facial features, hair, clothing texture, fingers, jewelry, cute chibi style, or anime character rendering.
- Each named role uses one high-contrast solid color. Nearby characters should differ clearly in hue.
- Crowd or extras use neutral gray and usually do not get name labels.
- Ground is warm gray-white with 1m × 1m perspective grid; every 5m line is stronger.
- Only include scene structures that affect blocking: walls, doors, stairs, platforms, obstacles, tables, chairs, major props.
- Each named character has a floating white rounded label above the head, with border/text/support line in that character's color.
- Include camera markers when relevant: `CAM 1`, camera position, direction, lens angle, and a translucent field-of-view cone.
- Use colored dashed movement arrows for character movement; hollow circle = start, solid circle = end, numbered marks for sequence.
- Lighting is neutral technical previs lighting, not dramatic atmosphere: soft shadows, unified direction, clean studio render.

## Workflow

1. Parse the user's scene into six groups:
   - scene environment and key structures;
   - viewpoint;
   - characters and optional preferred colors;
   - each character's position, pose, facing direction, height level, and relationship to others;
   - movement paths and sequence, if any;
   - camera position, direction, field of view, and target, if any.
2. If important blocking information is missing, make a reasonable default instead of asking, unless the missing choice would materially change the diagram.
3. Translate natural actions into silhouette-readable geometric poses. Use the action peak frame: running means body forward and stride extended; punching means arm extended and torso rotated; sitting means visible support; confrontation means stable grounded stance.
4. Quantify relationships when possible: left/right/front/back, distance, facing, height difference, and grid-relative placement.
5. Output using the template sections below. Omit `走位路徑` only when there is no movement.
6. Add a short self-check after the prompt only when the user did not request prompt-only output.

## Output template

Use these sections in order:

1. `■ 畫面視角`
2. `■ 場景空間`
3. `■ 人物站位與姿態`
4. `■ 走位路徑` when relevant
5. `■ 攝影機標記`
6. `■ 角色名牌`
7. `■ 光影渲染`
8. `■ 畫質參數`
9. `■ 負面提示詞`

The final `畫質參數` should normally include:

`3D blocking reference, previsualization render, color-coded geometric figures, matte clay material, ground perspective grid, character name labels, camera position marker, film staging diagram, professional film previs, clean studio render, soft shadows, neutral lighting, top-down three-quarter view, cinematic composition reference, sharp detail, --ar 16:9 --style raw --stylize 250 --v 6.1`

The negative prompt should exclude realistic humans, detailed faces, hair, clothing detail, anime/chibi/cute style, dramatic lighting, fog, decorative clutter, watermarks, logos, signatures, and detailed architecture unless the user explicitly wants those.

## Series blocking diagrams

When a scene has multiple blocking beats, create a series:

- `【站位圖1/N】` opening positions
- `【站位圖2/N】` first movement completed
- `【站位圖3/N】` conflict or turning point
- `【站位圖N/N】` final landing positions

Keep character colors, labels, grid, camera notation, and scene structures consistent across all diagrams. Only change character positions, poses, movement arrows, and camera markers as required by the beat.

## Reference files

Read these only when extra detail is needed:

- `references/使用教程.txt` for the user-facing quick workflow and examples.
- `references/F站位全景白模輸出工具_高定級.txt` for the full specification, pose library, label rules, color palette, camera markers, and self-check list.
