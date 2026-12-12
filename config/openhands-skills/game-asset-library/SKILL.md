---
name: "game-asset-library"
description: Use when finding, downloading, licensing, indexing, or reusing assets shared between Unity and Unreal projects.
---

# Shared Game Asset Library

The persistent asset vault is mounted read-only to agents at `/game-assets` and is writable only by its MCP service. Search it before creating placeholder geometry or downloading duplicates. Its manifest is canonical metadata; Qdrant contains semantic vectors. Search uses VLM-generated image captions embedded with the local BGE text model when a preview is available, with lexical fallback when vector services are unavailable.

## MCP workflow

1. Call `game_asset_library_status` and `search_game_assets` with what is visible/needed, the target engine, and useful style/format terms. If a result has `preview_path`, inspect that image with the file-edit image-view tool before choosing it.
2. For new Poly Haven assets, use `search_polyhaven_assets`, inspect the exact result with `inspect_polyhaven_asset`, and download only a selected file using its exact returned file path. For ambientCG, use `search_ambientcg_assets`, inspect the exact asset and variants with `inspect_ambientcg_asset`, and select a bounded resolution/format with `download_ambientcg_asset`. Both importers record CC0 provenance, checksums, and previews.
3. For other providers, use a direct public source URL only after confirming the exact asset page and license. `import_asset_from_url` requires provider, asset title/category, exact license name and URL, attribution, and a filename. Unknown or site-wide “mixed” license claims are rejected. The downloader is restricted to HTTPS asset-source domains and a configured size limit. Use `import_local_asset` to copy an authored asset from the mounted workspace or Unity project into the vault; it also requires license/attribution metadata and never moves/deletes the project original.
4. Inspect the result with `get_game_asset`; retain license and source URL in the game's `ThirdPartyNotices`/credits. Do not alter/delete the shared original. Do not bulk-prefetch or download large sets; select only assets that serve the design pillars.
5. Use `copy_asset_to_project` for a verified project import; it accepts only project roots mounted in the service, keeps Unity copies under `Assets/ThirdParty/`, Unreal copies under `Content/ThirdParty/`, and writes an item-level license notice in `ThirdPartyNotices/GameAssetVault/`. For ZIP packs, set `extract_zip=true`; the importer rejects code/executable files and unsafe paths. Then let the engine import and validate scale, materials, collisions and references. Keep originals in the vault. Treat engine-generated import caches as project-local and regenerate per engine/version.

## Preferred open sources

Search only assets appropriate to the game and check exact item terms every time:

- Poly Haven: models, HDRIs, textures; CC0 assets; the public API requires a clear “Powered by Poly Haven” credit when using the live API.
- ambientCG: PBR materials and textures; the current library license is CC0 1.0 Universal. Keep the individual asset page and format in the catalog.
- Kenney: UI, 2D, 3D, audio; keep pack license/readme.
- OpenGameArt: broad assets; licenses and attribution vary by item.
- Sketchfab: 3D models; download and reuse rights vary by item.
- Quaternius: characters, vehicles, buildings; verify the specific pack terms.
- Poly Pizza: low-poly models; verify each creator/license.
- Freesound: sound; check commercial use, attribution, and derivative restrictions per sound.
- Mixamo: animation; follow Adobe's current license terms and redistribution limits.
- OpenStreetMap: geographic data; observe ODbL attribution/share-alike obligations where they apply.
- NASA 3D Resources: spacecraft/science models; check item-specific third-party terms, credits, and trademarks.

Never infer an asset license from its host site name. Don't spend money, accept paid trials, or fetch user-gated content without the user requesting it. The repository's default vault path is small and persistent; 1.5 TB is only an optional capacity budget, not a preallocation or download target.
