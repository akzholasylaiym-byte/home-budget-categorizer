"""Record the 2–3 minute backup demo video automatically.

    python -m pip install playwright      # once
    python -m scripts.record_demo         # starts the app, drives Edge/Chrome, saves demo_video/demo.mp4 (or .webm)

The script starts the app itself, uploads a synthetic statement with the Upload button, uses hybrid mode
when a Groq key is in .env (the LLM labels unknown merchants live), clicks through every tab with captions,
and shows the evaluation results. It only uses synthetic data from data/sample — never a real statement.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.llm import LLMClient  # noqa: E402

PORT = 8599
URL = f"http://localhost:{PORT}"
OUT_DIR = ROOT / "demo_video"
W, H = 1280, 720

CAPTION_JS = """
(text) => {
  let el = document.getElementById('demo-caption');
  if (!el) {
    el = document.createElement('div'); el.id = 'demo-caption';
    el.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:86%;' +
      'background:rgba(17,24,39,.9);color:#fff;font:600 19px/1.4 system-ui,Segoe UI,sans-serif;' +
      'padding:12px 22px;border-radius:12px;z-index:99999;text-align:center;box-shadow:0 8px 28px rgba(0,0,0,.25);' +
      'transition:opacity .3s';
    document.body.appendChild(el);
  }
  el.innerHTML = text; el.style.opacity = text ? 1 : 0;
}
"""

CARD = """<html><head><meta charset="utf-8"><style>
body{margin:0;width:%(w)dpx;height:%(h)dpx;font-family:system-ui,'Segoe UI',sans-serif;color:#1B2430;background:#F6F8FB;
 display:flex;align-items:center;justify-content:center}
