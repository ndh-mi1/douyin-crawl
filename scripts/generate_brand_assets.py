"""
Generate official brand assets for douyintrans.
Creates:
- assets/app.png (512x512 master high-res badge)
- assets/app.ico (Windows icon with multi-resolution: 16, 32, 48, 64, 128, 256)
- frontend/public/icon.png (512x512 web icon)
- frontend/public/favicon.ico (16, 32, 48 browser favicon)
"""

import os
from pathlib import Path
from PIL import Image, ImageDraw

def render_logo_badge(size: int = 512) -> Image.Image:
    # Render at 4x resolution for pristine supersampled anti-aliasing
    scale = 4
    canvas_size = size * scale
    
    # 40x40 coordinate space mapped to canvas_size
    def s(coord: float) -> float:
        return (coord / 40.0) * canvas_size

    # RGBA Master canvas
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 1. Background Squircle
    # Corner radius ~10 in 40-coord space
    r = s(9.5)
    margin = s(1.5)
    box = [margin, margin, canvas_size - margin, canvas_size - margin]
    
    # Gradient or solid Deep Evergreen background #18362F
    bg_color = (24, 54, 47, 255) # #18362F
    border_color = (197, 242, 110, 100) # Electric Lime 40% alpha
    border_width = int(s(1.2))

    draw.rounded_rectangle(box, radius=r, fill=bg_color, outline=border_color, width=border_width)

    # 2. Left Soundwave Pillar (Muted Cream #8D918D / #D1D5DB)
    pillar1_color = (180, 185, 180, 220)
    p1_box = [s(8), s(14), s(8 + 3.5), s(14 + 12)]
    draw.rounded_rectangle(p1_box, radius=s(1.75), fill=pillar1_color)

    # 3. Peak Soundwave Pillar (Electric Lime #C5F26E)
    pillar2_color = (197, 242, 110, 255) # #C5F26E
    p2_box = [s(14), s(9), s(14 + 3.5), s(9 + 22)]
    draw.rounded_rectangle(p2_box, radius=s(1.75), fill=pillar2_color)

    # 4. Translation Playhead / Forward Chevron
    # In 2048x2048 supersampled space, a crisp polygon with LANCZOS downsampling produces 
    # stunningly clean anti-aliasing.
    chevron_color = (197, 242, 110, 255)
    
    # 7-point chamfered triangle for subtle rounded tips and forward pointing vertex
    chamfer_points = [
        (s(21.0), s(13.5)),
        (s(22.2), s(12.3)),
        (s(31.0), s(19.2)),
        (s(32.2), s(20.0)),
        (s(31.0), s(20.8)),
        (s(22.2), s(27.7)),
        (s(21.0), s(26.5)),
    ]
    draw.polygon(chamfer_points, fill=chevron_color)
    draw.line(chamfer_points + [chamfer_points[0]], fill=chevron_color, width=int(s(1.6)), joint="curve")

    # Downscale with high-quality Lanczos filter
    final_img = img.resize((size, size), Image.Resampling.LANCZOS)
    return final_img

def main():
    base_dir = Path(__file__).resolve().parent.parent
    assets_dir = base_dir / "assets"
    public_dir = base_dir / "frontend" / "public"
    
    assets_dir.mkdir(parents=True, exist_ok=True)
    public_dir.mkdir(parents=True, exist_ok=True)

    print("Generating 512x512 master logo badge...")
    master_512 = render_logo_badge(512)

    # 1. assets/app.png
    app_png = assets_dir / "app.png"
    master_512.save(app_png, format="PNG")
    print(f"Saved: {app_png}")

    # 2. frontend/public/icon.png
    pub_icon = public_dir / "icon.png"
    master_512.save(pub_icon, format="PNG")
    print(f"Saved: {pub_icon}")

    # 3. assets/app.ico (Windows ICO)
    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    app_ico = assets_dir / "app.ico"
    master_512.save(app_ico, format="ICO", sizes=ico_sizes)
    print(f"Saved: {app_ico}")

    # 4. frontend/public/favicon.ico (Web ICO)
    web_ico = public_dir / "favicon.ico"
    master_512.save(web_ico, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    print(f"Saved: {web_ico}")

    # 5. public apple-icon
    apple_icon = public_dir / "apple-icon.png"
    render_logo_badge(180).save(apple_icon, format="PNG")
    print(f"Saved: {apple_icon}")

    print("Brand assets generated successfully!")

if __name__ == "__main__":
    main()
