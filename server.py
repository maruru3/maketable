"""
Markdown Table → Beautiful Image - Interactive Web App
Usage: python md_table_app.py
Open: http://localhost:8050
"""

import json
import re
import tempfile
import base64
import asyncio
import traceback
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

_executor = ThreadPoolExecutor(max_workers=2)

app = FastAPI()

SAMPLE_MD = """| 指標 | 価格 | コメント |
|------|------|----------|
| **WTI原油**（先物、3/29時点） | **約100〜103 USD/barrel** | 週間+5%超、紛争開始以来+40% |
| **JKM LNG**（5月限、3/29時点） | **約20.4 USD/MMBtu** | ホルムズ海峡の通航制限で高止まり |
| **JEPXスポット電力**（東京エリア日平均） | **約10.16 円/kWh** | ピーク帯は8.24円/kWh |"""


def parse_md_table(md_text: str) -> list[dict] | None:
    """Parse markdown tables from text."""
    lines = md_text.strip().split("\n")
    tables: list[dict] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if "|" in line and i + 1 < len(lines) and re.match(r"^\s*\|[-:\s|]+\|\s*$", lines[i + 1].strip()):
            headers = [c.strip() for c in line.strip("|").split("|")]
            sep_line = lines[i + 1].strip()
            alignments = []
            for sep in sep_line.strip("|").split("|"):
                sep = sep.strip()
                if sep.startswith(":") and sep.endswith(":"):
                    alignments.append("center")
                elif sep.endswith(":"):
                    alignments.append("right")
                else:
                    alignments.append("left")
            rows = []
            j = i + 2
            while j < len(lines) and "|" in lines[j]:
                row = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                rows.append(row)
                j += 1
            tables.append({"headers": headers, "alignments": alignments, "rows": rows})
            i = j
        else:
            i += 1
    return tables if tables else None


def md_inline(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    return text


def build_table_html(tables: list[dict], theme: dict, title: str = "") -> str:
    """Build just the table portion HTML with inline styles for export."""
    tables_html = ""
    for table in tables:
        header_cells = "".join(
            f'<th style="text-align:{table["alignments"][i] if i < len(table["alignments"]) else "left"}">'
            f'{md_inline(h)}</th>'
            for i, h in enumerate(table["headers"])
        )
        rows_html = ""
        for ri, row in enumerate(table["rows"]):
            cells = "".join(
                f'<td style="text-align:{table["alignments"][i] if i < len(table["alignments"]) else "left"}">'
                f'{md_inline(c)}</td>'
                for i, c in enumerate(row)
            )
            rows_html += f'<tr class="{"even" if ri % 2 == 0 else ""}">{cells}</tr>'
        tables_html += f'<div class="table-card"><table><thead><tr>{header_cells}</tr></thead><tbody>{rows_html}</tbody></table></div>'

    title_html = f'<div class="main-title">{title}</div>' if title else ""
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Noto+Sans+JP:wght@400;600;700&family=Noto+Serif+JP:wght@400;700&family=M+PLUS+Rounded+1c:wght@400;700&family=M+PLUS+1p:wght@400;700&family=Zen+Maru+Gothic:wght@400;700&family=Zen+Kaku+Gothic+New:wght@400;700&family=BIZ+UDPGothic:wght@400;700&family=BIZ+UDPMincho&family=Kosugi+Maru&family=Sawarabi+Gothic&family=Sawarabi+Mincho&display=swap');
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{
    background: {theme["bg"]};
    font-family: {theme.get("font_family","'Inter','Noto Sans JP',sans-serif")};
    padding: {theme.get("padding","40")}px;
    min-width: 500px;
}}
.main-title {{
    color: {theme["title_text"]};
    font-size: {theme.get("title_size","22")}px;
    font-weight: 700;
    text-align: center;
    margin-bottom: 24px;
}}
.table-card {{
    background: {theme["card_bg"]};
    border: {theme.get("card_border_width","1")}px solid {theme["card_border"]};
    border-radius: {theme.get("radius","16")}px;
    padding: 24px;
    margin-bottom: 24px;
    box-shadow: {theme["shadow"]};
    backdrop-filter: blur(10px);
}}
table {{ width:100%; border-collapse:separate; border-spacing:0; font-size:{theme.get("font_size","14")}px; }}
thead tr {{ background: {theme["header_bg"]}; }}
th {{
    color: {theme["header_text"]};
    font-weight: 700;
    padding: 12px 16px;
    font-size: {theme.get("header_font_size","13")}px;
    letter-spacing: 0.05em;
    white-space: nowrap;
}}
th:first-child {{ border-radius: {theme.get("radius","16")}px 0 0 0; }}
th:last-child {{ border-radius: 0 {theme.get("radius","16")}px 0 0; }}
td {{
    color: {theme["text"]};
    padding: 11px 16px;
    border-bottom: 1px solid {theme["border"]};
    line-height: 1.5;
}}
tr.even td {{ background: {theme["row_even"]}; }}
tbody tr:last-child td {{ border-bottom:none; }}
tbody tr:last-child td:first-child {{ border-radius: 0 0 0 8px; }}
tbody tr:last-child td:last-child {{ border-radius: 0 0 8px 0; }}
strong {{ color: {theme["bold"]}; font-weight:700; }}
em {{ font-style:italic; opacity:0.85; }}
</style>
</head><body>{title_html}{tables_html}</body></html>"""


def _render_sync(html: str) -> bytes:
    """Run Playwright in a separate thread (sync API cannot run in async loop)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 800})
        with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as f:
            f.write(html)
            tmp = f.name
        page.goto(f"file:///{tmp.replace(chr(92), '/')}")
        page.wait_for_load_state("networkidle")
        body = page.locator("body")
        bbox = body.bounding_box()
        if bbox:
            page.set_viewport_size({"width": int(bbox["width"]) + 80, "height": int(bbox["height"]) + 80})
        img_bytes = page.screenshot(full_page=True)
        browser.close()
        Path(tmp).unlink(missing_ok=True)
    return img_bytes


