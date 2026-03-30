"""
Markdown Table → Beautiful Image Converter
Usage:
    python md_table_to_image.py input.md              # Convert all tables in file
    python md_table_to_image.py input.md -o output.png # Specify output
    python md_table_to_image.py --theme dark input.md  # Theme: dark/light/neon/ocean
    python md_table_to_image.py --clipboard             # Read from clipboard
"""

import argparse
import re
import sys
import tempfile
from pathlib import Path

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%)",
        "card_bg": "rgba(255,255,255,0.05)",
        "card_border": "rgba(255,255,255,0.1)",
        "header_bg": "linear-gradient(90deg, #e94560 0%, #ff6b6b 100%)",
        "header_text": "#ffffff",
        "row_even": "rgba(255,255,255,0.03)",
        "row_hover": "rgba(233,69,96,0.15)",
        "text": "#e0e0e0",
        "subtext": "#888",
        "border": "rgba(255,255,255,0.08)",
        "bold": "#ff6b6b",
        "shadow": "0 20px 60px rgba(0,0,0,0.5)",
        "title_text": "#ffffff",
    },
    "light": {
        "bg": "linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%)",
        "card_bg": "rgba(255,255,255,0.9)",
        "card_border": "rgba(0,0,0,0.08)",
        "header_bg": "linear-gradient(90deg, #2c3e50 0%, #3498db 100%)",
        "header_text": "#ffffff",
        "row_even": "rgba(0,0,0,0.02)",
        "row_hover": "rgba(52,152,219,0.1)",
        "text": "#2c3e50",
        "subtext": "#7f8c8d",
        "border": "rgba(0,0,0,0.06)",
        "bold": "#2c3e50",
        "shadow": "0 20px 60px rgba(0,0,0,0.15)",
        "title_text": "#2c3e50",
    },
    "neon": {
        "bg": "linear-gradient(135deg, #0a0a0a 0%, #1a0a2e 50%, #0a1a2e 100%)",
        "card_bg": "rgba(0,255,255,0.03)",
        "card_border": "rgba(0,255,255,0.2)",
        "header_bg": "linear-gradient(90deg, #00f5d4 0%, #00bbf9 50%, #9b5de5 100%)",
        "header_text": "#0a0a0a",
        "row_even": "rgba(0,255,255,0.02)",
        "row_hover": "rgba(0,245,212,0.1)",
        "text": "#00f5d4",
        "subtext": "#666",
        "border": "rgba(0,255,255,0.08)",
        "bold": "#00bbf9",
        "shadow": "0 20px 60px rgba(0,245,212,0.2)",
        "title_text": "#00f5d4",
    },
    "ocean": {
        "bg": "linear-gradient(135deg, #0c2340 0%, #134e6f 50%, #1a7fa0 100%)",
        "card_bg": "rgba(255,255,255,0.07)",
        "card_border": "rgba(255,255,255,0.12)",
        "header_bg": "linear-gradient(90deg, #f0c27f 0%, #fc5c7d 100%)",
        "header_text": "#ffffff",
        "row_even": "rgba(255,255,255,0.03)",
        "row_hover": "rgba(240,194,127,0.15)",
        "text": "#d4e4ed",
        "subtext": "#7ba3c4",
        "border": "rgba(255,255,255,0.06)",
        "bold": "#f0c27f",
        "shadow": "0 20px 60px rgba(0,0,0,0.4)",
        "title_text": "#ffffff",
    },
}


