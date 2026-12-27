#!/usr/bin/env python3
import sys, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def find_font():
    # 1. Prova con fc-match (il metodo più affidabile su Linux)
    for nome in ["Liberation Serif:bold", "DejaVu Serif:bold", "Times New Roman:bold", "serif:bold"]:
        try:
            out = subprocess.check_output(["fc-match", "-f", "%{file}", nome], text=True).strip()
            if out and Path(out).exists() and out.lower().endswith((".ttf", ".otf")):
                return out
        except Exception:
            pass
            
    # 2. Fallback: cerca nei percorsi comuni
    percorsi = [
        "/usr/share/fonts/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/TTF/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ]
    for p in percorsi:
        if Path(p).exists():
            return p
            
    return None

def crea_splash():
    base_path = Path("splash_base.jpg")
    if not base_path.exists():
        sys.exit("Errore: splash_base.jpg non trovato!")
        
    try:
        ver = Path("VERSION").read_text().strip()
        ver_short = ver.split("-")[0]
    except Exception:
        ver_short = "?.?.?"

    img = Image.open(base_path).convert("RGB")
    draw = ImageDraw.Draw(img)

    font_path = find_font()
    if not font_path:
        sys.exit("Errore: nessun font Serif trovato. Prova a installare 'ttf-liberation' o 'ttf-dejavu'.")
        
    print(f"Uso il font: {font_path}")
    
    font_size = int(img.height * 0.078)
    font = ImageFont.truetype(font_path, font_size)

    text = f"GALILEVI {ver_short}"
    
    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    
    rect_x = int(img.width * 0.32)
    rect_y = int(img.height * 0.030)
    rect_w = int(img.width * 0.36)
    rect_h = int(img.height * 0.12)
    
    x = rect_x + (rect_w - text_w) / 2
    y = rect_y + (rect_h - text_h) / 2 - (bbox[1] / 2)
    
    colore_inchiostro = (44, 30, 22)
    draw.text((x, y), text, font=font, fill=colore_inchiostro)
    
    img.save("splash.jpg", quality=95)
    print(f"[OK] splash.jpg generato per la versione {ver_short}")

if __name__ == "__main__":
    crea_splash()
