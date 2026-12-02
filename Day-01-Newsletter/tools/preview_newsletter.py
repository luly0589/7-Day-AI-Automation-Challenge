"""Generate a local newsletter design preview using sample content and artwork."""
# 1. Imports
import base64

from newsletter import BRAND, ROOT, render


# 2. Run the diagnostic
def main():
    """Save a self-contained HTML preview without calling external services."""
    artwork = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">
<rect width="960" height="540" fill="{BRAND['background']}"/>
<circle cx="480" cy="270" r="165" fill="none" stroke="{BRAND['accent']}" stroke-width="2"/>
<circle cx="480" cy="270" r="105" fill="none" stroke="{BRAND['secondary_text']}" stroke-width="1"/>
<path d="M220 270H740 M480 70V470 M310 165L650 375 M310 375L650 165" stroke="{BRAND['accent']}" stroke-width="1" opacity=".6"/>
<circle cx="480" cy="270" r="12" fill="{BRAND['text']}"/><circle cx="315" cy="270" r="5" fill="{BRAND['accent']}"/>
<circle cx="645" cy="270" r="5" fill="{BRAND['accent']}"/></svg>'''
    image = "data:image/svg+xml;base64," + base64.b64encode(artwork.encode()).decode()
    edition = {
        "preheader": "A considered look at the ideas shaping technology.",
        "title": "The future,\n thoughtfully built",
        "introduction": "A quieter look at the ideas shaping our digital world, and the choices behind them.",
        "image_alt": "Abstract concentric circles and lines on a black background",
        "sections": [
            {"heading": "Clarity in a complex world", "paragraphs": ["Good technology starts with a clear purpose. Consider the people it serves, the systems it touches, and the decisions that make it useful."]},
            {"heading": "Design for what lasts", "paragraphs": ["The strongest ideas balance ambition with care. Thoughtful choices today create room for better experiences tomorrow."]},
            {"heading": "A note on perspective", "paragraphs": ["This edition is sample content created to preview the layout. Replace it with reviewed research and sources before sending."]},
        ],
        "sources": [{"title": "Example source for layout preview", "url": "https://example.com"}],
    }
    path = ROOT / ".tmp" / "newsletter-design-preview.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(edition, image), encoding="utf-8")
    print(f"Preview: {path}")


# 3. Script entry point
if __name__ == "__main__":
    main()