def parse_md_tables(md_text: str) -> list[dict]:
    """Parse markdown text and extract tables with their preceding headings."""
    lines = md_text.split("\n")
    tables: list[dict] = []
    i = 0
    current_heading = ""

    while i < len(lines):
        line = lines[i].strip()

        # Track headings
        if line.startswith("#"):
            current_heading = line.lstrip("#").strip()

        # Detect table start (line with |)
        if "|" in line and i + 1 < len(lines) and re.match(r"^\s*\|[-:\s|]+\|\s*$", lines[i + 1].strip()):
            header_line = line
            separator_line = lines[i + 1].strip()
            rows = []

            # Parse header
            headers = [c.strip() for c in header_line.strip("|").split("|")]

            # Parse alignment from separator
            alignments = []
            for sep in separator_line.strip("|").split("|"):
                sep = sep.strip()
                if sep.startswith(":") and sep.endswith(":"):
                    alignments.append("center")
                elif sep.endswith(":"):
                    alignments.append("right")
                else:
                    alignments.append("left")

            # Parse data rows
            j = i + 2
            while j < len(lines) and "|" in lines[j]:
                row = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                rows.append(row)
                j += 1

            tables.append({
                "heading": current_heading,
                "headers": headers,
                "alignments": alignments,
                "rows": rows,
            })
            i = j
        else:
            i += 1

    return tables


def md_inline_to_html(text: str) -> str:
    """Convert markdown bold/italic to HTML."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    return text


def generate_html(tables: list[dict], theme_name: str, title: str = "") -> str:
    """Generate styled HTML from parsed tables."""
    t = THEMES.get(theme_name, THEMES["dark"])

    tables_html = ""
    for table in tables:
        heading_html = ""
        if table["heading"]:
            heading_html = f'<div class="table-title">{table["heading"]}</div>'

        header_cells = "".join(
            f'<th style="text-align:{table["alignments"][i] if i < len(table["alignments"]) else "left"}">'
            f'{md_inline_to_html(h)}</th>'
            for i, h in enumerate(table["headers"])
        )

        rows_html = ""
        for ri, row in enumerate(table["rows"]):
            cells = "".join(
                f'<td style="text-align:{table["alignments"][i] if i < len(table["alignments"]) else "left"}">'
                f'{md_inline_to_html(c)}</td>'
                for i, c in enumerate(row)
            )
            rows_html += f'<tr class="{"even" if ri % 2 == 0 else ""}">{cells}</tr>'

        tables_html += f"""
        <div class="table-card">
            {heading_html}
            <table>
                <thead><tr>{header_cells}</tr></thead>
                <tbody>{rows_html}</tbody>
            </table>
        </div>
        """

    title_html = f'<div class="main-title">{title}</div>' if title else ""

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Noto+Sans+JP:wght@400;600;700&display=swap');

    * {{ margin: 0; padding: 0; box-sizing: border-box; }}

    body {{
        background: {t["bg"]};
        font-family: 'Inter', 'Noto Sans JP', sans-serif;
        padding: 40px;
        min-width: 600px;
    }}

    .main-title {{
        color: {t["title_text"]};
        font-size: 22px;
        font-weight: 700;
        text-align: center;
        margin-bottom: 24px;
        letter-spacing: 0.02em;
    }}

    .table-card {{
        background: {t["card_bg"]};
        border: 1px solid {t["card_border"]};
        border-radius: 16px;
        padding: 24px;
        margin-bottom: 24px;
        box-shadow: {t["shadow"]};
        backdrop-filter: blur(10px);
        overflow: hidden;
    }}

    .table-title {{
        color: {t["title_text"]};
        font-size: 16px;
        font-weight: 700;
        margin-bottom: 16px;
        padding-left: 4px;
        letter-spacing: 0.03em;
    }}

    table {{
        width: 100%;
        border-collapse: separate;
        border-spacing: 0;
        font-size: 14px;
    }}

    thead tr {{
        background: {t["header_bg"]};
    }}

    th {{
        color: {t["header_text"]};
        font-weight: 700;
        padding: 12px 16px;
        font-size: 13px;
        letter-spacing: 0.05em;
        text-transform: uppercase;
        white-space: nowrap;
    }}

    th:first-child {{
        border-radius: 8px 0 0 0;
    }}
    th:last-child {{
        border-radius: 0 8px 0 0;
    }}

    td {{
        color: {t["text"]};
        padding: 11px 16px;
        border-bottom: 1px solid {t["border"]};
        line-height: 1.5;
    }}

    tr.even td {{
        background: {t["row_even"]};
    }}

    tbody tr:hover td {{
        background: {t["row_hover"]};
    }}

    tbody tr:last-child td {{
        border-bottom: none;
    }}

    tbody tr:last-child td:first-child {{
        border-radius: 0 0 0 8px;
    }}
    tbody tr:last-child td:last-child {{
        border-radius: 0 0 8px 0;
    }}

    strong {{
        color: {t["bold"]};
        font-weight: 700;
    }}

    em {{
        font-style: italic;
        opacity: 0.85;
    }}

    .watermark {{
        text-align: right;
        color: {t["subtext"]};
        font-size: 11px;
        margin-top: 8px;
        opacity: 0.5;
    }}
</style>
</head>
<body>
    {title_html}
    {tables_html}
    <div class="watermark">Generated by md-table-to-image</div>
</body>
</html>"""