.c{width:1080px} .hero{background:linear-gradient(120deg,#0F9D8A,#2563EB);color:#fff;border-radius:24px;padding:50px 60px}
h1{font-size:50px;margin:0 0 12px} h2{font-size:34px;margin:0 0 20px} p{font-size:22px;line-height:1.45;margin:6px 0}
.m{color:#667085} .row{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:14px 0}
.b{background:#fff;border:1px solid #E4E8EE;border-radius:14px;padding:12px 18px;font-size:20px;font-weight:600}
.a{font-size:26px;color:#0F9D8A} table{border-collapse:collapse;width:100%%;font-size:21px;background:#fff}
td,th{padding:11px 16px;border-bottom:1px solid #EEF1F5;text-align:left} th{background:#E8F6F3;color:#0B7A6B}
.best td{background:#ECFDF3;font-weight:700} code{background:#E8F6F3;padding:1px 8px;border-radius:6px}
</style></head><body><div class="c">%(body)s</div></body></html>"""


def card(body: str) -> str:
    return CARD % {"w": W, "h": H, "body": body}


def eval_card() -> str:
    """Evaluation numbers from eval/results.json (written by python -m eval.run_eval --llm)."""
    rows = {"rules": ("Rules only", 0.834, 0), "llm": ("LLM only", 0.651, 2), "hybrid": ("Hybrid: rules → cache → LLM", 1.0, 1)}
    res_path = ROOT / "eval" / "results.json"
    anomaly, budget = (0.788, 0.867), (37.4, 42.4)
    if res_path.exists():
        res = json.loads(res_path.read_text(encoding="utf-8"))
        for r in res.get("categorization", []):
            if r["method"] in rows:
                rows[r["method"]] = (rows[r["method"]][0], r["accuracy"], r["llm_calls"])
        a, b = res.get("anomaly", {}), res.get("budget", {})
        anomaly = (a.get("precision", anomaly[0]), a.get("recall", anomaly[1]))
        budget = (b.get("median_mape", budget[0]), b.get("naive_mape", budget[1]))
    trs = "".join(
        f'<tr class="{"best" if k == "hybrid" else ""}"><td>{n}</td><td>{acc:.3f}</td><td>{calls}</td></tr>'
        for k, (n, acc, calls) in rows.items()
    )
    return card(
        "<h2>Evaluation of the AI feature</h2>"
        f"<table><tr><th>Categorization, 235 labelled transactions</th><th>Accuracy</th><th>LLM calls</th></tr>{trs}</table>"
        f"<p style='margin-top:18px'>Anomalies: precision {anomaly[0]:.2f}, recall {anomaly[1]:.2f} on 150 injected anomalies</p>"
        f"<p>Budget backtest: 3-month median MAPE {budget[0]}% vs last month {budget[1]}%</p>"
        "<p class='m'>Real Kaspi Gold statement: 77/77 transactions, totals match the bank summary · details in EVALUATION.md</p>"
    )


def wait_for_server(timeout: int = 90) -> None:
    start = time.time()
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2) as r:
                if r.status == 200:
                    return
        except OSError:
            time.sleep(1)
    raise SystemExit("The app did not start. Run `python -m streamlit run app/main.py` to see the error.")


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def launch_browser(p):
    """Prefer the browsers every Windows laptop already has; no extra download needed."""
    for kwargs in ({"channel": "msedge"}, {"channel": "chrome"}, {}):
        try:
            return p.chromium.launch(headless=os.getenv("DEMO_HEADLESS") == "1", **kwargs)
        except Exception:  # noqa: BLE001 - try the next browser
            continue
    raise SystemExit("No browser found. Install Edge/Chrome or run: python -m playwright install chromium")


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("Install Playwright first:  python -m pip install playwright")

    llm_on = LLMClient.from_env().available
    if not port_free(PORT):
        raise SystemExit(f"Port {PORT} is busy. Close the other app window/terminal and try again.")
    cache = ROOT / "data" / "cache.sqlite"
    if cache.exists():
        cache.unlink()  # start with an empty cache so the LLM is called live in the video
    OUT_DIR.mkdir(exist_ok=True)
    for old in OUT_DIR.glob("*.webm"):
        old.unlink()

    print("Starting the app…", "(hybrid mode with LLM)" if llm_on else "(no valid key in .env: rules-only mode)")
    app = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app/main.py", "--server.headless", "true",
         "--server.port", str(PORT), "--client.toolbarMode", "viewer", "--browser.gatherUsageStats", "false"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_server()
        with sync_playwright() as p:
            browser = launch_browser(p)
            ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT_DIR),
                                      record_video_size={"width": W, "height": H})
            pg = ctx.new_page()
            run_scenes(pg, llm_on)
            ctx.close()
            browser.close()
    finally:
        app.terminate()

    videos = sorted(OUT_DIR.glob("*.webm"), key=lambda f: f.stat().st_mtime)
    if not videos:
        raise SystemExit("No video was recorded.")
    webm = OUT_DIR / "demo.webm"
    videos[-1].replace(webm)
    final = webm
    if shutil.which("ffmpeg"):
        mp4 = OUT_DIR / "demo.mp4"
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264", "-crf", "20",
                            "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)])
        if r.returncode == 0:
            final = mp4
    print(f"\nDone! Video saved to: {final}")


def run_scenes(pg, llm_on: bool) -> None:
    def say(text: str, seconds: float) -> None:
        pg.evaluate(CAPTION_JS, text)
        pg.wait_for_timeout(int(seconds * 1000))

    def scroll(total: int, steps: int = 25) -> None:
        pg.mouse.move(W * 0.62, H * 0.55)
        for _ in range(steps):
            pg.mouse.wheel(0, total / steps)
            pg.wait_for_timeout(45)
        pg.wait_for_timeout(500)

    def top() -> None:
        pg.evaluate("()=>{const m=document.querySelector('[data-testid=\"stMain\"]');if(m)m.scrollTo({top:0});window.scrollTo(0,0)}")
        pg.wait_for_timeout(600)

    def tab(i: int) -> None:
        top()
        pg.get_by_role("tab").nth(i).click()
        pg.wait_for_timeout(1500)

    # 1. Title
    pg.set_content(card(
        "<div class='hero'><h1>💰 Smart Home Budget</h1>"
        "<p>Bank statement → categories → unusual spending → next-month budget</p>"
        "<p style='opacity:.85;margin-top:26px'>CSS4007 Final Project · Narxoz University · Asylaiym & Asel</p></div>"))
    pg.wait_for_timeout(5000)

    # 2. Open the app
    pg.goto(URL)
    pg.wait_for_selector("text=Smart Home Budget", timeout=60000)
    pg.wait_for_timeout(2500)
    if llm_on:
        say("The app runs locally. The sidebar shows the LLM is connected (Groq, gpt-oss-120b); hybrid mode is on", 6)
    else:
        say("The app runs locally. No API key in .env, so this recording uses rules-only mode", 6)

    # 3. Start from an empty page, then upload a statement with the real Upload button
    pg.locator('[data-testid="stSidebar"] [data-testid="stSelectbox"]').click()
    pg.get_by_role("option", name="—").click()
    pg.wait_for_timeout(2000)
    say("Upload a bank statement: Kaspi, Halyk or any CSV/PDF. Here a synthetic 6-month Kaspi export", 4)
    pg.locator('[data-testid="stFileUploader"] input[type="file"]').set_input_files(
        str(ROOT / "data" / "sample" / "kaspi_statement.csv"))
    pg.wait_for_selector("text=Transactions", timeout=120000)
    pg.wait_for_timeout(3500)
    if llm_on:
        say("408 transactions. Rules label most of them; only unknown merchants go to the LLM — in one batch call", 7)
    else:
        say("408 transactions. Rules label 82% of them; with a key the unknown ones go to the LLM", 7)

    # 4. Overview
    scroll(420)
    say("Where the money goes: share of each category over 6 months", 6)
    scroll(560)
    say("Spending by month and category. Every number is computed in code, never by the LLM", 6)

    # 5. Transactions
    tab(1)
    scroll(260)
    if llm_on:
        say("Every transaction in one table. Column Source shows who decided: rule, cache or llm", 7)
    else:
        say("Every transaction in one table. Column Source shows who decided: rule, cache, llm or fallback", 7)
    say("Names, phones, card numbers and IBANs are masked before anything is sent to the LLM", 5)

    # 6. Anomalies
    tab(2)
    scroll(260)
    say("Unusual transactions are found by statistics: median/MAD, duplicates, large first purchases", 7)
    say("The LLM only writes the explanation — it never decides what is suspicious", 4)

    # 7. Budget
    tab(3)
    scroll(260)
    say("Next-month budget = regular payments (rent, subscriptions) + median of the last 3 months", 7)
    scroll(380)
    say("Each category against last month; ⚠ marks where last month went over the budget", 6)

    # 8. PDF
    top()
    pg.locator('[data-testid="stFileUploader"] input[type="file"]').set_input_files(
        str(ROOT / "data" / "sample" / "statement.pdf"))
    pg.wait_for_timeout(4500)
    say("PDF statements work too: the parser finds the transaction table, skips summaries, joins wrapped lines", 6)

    # 9. How it works, evaluation, agent, end
    pg.set_content(card(
        "<h2>How it works</h2><div class='row'><span class='b'>📄 CSV / PDF</span><span class='a'>→</span>"
        "<span class='b'>🧹 parse + mask</span><span class='a'>→</span><span class='b'>🏷️ rules → cache → LLM</span>"
        "<span class='a'>→</span><span class='b'>🚨 anomalies</span><span class='a'>→</span><span class='b'>🎯 budget</span></div>"
        "<p>The LLM only labels merchants the rules do not know, 25 per call, as JSON checked against 16 categories.</p>"
        "<p>Arithmetic and anomaly decisions are done in code. Personal data never reaches the LLM.</p>"))
    pg.wait_for_timeout(9000)
    pg.set_content(eval_card())
    pg.wait_for_timeout(12000)
    pg.set_content(card(
        "<h2>Built with an AI coding agent</h2>"
        "<p>Claude (Anthropic) wrote most of the code from our rules in <code>CLAUDE.md</code>; we ran, reviewed and tested it.</p>"
        "<p>11 agent mistakes were found and fixed: wrong dates, a broken evaluation, false alarms, SSL on Windows, "
        "the real Kaspi PDF format. All are in <code>DECISIONS.md</code>.</p>"
        "<p class='m'>52 tests run on every push (GitHub Actions) · README runs from a clean machine</p>"))
    pg.wait_for_timeout(9000)
    pg.set_content(card(
        "<div class='hero'><h1>Thank you!</h1><p>github.com/akzholasylaiym-byte/home-budget-categorizer</p>"
        "<p style='opacity:.85'>tag v1.0</p></div>"))
    pg.wait_for_timeout(5000)


if __name__ == "__main__":
    main()
