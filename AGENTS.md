# AGENTS.md

Repository: `3d-video-automation`

## Purpose
Blender Python pipelines, Three.js interactive product showcases, 3D commercial studio code, and video generation/editing automation scripts.

## Directory Map
- `3d-commercial-studio/` (510 files)
- `blender-scripts/five-socks-washer-ad/` (59 files)
- `blender-scripts/single-tub-washer-demo/` (41 files)
- `blender-scripts/pedal-kart-3d/` (12 files)
- `blender-scripts/twin-tub-story/` (234 files)
- `blender-scripts/twin-tub-washer-demo/` (73 files)
- `blender-scripts/pulsator-07kg-ad/` (56 files)
- `blender-scripts/pulsator-07kg-ecommerce/` (39 files)
- `threejs-product-showcase/` (63 files)
- `blender-scripts/shoe-washer-v5/` (44 files)
- `blender-scripts/drum-washer-60s-demo/` (30 files)
- `t990-flow-rebuild/` (19 files)
- `video-pipeline-scripts/` (102 files)

## Guidelines for AI Agents
1. **Environment Variables**: Read required keys from `.env.example`. Never hardcode secrets, tokens, IP addresses, or personal emails in committed code.
2. **Modular Invocation**: Inspect each module's `README.md`, `package.json`, `requirements.txt`, or main entry script before executing.
3. **Sanitization Boundary**: This repo contains source code, schemas, templates, and documentation only. Large media, 3D CAD assets, and business data files live outside Git.