def html_to_image(html: str, output_path: str) -> None:
    """Render HTML to PNG using Playwright."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 800})

        with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as f:
            f.write(html)
            tmp_path = f.name

        page.goto(f"file:///{tmp_path.replace(chr(92), '/')}")
        page.wait_for_load_state("networkidle")

        # Auto-fit: get body bounding box
        body = page.locator("body")
        bbox = body.bounding_box()
        if bbox:
            page.set_viewport_size({
                "width": int(bbox["width"]) + 80,
                "height": int(bbox["height"]) + 80,
            })

        page.screenshot(path=output_path, full_page=True)
        browser.close()

        Path(tmp_path).unlink(missing_ok=True)
    print(f"Saved: {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Markdown Table to Image Converter")
    parser.add_argument("input", nargs="?", help="Input markdown file path")
    parser.add_argument("-o", "--output", help="Output PNG file path")
    parser.add_argument("--theme", choices=list(THEMES.keys()), default="dark", help="Color theme")
    parser.add_argument("--title", default="", help="Title text above tables")
    parser.add_argument("--clipboard", action="store_true", help="Read from clipboard")
    parser.add_argument("--html-only", action="store_true", help="Output HTML only (no image)")
    parser.add_argument("--list-themes", action="store_true", help="List available themes")
    args = parser.parse_args()

    if args.list_themes:
        for name in THEMES:
            print(f"  {name}")
        return

    # Read input
    if args.clipboard:
        try:
            import subprocess
            result = subprocess.run(
                ["powershell", "-command", "Get-Clipboard"],
                capture_output=True, text=True, encoding="utf-8"
            )
            md_text = result.stdout
        except Exception as e:
            print(f"Error reading clipboard: {e}")
            sys.exit(1)
    elif args.input:
        md_text = Path(args.input).read_text(encoding="utf-8")
    else:
        print("Error: specify input file or --clipboard")
        parser.print_help()
        sys.exit(1)

    # Parse and generate
    tables = parse_md_tables(md_text)
    if not tables:
        print("Error: No markdown tables found in input")
        sys.exit(1)

    print(f"Found {len(tables)} table(s), theme: {args.theme}")

    # Title from first heading in file or --title
    title = args.title
    if not title and tables[0]["heading"]:
        title = tables[0]["heading"]
        tables[0]["heading"] = ""  # Avoid duplicate

    html = generate_html(tables, args.theme, title)

    if args.html_only:
        out = args.output or "table.html"
        Path(out).write_text(html, encoding="utf-8")
        print(f"Saved: {out}")
        return

    # Generate image
    output = args.output
    if not output:
        if args.input:
            output = str(Path(args.input).with_suffix(".png"))
        else:
            output = "table.png"

    html_to_image(html, output)


if __name__ == "__main__":
    main()
