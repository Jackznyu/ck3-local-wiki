"""Incremental DDS-to-WebP converter for CK3 icons and illustrations."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


class AssetExporter:
    """Converts referenced CK3 `.dds` textures into lightweight `.webp` files with incremental caching."""

    def __init__(self, game_dir: Path, assets_out_dir: Path, mod_dirs: Optional[List[Path]] = None) -> None:
        self.roots = list(reversed(mod_dirs or [])) + [game_dir]  # mods override vanilla
        self.out_dir = assets_out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._cache: Dict[str, Optional[str]] = {}
        self.converted_count = 0
        self.cached_count = 0
        self.failed_count = 0

    def _find_file(self, rel_path: str) -> Optional[Path]:
        norm = rel_path.replace("\\", "/").lstrip("/")
        for root in self.roots:
            cand = root / norm
            if cand.exists() and cand.is_file():
                return cand
        return None

    def export_dds(
        self,
        rel_path: Optional[str],
        category: str,
        max_size: Tuple[int, int] = (128, 128),
        slug: Optional[str] = None,
        tint_dark_mask: bool = False,
    ) -> Optional[str]:
        """Convert a CK3 relative `.dds` path to `/assets/<category>/<name>.webp`."""
        if not HAS_PIL or not rel_path:
            return None

        cache_key = f"{category}|{rel_path}|{max_size[0]}x{max_size[1]}|{slug or ''}|t{int(tint_dark_mask)}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        src = self._find_file(rel_path)
        if src is None:
            self._cache[cache_key] = None
            return None

        sub_dir = self.out_dir / category
        sub_dir.mkdir(parents=True, exist_ok=True)

        tint_sfx = "_g" if tint_dark_mask else ""
        if slug:
            safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in slug)
            fname = f"{safe}{tint_sfx}.webp"
        else:
            stem = "".join(c if c.isalnum() or c in "_-" else "_" for c in src.stem)
            h = hashlib.md5(rel_path.lower().encode("utf-8")).hexdigest()[:8]
            fname = f"{stem}_{h}{tint_sfx}.webp"

        dst = sub_dir / fname
        url = f"/assets/{category}/{fname}"

        # Incremental skip if dst exists and is newer than src
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            self.cached_count += 1
            self._cache[cache_key] = url
            return url

        try:
            with Image.open(src) as img:
                if img.mode not in ("RGBA", "RGB"):
                    img = img.convert("RGBA")
                elif tint_dark_mask and img.mode != "RGBA":
                    img = img.convert("RGBA")
                if tint_dark_mask and img.mode == "RGBA":
                    # CK3 building type_icons are mostly pure-black (0,0,0) alpha masks;
                    # tint pure-dark silhouettes to warm antique gold while leaving colored icons intact.
                    rgba = img.copy()
                    data = list(rgba.getdata())
                    max_rgb = max((max(r, g, b) for r, g, b, a in data if a > 64), default=255)
                    if max_rgb <= 35:
                        rgba.putdata([(226, 200, 142, a) if a > 0 else (0, 0, 0, 0) for (_, _, _, a) in data])
                        img = rgba
                img.thumbnail(max_size, Image.Resampling.LANCZOS)
                img.save(dst, format="WEBP", quality=82, method=4)
            self.converted_count += 1
            self._cache[cache_key] = url
            return url
        except Exception:
            self.failed_count += 1
            self._cache[cache_key] = None
            return None

    def export_first_match(
        self,
        candidates: List[str],
        category: str,
        max_size: Tuple[int, int] = (96, 96),
        slug: Optional[str] = None,
        tint_dark_mask: bool = False,
    ) -> Optional[str]:
        for rel in candidates:
            url = self.export_dds(rel, category, max_size=max_size, slug=slug, tint_dark_mask=tint_dark_mask)
            if url:
                return url
        return None

    def export_tradition_medallion(
        self,
        trad_id: str,
        bg_layer: Optional[str],
        item_file: Optional[str],
    ) -> Optional[str]:
        """Composite a CK3 cultural tradition badge (layer 0 background + layer 4 item) into a WebP."""
        if not HAS_PIL or not item_file:
            return None

        item_rel = f"gfx/interface/icons/culture_tradition/4-items/{item_file}"
        item_src = self._find_file(item_rel)
        if item_src is None:
            return None

        sub_dir = self.out_dir / "traditions"
        sub_dir.mkdir(parents=True, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in trad_id)
        dst = sub_dir / f"{safe}.webp"
        url = f"/assets/traditions/{safe}.webp"

        if dst.exists() and dst.stat().st_mtime >= item_src.stat().st_mtime:
            self.cached_count += 1
            return url

        bg_map = {
            "martial": "gfx/interface/icons/culture_tradition/0-background/martial/martial1.dds",
            "learning": "gfx/interface/icons/culture_tradition/0-background/learning/learning1.dds",
            "diplomacy": "gfx/interface/icons/culture_tradition/0-background/diplo/diplo1.dds",
            "stewardship": "gfx/interface/icons/culture_tradition/0-background/steward/steward1.dds",
            "intrigue": "gfx/interface/icons/culture_tradition/0-background/intrigue/intrigue1.dds",
        }
        bg_rel = bg_map.get(bg_layer or "", "gfx/interface/icons/culture_tradition/0-background/default1.dds")
        bg_src = self._find_file(bg_rel)

        try:
            with Image.open(item_src) as item_img:
                item_rgba = item_img.convert("RGBA")
                if bg_src:
                    with Image.open(bg_src) as bg_img:
                        base = bg_img.convert("RGBA").resize(item_rgba.size, Image.Resampling.LANCZOS)
                        composed = Image.alpha_composite(base, item_rgba)
                else:
                    composed = item_rgba
                composed.thumbnail((140, 96), Image.Resampling.LANCZOS)
                composed.save(dst, format="WEBP", quality=84, method=4)
            self.converted_count += 1
            return url
        except Exception:
            self.failed_count += 1
            return None