@app.post("/api/render")
async def render_image(request: Request):
    """Render markdown table to PNG and return as base64."""
    try:
        data = await request.json()
        md_text = data.get("markdown", "")
        theme = data.get("theme", {})
        title = data.get("title", "")

        tables = parse_md_table(md_text)
        if not tables:
            return JSONResponse({"error": "No table found"}, status_code=400)

        html = build_table_html(tables, theme, title)

        loop = asyncio.get_event_loop()
        img_bytes = await loop.run_in_executor(_executor, _render_sync, html)

        b64 = base64.b64encode(img_bytes).decode()
        return JSONResponse({"image": b64})
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)


@app.post("/api/save")
async def save_image(request: Request):
    """Save rendered image to file."""
    data = await request.json()
    b64 = data.get("image", "")
    filename = data.get("filename", "table.png")
    save_dir = Path("C:/Users/15126/odbc/programs/charts")
    save_dir.mkdir(exist_ok=True)
    out_path = save_dir / filename
    out_path.write_bytes(base64.b64decode(b64))
    return JSONResponse({"path": str(out_path)})


@app.get("/", response_class=HTMLResponse)
async def index():
    return PAGE_HTML


PAGE_HTML = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>MD Table to Image</title>
<style>
:root {
    --bg: #0d1117;
    --surface: #161b22;
    --surface2: #21262d;
    --border: #30363d;
    --text: #e6edf3;
    --text2: #8b949e;
    --accent: #58a6ff;
    --accent2: #f78166;
    --green: #3fb950;
    --radius: 12px;
}
* { margin:0; padding:0; box-sizing:border-box; }
body { background: var(--bg); color: var(--text); font-family: 'Segoe UI','Noto Sans JP',sans-serif; height:100vh; display:flex; flex-direction:column; }
header { display:flex; align-items:center; justify-content:space-between; padding:12px 20px; border-bottom:1px solid var(--border); background:var(--surface); }
header h1 { font-size:16px; font-weight:600; }
header h1 span { color:var(--accent); }
.toolbar { display:flex; gap:8px; align-items:center; }
.toolbar button, .toolbar select {
    background: var(--surface2); color:var(--text); border:1px solid var(--border);
    padding: 6px 14px; border-radius:8px; font-size:13px; cursor:pointer; transition: all 0.15s;
}
.toolbar button:hover { background:var(--accent); color:#fff; border-color:var(--accent); }
.toolbar select { appearance:auto; }
.main { display:flex; flex:1; overflow:hidden; }

/* Left panel */
.editor-panel { width:440px; min-width:340px; display:flex; flex-direction:column; border-right:1px solid var(--border); background:var(--surface); }
.panel-header { padding:8px 16px; font-size:12px; font-weight:600; color:var(--text2); text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; }
.editor-panel textarea {
    height:180px; background:var(--bg); color:var(--text); border:none; padding:12px;
    font-family:'Cascadia Code','Fira Code',monospace; font-size:12px; line-height:1.5; resize:vertical; outline:none;
    border-bottom:1px solid var(--border); flex-shrink:0;
}
.settings-area { overflow-y:auto; flex:1; }

/* Controls panel */
.controls { padding:12px 16px; border-top:1px solid var(--border); display:flex; flex-direction:column; gap:10px; }
.control-row { display:flex; gap:8px; align-items:center; }
.control-row label { font-size:12px; color:var(--text2); min-width:60px; }
.control-row input[type="text"], .control-row input[type="number"] {
    flex:1; background:var(--bg); color:var(--text); border:1px solid var(--border);
    padding:5px 10px; border-radius:6px; font-size:13px; outline:none;
}
.control-row input[type="color"] {
    width:32px; height:28px; border:1px solid var(--border); border-radius:6px; cursor:pointer; background:transparent; padding:2px;
}

/* Right panel */
.preview-panel { flex:1; display:flex; flex-direction:column; background:#1a1a2e; }
.preview-area {
    flex:1; display:flex; align-items:center; justify-content:center; overflow:auto; padding:20px;
    background-image: linear-gradient(45deg, #1e1e2e 25%, transparent 25%),
                      linear-gradient(-45deg, #1e1e2e 25%, transparent 25%),
                      linear-gradient(45deg, transparent 75%, #1e1e2e 75%),
                      linear-gradient(-45deg, transparent 75%, #1e1e2e 75%);
    background-size: 20px 20px;
    background-position: 0 0, 0 10px, 10px -10px, -10px 0px;
    background-color: #16161e;
}
.preview-area img { max-width:100%; border-radius:8px; box-shadow: 0 10px 40px rgba(0,0,0,0.5); }
.preview-placeholder { color:var(--text2); font-size:14px; text-align:center; }

/* Status bar */
.statusbar { display:flex; align-items:center; justify-content:space-between; padding:6px 16px; border-top:1px solid var(--border); background:var(--surface); font-size:11px; color:var(--text2); }
.status-dot { width:8px; height:8px; border-radius:50%; display:inline-block; margin-right:6px; }
.status-dot.ready { background:var(--green); }
.status-dot.busy { background:var(--accent2); animation: pulse 1s infinite; }
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }

/* Theme presets */
.theme-grid { display:grid; grid-template-columns: repeat(4, 1fr); gap:6px; padding:0 16px 8px; }
.theme-chip {
    padding:6px 0; text-align:center; font-size:11px; border-radius:6px; cursor:pointer;
    border:2px solid transparent; transition: all 0.15s;
}
.theme-chip:hover { border-color: var(--accent); }
.theme-chip.active { border-color: var(--accent); background: rgba(88,166,255,0.1); }

/* Color customizer */
.color-grid { display:grid; grid-template-columns: auto 1fr auto; gap:6px 8px; align-items:center; padding:4px 0; }
.color-grid label { font-size:11px; color:var(--text2); }
.color-grid input[type="text"] { background:var(--bg); color:var(--text); border:1px solid var(--border); padding:3px 8px; border-radius:4px; font-size:11px; font-family:monospace; }
.color-grid input[type="color"] { width:28px; height:24px; }

/* Tabs */
.tab-bar { display:flex; border-bottom:1px solid var(--border); }
.tab { padding:8px 16px; font-size:12px; color:var(--text2); cursor:pointer; border-bottom:2px solid transparent; transition: all 0.15s; }
.tab:hover { color:var(--text); }
.tab.active { color:var(--accent); border-bottom-color:var(--accent); }
.tab-content { display:none; }
.tab-content.active { display:block; padding:10px 16px; }

/* Slider */
.slider-row { display:flex; align-items:center; gap:8px; }
.slider-row label { font-size:11px; color:var(--text2); min-width:70px; }
.slider-row input[type="range"] { flex:1; accent-color:var(--accent); }
.slider-row .val { font-size:11px; color:var(--text); min-width:30px; text-align:right; }
</style>
</head>
<body>
<header>
    <h1><span>&#9638;</span> MD Table to Image</h1>
    <div class="toolbar">
        <button onclick="renderPreview()" id="renderBtn">&#9654; Render</button>
        <button onclick="downloadPng()">&#11015; Save PNG</button>
        <button onclick="copyToClipboard()">&#128203; Copy</button>
    </div>
</header>
<div class="main">
    <div class="editor-panel">
        <div class="panel-header">
            <span>Markdown Input</span>
            <span id="tableCount"></span>
        </div>
        <textarea id="mdInput" spellcheck="false" placeholder="Paste your markdown table here..."></textarea>

        <div class="settings-area">
        <div class="tab-bar">
            <div class="tab active" onclick="switchTab('presets')">Themes</div>
            <div class="tab" onclick="switchTab('colors')">Colors</div>
            <div class="tab" onclick="switchTab('layout')">Layout</div>
        </div>

        <div id="tab-presets" class="tab-content active">
            <div class="control-row" style="margin-bottom:10px">
                <label>Title</label>
                <input type="text" id="titleInput" placeholder="Table title (optional)">
            </div>
            <div class="theme-grid" id="themeGrid"></div>
        </div>

        <div id="tab-colors" class="tab-content">
            <div class="color-grid" id="colorGrid"></div>
        </div>

        <div id="tab-layout" class="tab-content">
            <div style="display:flex; flex-direction:column; gap:8px;">
                <div class="slider-row">
                    <label>Font</label>
                    <select id="fontFamily" style="flex:1; background:var(--bg); color:var(--text); border:1px solid var(--border); padding:4px 8px; border-radius:6px; font-size:12px;">
                        <option value="'Inter','Noto Sans JP',sans-serif">Inter + Noto Sans JP（既定）</option>
                        <option value="'Noto Sans JP',sans-serif">Noto Sans JP</option>
                        <option value="'Noto Serif JP',serif">Noto Serif JP（明朝）</option>
                        <option value="'M PLUS Rounded 1c',sans-serif">M PLUS Rounded 1c（丸ゴシック）</option>
                        <option value="'M PLUS 1p',sans-serif">M PLUS 1p</option>
                        <option value="'Zen Maru Gothic',sans-serif">Zen Maru Gothic（丸ゴシック）</option>
                        <option value="'Zen Kaku Gothic New',sans-serif">Zen Kaku Gothic New</option>
                        <option value="'BIZ UDPGothic',sans-serif">BIZ UDPGothic（UD書体）</option>
                        <option value="'BIZ UDPMincho',serif">BIZ UDPMincho（UD明朝）</option>
                        <option value="'Kosugi Maru',sans-serif">Kosugi Maru（丸ゴシック）</option>
                        <option value="'Sawarabi Gothic',sans-serif">Sawarabi Gothic</option>
                        <option value="'Sawarabi Mincho',serif">Sawarabi Mincho（明朝）</option>
                    </select>
                </div>
                <div class="slider-row">
                    <label>Font Size</label>
                    <input type="range" min="11" max="20" value="14" id="fontSize" oninput="updateSlider(this)">
                    <span class="val" id="fontSizeVal">14</span>
                </div>
                <div class="slider-row">
                    <label>Header Font</label>
                    <input type="range" min="10" max="18" value="13" id="headerFontSize" oninput="updateSlider(this)">
                    <span class="val" id="headerFontSizeVal">13</span>
                </div>
                <div class="slider-row">
                    <label>Title Size</label>
                    <input type="range" min="16" max="36" value="22" id="titleSize" oninput="updateSlider(this)">
                    <span class="val" id="titleSizeVal">22</span>
                </div>
                <div class="slider-row">
                    <label>Radius</label>
                    <input type="range" min="0" max="24" value="16" id="radius" oninput="updateSlider(this)">
                    <span class="val" id="radiusVal">16</span>
                </div>
                <div class="slider-row">
                    <label>Padding</label>
                    <input type="range" min="10" max="80" value="40" id="padding" oninput="updateSlider(this)">
                    <span class="val" id="paddingVal">40</span>
                </div>
                <div class="slider-row">
                    <label>Border</label>
                    <input type="range" min="0" max="4" value="1" id="borderWidth" oninput="updateSlider(this)">
                    <span class="val" id="borderWidthVal">1</span>
                </div>
            </div>
        </div>
        </div><!-- /settings-area -->
    </div>

    <div class="preview-panel">
        <div class="panel-header"><span>Preview</span><span id="imgSize"></span></div>
        <div class="preview-area" id="previewArea">
            <div class="preview-placeholder">Click <b>Render</b> or press <b>Ctrl+Enter</b></div>
        </div>
    </div>
</div>
<div class="statusbar">
    <div><span class="status-dot ready" id="statusDot"></span><span id="statusText">Ready</span></div>
    <div id="renderTime"></div>
</div>

<script>
const THEMES = {
    dark: {
        bg:"linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%)", card_bg:"rgba(255,255,255,0.05)",
        card_border:"rgba(255,255,255,0.1)", header_bg:"linear-gradient(90deg, #e94560 0%, #ff6b6b 100%)",
        header_text:"#ffffff", row_even:"rgba(255,255,255,0.03)", text:"#e0e0e0",
        border:"rgba(255,255,255,0.08)", bold:"#ff6b6b", shadow:"0 20px 60px rgba(0,0,0,0.5)", title_text:"#ffffff"
    },
    light: {
        bg:"linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%)", card_bg:"rgba(255,255,255,0.9)",
        card_border:"rgba(0,0,0,0.08)", header_bg:"linear-gradient(90deg, #2c3e50 0%, #3498db 100%)",
        header_text:"#ffffff", row_even:"rgba(0,0,0,0.02)", text:"#2c3e50",
        border:"rgba(0,0,0,0.06)", bold:"#2c3e50", shadow:"0 20px 60px rgba(0,0,0,0.15)", title_text:"#2c3e50"
    },
    neon: {
        bg:"linear-gradient(135deg, #0a0a0a 0%, #1a0a2e 50%, #0a1a2e 100%)", card_bg:"rgba(0,255,255,0.03)",
        card_border:"rgba(0,255,255,0.2)", header_bg:"linear-gradient(90deg, #00f5d4 0%, #00bbf9 50%, #9b5de5 100%)",
        header_text:"#0a0a0a", row_even:"rgba(0,255,255,0.02)", text:"#00f5d4",
        border:"rgba(0,255,255,0.08)", bold:"#00bbf9", shadow:"0 20px 60px rgba(0,245,212,0.2)", title_text:"#00f5d4"
    },
    ocean: {
        bg:"linear-gradient(135deg, #0c2340 0%, #134e6f 50%, #1a7fa0 100%)", card_bg:"rgba(255,255,255,0.07)",
        card_border:"rgba(255,255,255,0.12)", header_bg:"linear-gradient(90deg, #f0c27f 0%, #fc5c7d 100%)",
        header_text:"#ffffff", row_even:"rgba(255,255,255,0.03)", text:"#d4e4ed",
        border:"rgba(255,255,255,0.06)", bold:"#f0c27f", shadow:"0 20px 60px rgba(0,0,0,0.4)", title_text:"#ffffff"
    },
    midnight: {
        bg:"linear-gradient(135deg, #0f0c29 0%, #302b63 50%, #24243e 100%)", card_bg:"rgba(255,255,255,0.05)",
        card_border:"rgba(255,255,255,0.1)", header_bg:"linear-gradient(90deg, #a18cd1 0%, #fbc2eb 100%)",
        header_text:"#1a1a2e", row_even:"rgba(255,255,255,0.02)", text:"#d4c5f9",
        border:"rgba(255,255,255,0.06)", bold:"#fbc2eb", shadow:"0 20px 60px rgba(0,0,0,0.5)", title_text:"#fbc2eb"
    },
    forest: {
        bg:"linear-gradient(135deg, #0b3d0b 0%, #1a4a2e 50%, #2d5a27 100%)", card_bg:"rgba(255,255,255,0.06)",
        card_border:"rgba(144,238,144,0.15)", header_bg:"linear-gradient(90deg, #56ab2f 0%, #a8e063 100%)",
        header_text:"#0b3d0b", row_even:"rgba(144,238,144,0.03)", text:"#c8e6c9",
        border:"rgba(144,238,144,0.08)", bold:"#a8e063", shadow:"0 20px 60px rgba(0,0,0,0.4)", title_text:"#a8e063"
    },
    sunset: {
        bg:"linear-gradient(135deg, #2d1b38 0%, #5c2751 50%, #832744 100%)", card_bg:"rgba(255,255,255,0.06)",
        card_border:"rgba(255,183,77,0.2)", header_bg:"linear-gradient(90deg, #ff9a56 0%, #ff6a88 50%, #ff99ac 100%)",
        header_text:"#2d1b38", row_even:"rgba(255,183,77,0.03)", text:"#ffd6e0",
        border:"rgba(255,183,77,0.08)", bold:"#ff9a56", shadow:"0 20px 60px rgba(0,0,0,0.5)", title_text:"#ff9a56"
    },
    mono: {
        bg:"#1a1a1a", card_bg:"#222222", card_border:"#333333",
        header_bg:"#ffffff", header_text:"#1a1a1a", row_even:"rgba(255,255,255,0.02)",
        text:"#cccccc", border:"#333333", bold:"#ffffff", shadow:"0 20px 60px rgba(0,0,0,0.6)", title_text:"#ffffff"
    },
};

const COLOR_LABELS = {
    bg:"Background", card_bg:"Card BG", card_border:"Card Border",
    header_bg:"Header BG", header_text:"Header Text", row_even:"Alt Row",
    text:"Text", border:"Row Border", bold:"Bold Text",
    title_text:"Title Text"
};

let currentTheme = JSON.parse(JSON.stringify(THEMES.dark));
let currentThemeName = "dark";
let currentImageB64 = null;

const SAMPLE_MD = `| 指標 | 価格 | コメント |
|------|------|----------|
| **WTI原油**（先物、3/29時点） | **約100〜103 USD/barrel** | 週間+5%超、紛争開始以来+40% |
| **JKM LNG**（5月限、3/29時点） | **約20.4 USD/MMBtu** | ホルムズ海峡の通航制限で高止まり |
| **JEPXスポット電力**（東京エリア日平均） | **約10.16 円/kWh** | ピーク帯は8.24円/kWh |`;

// Init
document.getElementById('mdInput').value = SAMPLE_MD;

// Build theme chips
const grid = document.getElementById('themeGrid');
for (const [name, t] of Object.entries(THEMES)) {
    const chip = document.createElement('div');
    chip.className = 'theme-chip' + (name === 'dark' ? ' active' : '');
    chip.dataset.theme = name;
    chip.style.background = t.bg.includes('gradient') ? t.bg : t.bg;
    chip.style.color = t.text;
    chip.textContent = name;
    chip.onclick = () => selectTheme(name);
    grid.appendChild(chip);
}

// Build color grid
buildColorGrid();

function buildColorGrid() {
    const cg = document.getElementById('colorGrid');
    cg.innerHTML = '';
    for (const [key, label] of Object.entries(COLOR_LABELS)) {
        const val = currentTheme[key] || '';
        const isGradient = val.includes('gradient');
        const lbl = document.createElement('label');
        lbl.textContent = label;
        const inp = document.createElement('input');
        inp.type = 'text';
        inp.value = val;
        inp.dataset.key = key;
        inp.onchange = (e) => { currentTheme[e.target.dataset.key] = e.target.value; };
        const picker = document.createElement('input');
        picker.type = 'color';
        if (!isGradient) {
            const hex = val.startsWith('#') ? val : '#888888';
            picker.value = hex.substring(0,7);
        }
        picker.dataset.key = key;
        picker.oninput = (e) => {
            currentTheme[e.target.dataset.key] = e.target.value;
            inp.value = e.target.value;
        };
        cg.appendChild(lbl);
        cg.appendChild(inp);
        cg.appendChild(picker);
    }
}

function selectTheme(name) {
    currentThemeName = name;
    currentTheme = JSON.parse(JSON.stringify(THEMES[name]));
    document.querySelectorAll('.theme-chip').forEach(c => c.classList.toggle('active', c.dataset.theme === name));
    buildColorGrid();
}

function switchTab(tabName) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    event.target.classList.add('active');
    document.getElementById('tab-' + tabName).classList.add('active');
}

function updateSlider(el) {
    document.getElementById(el.id + 'Val').textContent = el.value;
}

function getFullTheme() {
    const t = {...currentTheme};
    t.font_size = document.getElementById('fontSize').value;
    t.header_font_size = document.getElementById('headerFontSize').value;
    t.title_size = document.getElementById('titleSize').value;
    t.radius = document.getElementById('radius').value;
    t.padding = document.getElementById('padding').value;
    t.card_border_width = document.getElementById('borderWidth').value;
    t.font_family = document.getElementById('fontFamily').value;
    return t;
}

async function renderPreview() {
    const md = document.getElementById('mdInput').value;
    const title = document.getElementById('titleInput').value;
    const theme = getFullTheme();
    const btn = document.getElementById('renderBtn');
    const dot = document.getElementById('statusDot');
    const status = document.getElementById('statusText');

    btn.disabled = true;
    btn.textContent = '... Rendering';
    dot.className = 'status-dot busy';
    status.textContent = 'Rendering...';
    const t0 = performance.now();

    try {
        const res = await fetch('/api/render', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({markdown: md, theme: theme, title: title})
        });
        const data = await res.json();
        if (data.error) {
            document.getElementById('previewArea').innerHTML = `<div class="preview-placeholder" style="color:#f77">${data.error}</div>`;
            return;
        }
        currentImageB64 = data.image;
        const img = new Image();
        img.src = 'data:image/png;base64,' + data.image;
        img.onload = () => {
            document.getElementById('imgSize').textContent = `${img.naturalWidth} × ${img.naturalHeight}`;
        };
        document.getElementById('previewArea').innerHTML = '';
        document.getElementById('previewArea').appendChild(img);
        const ms = Math.round(performance.now() - t0);
        document.getElementById('renderTime').textContent = `${ms}ms`;
    } catch(e) {
        document.getElementById('previewArea').innerHTML = `<div class="preview-placeholder" style="color:#f77">Error: ${e.message}</div>`;
    } finally {
        btn.disabled = false;
        btn.textContent = '\u25B6 Render';
        dot.className = 'status-dot ready';
        status.textContent = 'Ready';
    }
}

async function downloadPng() {
    if (!currentImageB64) { alert('Render first!'); return; }
    const filename = prompt('Filename:', 'table.png');
    if (!filename) return;
    const res = await fetch('/api/save', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({image: currentImageB64, filename: filename})
    });
    const data = await res.json();
    alert('Saved: ' + data.path);
}

async function copyToClipboard() {
    if (!currentImageB64) { alert('Render first!'); return; }
    try {
        const blob = await (await fetch('data:image/png;base64,' + currentImageB64)).blob();
        await navigator.clipboard.write([new ClipboardItem({'image/png': blob})]);
        document.getElementById('statusText').textContent = 'Copied!';
        setTimeout(() => { document.getElementById('statusText').textContent = 'Ready'; }, 2000);
    } catch(e) { alert('Copy failed: ' + e.message); }
}

// Keyboard shortcut
document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); renderPreview(); }
});

// Auto-render on load
setTimeout(renderPreview, 500);
</script>
</body>
</html>"""


if __name__ == "__main__":
    print("MD Table to Image App")
    print("Open: http://localhost:8050")
    uvicorn.run(app, host="127.0.0.1", port=8050)
