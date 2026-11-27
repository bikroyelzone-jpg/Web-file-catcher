#!/usr/bin/env python3
"""
WEB FILE CATCHER v1.0
Universal web resource, code, asset, 3D model, and connected-site inspector.
"""

import argparse
import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

__version__ = "1.0.0"

# ================= ANSI PALETTE =================
G = "\033[38;5;46m"     # Hacker Neon Green
DG = "\033[38;5;22m"    # Dark Green
C = "\033[38;5;51m"     # Cyber Cyan
R = "\033[38;5;196m"    # Alert Red
Y = "\033[38;5;226m"    # Warning Yellow
M = "\033[38;5;201m"    # Magenta Accent
W = "\033[38;5;255m"    # Bright White
GR = "\033[38;5;242m"   # Gray
B = "\033[1m"           # Bold
RST = "\033[0m"

CODE_EXTS = {
    ".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx",
    ".jsx", ".json", ".xml", ".svg", ".wasm", ".php", ".py"
}

MODEL_EXTS = {
    ".glb", ".gltf", ".fbx", ".obj", ".dae", ".stl",
    ".ply", ".usdz", ".babylon", ".3ds"
}

ASSET_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp",
    ".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".bin"
}

USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)


def get_default_output_base() -> Path:
    """Choose a writable output directory (Android Download if available, else CWD)."""
    for candidate in [
        Path("/sdcard/Download"),
        Path("/storage/emulated/0/Download"),
        Path.home() / "Downloads",
        Path.home() / "storage/downloads",
    ]:
        if candidate.exists() and os.access(candidate, os.W_OK):
            return candidate
    return Path.cwd()


def print_top_header():
    os.system("cls" if os.name == "nt" else "clear")
    print(f"{B}{C}")
    print("  ██╗    ██╗███████╗██████╗     ███████╗██╗██╗     ███████╗")
    print("  ██║    ██║██╔════╝██╔══██╗    ██╔════╝██║██║     ██╔════╝")
    print("  ██║ █╗ ██║█████╗  ██████╔╝    █████╗  ██║██║     █████╗  ")
    print("  ██║███╗██║██╔══╝  ██╔══██╗    ██╔══╝  ██║██║     ██╔══╝  ")
    print("  ╚███╔███╔╝███████╗██████╔╝    ██║     ██║███████╗███████╗")
    print("   ╚══╝╚══╝ ╚══════╝╚═════╝     ╚═╝     ╚═╝╚══════╝╚══════╝")
    print("   ██████╗ █████╗ ████████╗ ██████╗██╗  ██╗███████╗██████╗ ")
    print("  ██╔════╝██╔══██╗╚══██╔══╝██╔════╝██║  ██║██╔════╝██╔══██╗")
    print("  ██║     ███████║   ██║   ██║     ███████║█████╗  ██████╔╝")
    print("  ██║     ██╔══██║   ██║   ██║     ██╔══██║██╔══╝  ██╔══██╗")
    print("  ╚██████╗██║  ██║   ██║   ╚██████╗██║  ██║███████╗██║  ██║")
    print(f"   ╚═════╝╚═╝  ╚═╝   ╚═╝    ╚═════╝╚═╝  ╚═╝╚══════╝╚══════╝{RST}")
    print(f"{DG}{'═' * 62}{RST}")


def print_hacker_env(target_label: str = "NONE"):
    print(f"\n{DG}┌──[{G}operator@web-catcher{DG}]──[{C}v{__version__}{DG}]──[{Y}NET_INSPECTOR{DG}]")
    print(f"{DG}│ {G}target_site  :{W} {target_label}")
    print(f"{DG}│ {G}scopes       :{C} CODE / ASSETS / 3D_MODELS / CONNECTED_SITES")
    print(f"{DG}│ {G}env_state    :{G} READY // WEB_HOOK_ACTIVE{RST}")


def normalize_url(raw_url: str) -> str | None:
    cleaned = raw_url.strip().strip('"').strip("'")
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        cleaned = "https://" + cleaned
    parsed = urllib.parse.urlparse(cleaned)
    if not parsed.netloc:
        return None
    return cleaned


def fetch_bytes(url: str, timeout: int = 12) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        content_type = resp.headers.get("Content-Type", "")
        data = resp.read(3 * 1024 * 1024)
        return data, content_type


def classify_url(url: str, content_type: str = "", data: bytes = b"") -> str:
    parsed = urllib.parse.urlparse(url)
    ext = Path(parsed.path).suffix.lower()
    ct_lower = content_type.lower()

    if ext in MODEL_EXTS or (len(data) >= 4 and data[:4] == b"glTF"):
        return "model"
    if ext in CODE_EXTS or any(k in ct_lower for k in ("javascript", "text/html", "text/css", "json", "xml")):
        return "code"
    if ext in ASSET_EXTS or any(k in ct_lower for k in ("image/", "audio/", "video/", "font/")):
        return "asset"
    return "asset"


def extract_all_urls_from_text(text: str, base_url: str) -> list[str]:
    raw_matches = set()

    # HTML attributes & CSS url()
    attr_patterns = [
        r"""(?:src|href|data-src|poster|action)\s*=\s*["']([^"']+)["']""",
        r"""url\(\s*["']?([^"')]+)["']?\s*\)""",
        r"""https?://[^\s"'<>\\)\]}]+""",
    ]
    for pat in attr_patterns:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            item = m.strip()
            if not item or item.startswith(("data:", "javascript:", "mailto:", "tel:", "#")):
                continue
            full = urllib.parse.urljoin(base_url, item)
            p = urllib.parse.urlparse(full)
            if p.scheme in ("http", "https") and p.netloc:
                raw_matches.add(full)

    return sorted(raw_matches)


def analyze_website(start_url: str) -> dict:
    parsed_root = urllib.parse.urlparse(start_url)
    root_host = parsed_root.netloc.lower()

    report = {
        "start_url": start_url,
        "root_host": root_host,
        "html_text": "",
        "code_resources": [],
        "asset_resources": [],
        "model_resources": [],
        "connected_sites": {
            "script_cdn_hosts": set(),
            "api_endpoint_hosts": set(),
            "iframe_embed_hosts": set(),
            "external_link_hosts": set(),
            "all_connected_hosts": set(),
        },
        "downloaded_payloads": {},
    }

    html_bytes, html_ct = fetch_bytes(start_url)
    html_text = html_bytes.decode("utf-8", errors="ignore")
    report["html_text"] = html_text
    report["downloaded_payloads"]["index.html"] = html_bytes
    report["code_resources"].append({
        "url": start_url,
        "local_name": "index.html",
        "size": len(html_bytes),
        "type": "code",
    })

    # Extract iframes specifically
    for iframe_src in re.findall(r"""<iframe[^>]+src\s*=\s*["']([^"']+)["']""", html_text, flags=re.IGNORECASE):
        full_if = urllib.parse.urljoin(start_url, iframe_src.strip())
        ihost = urllib.parse.urlparse(full_if).netloc.lower()
        if ihost and ihost != root_host:
            report["connected_sites"]["iframe_embed_hosts"].add(ihost)
            report["connected_sites"]["all_connected_hosts"].add(ihost)

    discovered_urls = extract_all_urls_from_text(html_text, start_url)

    # Categorize URLs and hosts
    for u in discovered_urls:
        p = urllib.parse.urlparse(u)
        host = p.netloc.lower()
        path_lower = p.path.lower()
        ext = Path(p.path).suffix.lower()

        if host and host != root_host:
            report["connected_sites"]["all_connected_hosts"].add(host)
            if ext in {".js", ".mjs", ".css"} or any(k in host for k in ("cdn", "static", "unpkg", "jsdelivr", "cdnjs", "fonts")):
                report["connected_sites"]["script_cdn_hosts"].add(host)
            elif any(k in path_lower for k in ("/api", "/v1", "/v2", "/v3", "graphql", "endpoint", "auth", "socket")):
                report["connected_sites"]["api_endpoint_hosts"].add(host)
            else:
                report["connected_sites"]["external_link_hosts"].add(host)

        if any(k in path_lower for k in ("/api", "/v1", "/v2", "/v3", "graphql", "socket")) and host:
            report["connected_sites"]["api_endpoint_hosts"].add(host)

    # Fetch up to 35 unique asset/code/model URLs for inspection & saving
    seen_names = {"index.html"}
    fetch_count = 0

    for u in discovered_urls:
        if fetch_count >= 35:
            break
        p = urllib.parse.urlparse(u)
        ext = Path(p.path).suffix.lower()
        if ext not in (CODE_EXTS | MODEL_EXTS | ASSET_EXTS):
            continue

        base_fname = Path(p.path).name or f"resource_{fetch_count + 1}{ext or '.bin'}"
        safe_fname = re.sub(r"[^A-Za-z0-9._-]", "_", base_fname)
        if safe_fname in seen_names:
            safe_fname = f"{fetch_count + 1}_{safe_fname}"
        seen_names.add(safe_fname)

        try:
            bdata, bct = fetch_bytes(u, timeout=8)
        except Exception:
            continue

        fetch_count += 1
        cat = classify_url(u, bct, bdata)
        entry = {
            "url": u,
            "local_name": safe_fname,
            "size": len(bdata),
            "type": cat,
        }
        report["downloaded_payloads"][safe_fname] = bdata

        if cat == "model":
            report["model_resources"].append(entry)
        elif cat == "code":
            report["code_resources"].append(entry)
        else:
            report["asset_resources"].append(entry)

        # Also inspect JS/CSS for additional connected domains
        if cat == "code" and len(bdata) < 600_000:
            sub_text = bdata.decode("utf-8", errors="ignore")
            for sub_u in extract_all_urls_from_text(sub_text, u):
                sub_host = urllib.parse.urlparse(sub_u).netloc.lower()
                if sub_host and sub_host != root_host:
                    report["connected_sites"]["all_connected_hosts"].add(sub_host)
                    report["connected_sites"]["script_cdn_hosts"].add(sub_host)

    return report


def print_resource_list(title: str, color: str, items: list[dict], limit: int = 10):
    print(f"\n{color}[+] {title} ({len(items)}){RST}")
    if not items:
        print(f"  {GR}(none fetched){RST}")
        return
    for idx, item in enumerate(items[:limit], start=1):
        print(f"  {W}{idx:02d}.{RST} {item['local_name']} {GR}[{item['size']} B]{RST}")
    if len(items) > limit:
        print(f"  {GR}... +{len(items) - limit} more items{RST}")


def print_connected_sites(conn: dict):
    all_hosts = sorted(conn["all_connected_hosts"])
    print(f"\n{M}[+] CONNECTED SITES / DOMAINS ({len(all_hosts)}){RST}")
    if not all_hosts:
        print(f"  {GR}(no external connected sites detected){RST}")
        return

    for idx, h in enumerate(all_hosts[:15], start=1):
        tags = []
        if h in conn["script_cdn_hosts"]:
            tags.append("CDN/SCRIPT")
        if h in conn["api_endpoint_hosts"]:
            tags.append("API")
        if h in conn["iframe_embed_hosts"]:
            tags.append("IFRAME")
        tag_str = f" {Y}[{', '.join(tags)}]{RST}" if tags else f" {GR}[LINKED]{RST}"
        print(f"  {W}{idx:02d}.{RST} {C}{h}{RST}{tag_str}")

    if len(all_hosts) > 15:
        print(f"  {GR}... +{len(all_hosts) - 15} more connected sites{RST}")


def save_web_dump(report: dict, custom_out: Path | None = None) -> Path:
    base_out = custom_out if custom_out else get_default_output_base()
    clean_host = re.sub(r"[^A-Za-z0-9._-]", "_", report["root_host"])
    out_dir = base_out / f"WebFileCatcher_{clean_host}"

    code_dir = out_dir / "code_files"
    asset_dir = out_dir / "asset_files"
    model_dir = out_dir / "models_files"
    info_dir = out_dir / "site_connections"

    for d in (code_dir, asset_dir, model_dir, info_dir):
        d.mkdir(parents=True, exist_ok=True)

    payloads = report["downloaded_payloads"]

    for item in report["code_resources"]:
        fname = item["local_name"]
        if fname in payloads:
            with open(code_dir / fname, "wb") as f:
                f.write(payloads[fname])

    for item in report["asset_resources"]:
        fname = item["local_name"]
        if fname in payloads:
            with open(asset_dir / fname, "wb") as f:
                f.write(payloads[fname])

    for item in report["model_resources"]:
        fname = item["local_name"]
        if fname in payloads:
            with open(model_dir / fname, "wb") as f:
                f.write(payloads[fname])

    summary = {
        "tool": "WEB FILE CATCHER",
        "version": __version__,
        "target_url": report["start_url"],
        "root_domain": report["root_host"],
        "counts": {
            "code_files": len(report["code_resources"]),
            "asset_files": len(report["asset_resources"]),
            "model_files": len(report["model_resources"]),
            "connected_sites": len(report["connected_sites"]["all_connected_hosts"]),
        },
        "connected_sites": {
            "all_connected_hosts": sorted(report["connected_sites"]["all_connected_hosts"]),
            "script_cdn_hosts": sorted(report["connected_sites"]["script_cdn_hosts"]),
            "api_endpoint_hosts": sorted(report["connected_sites"]["api_endpoint_hosts"]),
            "iframe_embed_hosts": sorted(report["connected_sites"]["iframe_embed_hosts"]),
            "external_link_hosts": sorted(report["connected_sites"]["external_link_hosts"]),
        },
    }
    with open(info_dir / "connected_sites.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\n{G}[✓] SAVED SUCCESSFULLY!{RST}")
    print(f"  {W}Save Location   :{C} {out_dir}{RST}")
    print(f"    ├── {Y}code_files/{RST}")
    print(f"    ├── {Y}asset_files/{RST}")
    print(f"    ├── {Y}models_files/{RST}")
    print(f"    └── {Y}site_connections/connected_sites.json{RST}")
    return out_dir


def live_web_review(report: dict):
    print(f"\n{C}═══ LIVE WEB & CONNECTION REVIEW ═══{RST}")
    print(f"  {W}Target URL      :{G} {report['start_url']}{RST}")
    print(f"  {W}Root Domain     :{C} {report['root_host']}{RST}")
    print(f"  {W}Code Files      :{G} {len(report['code_resources'])}{RST}")
    print(f"  {W}Asset Files     :{C} {len(report['asset_resources'])}{RST}")
    print(f"  {W}Model Files     :{M} {len(report['model_resources'])}{RST}")
    print(f"  {W}Connected Sites :{Y} {len(report['connected_sites']['all_connected_hosts'])}{RST}")

    # Serve captured index.html locally on a free port for live preview
    preview_dir = Path(tempfile.gettempdir()) / f"web_catcher_preview_{os.getpid()}"
    preview_dir.mkdir(parents=True, exist_ok=True)
    for fname, bdata in report["downloaded_payloads"].items():
        with open(preview_dir / fname, "wb") as f:
            f.write(bdata)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(preview_dir), **kwargs)

        def log_message(self, format, *args):
            pass

    try:
        httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        local_url = f"http://127.0.0.1:{port}/index.html"
        print(f"\n  {G}[+] Local Live Preview Server:{W} {local_url}{RST}")

        open_now = input(f"  {W}ব্রাউজারে ওপেন করতে চাও? (y/n): {G}").strip().lower()
        print(RST, end="")
        if open_now == "y":
            for opener in ("termux-open-url", "xdg-open", "open"):
                try:
                    res = subprocess.run([opener, local_url], capture_output=True, text=True, timeout=6)
                    if res.returncode == 0:
                        print(f"  {G}[+] Opened in browser via {opener}.{RST}")
                        break
                except Exception:
                    continue
            else:
                print(f"  {Y}[i] ব্রাউজারে গিয়ে এই লিংকটি খোলো: {W}{local_url}{RST}")

        input(f"  {GR}Local preview সার্ভার বন্ধ করতে Enter চাপুন...{RST}")
        httpd.shutdown()
        httpd.server_close()
    except Exception as e:
        print(f"  {R}[!] Preview server error: {e}{RST}")


def run_session(initial_target: str | None = None, custom_out: Path | None = None):
    while True:
        print_top_header()
        print_hacker_env("SCANNING_READY")

        if initial_target:
            raw_url = initial_target
            initial_target = None
            print(f"\n{G}operator@web-catcher:~# {W}catch {raw_url}{RST}")
        else:
            raw_url = input(f"\n{G}operator@web-catcher:~# {W}target url-> ").strip()
            print(RST, end="")

        target_url = normalize_url(raw_url)
        if not target_url:
            print(f"\n{R}[-] Invalid URL '{raw_url}'. (Example: https://example.com){RST}")
            retry = input(f"\n{Y}Press Enter to retry, or type 'exit' to quit: {W}").strip().lower()
            print(RST, end="")
            if retry == "exit":
                return
            continue

        print(f"\n{G}[+] Target Locked:{W} {target_url}{RST}")
        print(f"{G}[*] Catching code, assets, 3D models, and connected sites...{RST}")

        try:
            report = analyze_website(target_url)
        except urllib.error.URLError as e:
            print(f"\n{R}[-] Network/URL error: {e}{RST}")
            input(f"\n{GR}Press Enter to continue...{RST}")
            continue
        except Exception as e:
            print(f"\n{R}[-] Inspection failed: {e}{RST}")
            input(f"\n{GR}Press Enter to continue...{RST}")
            continue

        print_resource_list("CODE FILES", G, report["code_resources"])
        print_resource_list("ASSET FILES", C, report["asset_resources"])
        print_resource_list("MODELS FILES", M, report["model_resources"])
        print_connected_sites(report["connected_sites"])

        print(f"\n{DG}{'─' * 62}{RST}")
        print(f"{W}want to save in phon  then click {G}1{RST}")
        print(f"{W}want to live app  review click {C}2{RST}")
        print(f"{W}want to exit and start new click {Y}3{RST}")

        action = input(f"\n{G}operator@web-catcher:~/action# {W}").strip()
        print(RST, end="")

        if action == "1":
            save_web_dump(report, custom_out=custom_out)
            next_step = input(f"\n{C}Press Enter for next site, or type 'exit' to quit: {W}").strip().lower()
            print(RST, end="")
            if next_step == "exit":
                return
        elif action == "2":
            live_web_review(report)
            input(f"\n{GR}Press Enter to return to menu...{RST}")
        elif action == "3":
            print(f"\n{Y}[*] Resetting environment for new target...{RST}")
            continue
        else:
            print(f"\n{R}[!] Invalid option (choose 1, 2, or 3).{RST}")
            input(f"\n{GR}Press Enter to continue...{RST}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="web_file_catcher.py",
        description="Universal web file, code, 3D model, and connected-site catcher.",
    )
    parser.add_argument("url", nargs="?", help="Target website URL or domain (e.g. https://example.com)")
    parser.add_argument("-o", "--out", type=Path, default=None, help="Custom output base directory")
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args()


def main():
    args = parse_args()
    try:
        run_session(initial_target=args.url, custom_out=args.out)
    except KeyboardInterrupt:
        print(f"\n{R}[!] Session terminated.{RST}")


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""
WEB FILE CATCHER v1.0
Universal web resource, code, asset, 3D model, and connected-site inspector.
"""

import argparse
import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

__version__ = "1.0.0"

# ================= ANSI PALETTE =================
G = "\033[38;5;46m"     # Hacker Neon Green
DG = "\033[38;5;22m"    # Dark Green
C = "\033[38;5;51m"     # Cyber Cyan
R = "\033[38;5;196m"    # Alert Red
Y = "\033[38;5;226m"    # Warning Yellow
M = "\033[38;5;201m"    # Magenta Accent
W = "\033[38;5;255m"    # Bright White
GR = "\033[38;5;242m"   # Gray
B = "\033[1m"           # Bold
RST = "\033[0m"

CODE_EXTS = {
    ".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx",
    ".jsx", ".json", ".xml", ".svg", ".wasm", ".php", ".py"
}

MODEL_EXTS = {
    ".glb", ".gltf", ".fbx", ".obj", ".dae", ".stl",
    ".ply", ".usdz", ".babylon", ".3ds"
}

ASSET_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp",
    ".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".bin"
}

USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)


def get_default_output_base() -> Path:
    """Choose a writable output directory (Android Download if available, else CWD)."""
    for candidate in [
        Path("/sdcard/Download"),
        Path("/storage/emulated/0/Download"),
        Path.home() / "Downloads",
        Path.home() / "storage/downloads",
    ]:
        if candidate.exists() and os.access(candidate, os.W_OK):
            return candidate
    return Path.cwd()


def print_top_header():
    os.system("cls" if os.name == "nt" else "clear")
    print(f"{B}{C}")
    print("  ██╗    ██╗███████╗██████╗     ███████╗██╗██╗     ███████╗")
    print("  ██║    ██║██╔════╝██╔══██╗    ██╔════╝██║██║     ██╔════╝")
    print("  ██║ █╗ ██║█████╗  ██████╔╝    █████╗  ██║██║     █████╗  ")
    print("  ██║███╗██║██╔══╝  ██╔══██╗    ██╔══╝  ██║██║     ██╔══╝  ")
    print("  ╚███╔███╔╝███████╗██████╔╝    ██║     ██║███████╗███████╗")
    print("   ╚══╝╚══╝ ╚══════╝╚═════╝     ╚═╝     ╚═╝╚══════╝╚══════╝")
    print("   ██████╗ █████╗ ████████╗ ██████╗██╗  ██╗███████╗██████╗ ")
    print("  ██╔════╝██╔══██╗╚══██╔══╝██╔════╝██║  ██║██╔════╝██╔══██╗")
    print("  ██║     ███████║   ██║   ██║     ███████║█████╗  ██████╔╝")
    print("  ██║     ██╔══██║   ██║   ██║     ██╔══██║██╔══╝  ██╔══██╗")
    print("  ╚██████╗██║  ██║   ██║   ╚██████╗██║  ██║███████╗██║  ██║")
    print(f"   ╚═════╝╚═╝  ╚═╝   ╚═╝    ╚═════╝╚═╝  ╚═╝╚══════╝╚══════╝{RST}")
    print(f"{DG}{'═' * 62}{RST}")


def print_hacker_env(target_label: str = "NONE"):
    print(f"\n{DG}┌──[{G}operator@web-catcher{DG}]──[{C}v{__version__}{DG}]──[{Y}NET_INSPECTOR{DG}]")
    print(f"{DG}│ {G}target_site  :{W} {target_label}")
    print(f"{DG}│ {G}scopes       :{C} CODE / ASSETS / 3D_MODELS / CONNECTED_SITES")
    print(f"{DG}│ {G}env_state    :{G} READY // WEB_HOOK_ACTIVE{RST}")


def normalize_url(raw_url: str) -> str | None:
    cleaned = raw_url.strip().strip('"').strip("'")
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        cleaned = "https://" + cleaned
    parsed = urllib.parse.urlparse(cleaned)
    if not parsed.netloc:
        return None
    return cleaned


def fetch_bytes(url: str, timeout: int = 12) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        content_type = resp.headers.get("Content-Type", "")
        data = resp.read(3 * 1024 * 1024)
        return data, content_type


def classify_url(url: str, content_type: str = "", data: bytes = b"") -> str:
    parsed = urllib.parse.urlparse(url)
    ext = Path(parsed.path).suffix.lower()
    ct_lower = content_type.lower()

    if ext in MODEL_EXTS or (len(data) >= 4 and data[:4] == b"glTF"):
        return "model"
    if ext in CODE_EXTS or any(k in ct_lower for k in ("javascript", "text/html", "text/css", "json", "xml")):
        return "code"
    if ext in ASSET_EXTS or any(k in ct_lower for k in ("image/", "audio/", "video/", "font/")):
        return "asset"
    return "asset"


def extract_all_urls_from_text(text: str, base_url: str) -> list[str]:
    raw_matches = set()

    # HTML attributes & CSS url()
    attr_patterns = [
        r"""(?:src|href|data-src|poster|action)\s*=\s*["']([^"']+)["']""",
        r"""url\(\s*["']?([^"')]+)["']?\s*\)""",
        r"""https?://[^\s"'<>\\)\]}]+""",
    ]
    for pat in attr_patterns:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            item = m.strip()
            if not item or item.startswith(("data:", "javascript:", "mailto:", "tel:", "#")):
                continue
            full = urllib.parse.urljoin(base_url, item)
            p = urllib.parse.urlparse(full)
            if p.scheme in ("http", "https") and p.netloc:
                raw_matches.add(full)

    return sorted(raw_matches)


def analyze_website(start_url: str) -> dict:
    parsed_root = urllib.parse.urlparse(start_url)
    root_host = parsed_root.netloc.lower()

    report = {
        "start_url": start_url,
        "root_host": root_host,
        "html_text": "",
        "code_resources": [],
        "asset_resources": [],
        "model_resources": [],
        "connected_sites": {
            "script_cdn_hosts": set(),
            "api_endpoint_hosts": set(),
            "iframe_embed_hosts": set(),
            "external_link_hosts": set(),
            "all_connected_hosts": set(),
        },
        "downloaded_payloads": {},
    }

    html_bytes, html_ct = fetch_bytes(start_url)
    html_text = html_bytes.decode("utf-8", errors="ignore")
    report["html_text"] = html_text
    report["downloaded_payloads"]["index.html"] = html_bytes
    report["code_resources"].append({
        "url": start_url,
        "local_name": "index.html",
        "size": len(html_bytes),
        "type": "code",
    })

    # Extract iframes specifically
    for iframe_src in re.findall(r"""<iframe[^>]+src\s*=\s*["']([^"']+)["']""", html_text, flags=re.IGNORECASE):
        full_if = urllib.parse.urljoin(start_url, iframe_src.strip())
        ihost = urllib.parse.urlparse(full_if).netloc.lower()
        if ihost and ihost != root_host:
            report["connected_sites"]["iframe_embed_hosts"].add(ihost)
            report["connected_sites"]["all_connected_hosts"].add(ihost)

    discovered_urls = extract_all_urls_from_text(html_text, start_url)

    # Categorize URLs and hosts
    for u in discovered_urls:
        p = urllib.parse.urlparse(u)
        host = p.netloc.lower()
        path_lower = p.path.lower()
        ext = Path(p.path).suffix.lower()

        if host and host != root_host:
            report["connected_sites"]["all_connected_hosts"].add(host)
            if ext in {".js", ".mjs", ".css"} or any(k in host for k in ("cdn", "static", "unpkg", "jsdelivr", "cdnjs", "fonts")):
                report["connected_sites"]["script_cdn_hosts"].add(host)
            elif any(k in path_lower for k in ("/api", "/v1", "/v2", "/v3", "graphql", "endpoint", "auth", "socket")):
                report["connected_sites"]["api_endpoint_hosts"].add(host)
            else:
                report["connected_sites"]["external_link_hosts"].add(host)

        if any(k in path_lower for k in ("/api", "/v1", "/v2", "/v3", "graphql", "socket")) and host:
            report["connected_sites"]["api_endpoint_hosts"].add(host)

    # Fetch up to 35 unique asset/code/model URLs for inspection & saving
    seen_names = {"index.html"}
    fetch_count = 0

    for u in discovered_urls:
        if fetch_count >= 35:
            break
        p = urllib.parse.urlparse(u)
        ext = Path(p.path).suffix.lower()
        if ext not in (CODE_EXTS | MODEL_EXTS | ASSET_EXTS):
            continue

        base_fname = Path(p.path).name or f"resource_{fetch_count + 1}{ext or '.bin'}"
        safe_fname = re.sub(r"[^A-Za-z0-9._-]", "_", base_fname)
        if safe_fname in seen_names:
            safe_fname = f"{fetch_count + 1}_{safe_fname}"
        seen_names.add(safe_fname)

        try:
            bdata, bct = fetch_bytes(u, timeout=8)
        except Exception:
            continue

        fetch_count += 1
        cat = classify_url(u, bct, bdata)
        entry = {
            "url": u,
            "local_name": safe_fname,
            "size": len(bdata),
            "type": cat,
        }
        report["downloaded_payloads"][safe_fname] = bdata

        if cat == "model":
            report["model_resources"].append(entry)
        elif cat == "code":
            report["code_resources"].append(entry)
        else:
            report["asset_resources"].append(entry)

        # Also inspect JS/CSS for additional connected domains
        if cat == "code" and len(bdata) < 600_000:
            sub_text = bdata.decode("utf-8", errors="ignore")
            for sub_u in extract_all_urls_from_text(sub_text, u):
                sub_host = urllib.parse.urlparse(sub_u).netloc.lower()
                if sub_host and sub_host != root_host:
                    report["connected_sites"]["all_connected_hosts"].add(sub_host)
                    report["connected_sites"]["script_cdn_hosts"].add(sub_host)

    return report


def print_resource_list(title: str, color: str, items: list[dict], limit: int = 10):
    print(f"\n{color}[+] {title} ({len(items)}){RST}")
    if not items:
        print(f"  {GR}(none fetched){RST}")
        return
    for idx, item in enumerate(items[:limit], start=1):
        print(f"  {W}{idx:02d}.{RST} {item['local_name']} {GR}[{item['size']} B]{RST}")
    if len(items) > limit:
        print(f"  {GR}... +{len(items) - limit} more items{RST}")


def print_connected_sites(conn: dict):
    all_hosts = sorted(conn["all_connected_hosts"])
    print(f"\n{M}[+] CONNECTED SITES / DOMAINS ({len(all_hosts)}){RST}")
    if not all_hosts:
        print(f"  {GR}(no external connected sites detected){RST}")
        return

    for idx, h in enumerate(all_hosts[:15], start=1):
        tags = []
        if h in conn["script_cdn_hosts"]:
            tags.append("CDN/SCRIPT")
        if h in conn["api_endpoint_hosts"]:
            tags.append("API")
        if h in conn["iframe_embed_hosts"]:
            tags.append("IFRAME")
        tag_str = f" {Y}[{', '.join(tags)}]{RST}" if tags else f" {GR}[LINKED]{RST}"
        print(f"  {W}{idx:02d}.{RST} {C}{h}{RST}{tag_str}")

    if len(all_hosts) > 15:
        print(f"  {GR}... +{len(all_hosts) - 15} more connected sites{RST}")


def save_web_dump(report: dict, custom_out: Path | None = None) -> Path:
    base_out = custom_out if custom_out else get_default_output_base()
    clean_host = re.sub(r"[^A-Za-z0-9._-]", "_", report["root_host"])
    out_dir = base_out / f"WebFileCatcher_{clean_host}"

    code_dir = out_dir / "code_files"
    asset_dir = out_dir / "asset_files"
    model_dir = out_dir / "models_files"
    info_dir = out_dir / "site_connections"

    for d in (code_dir, asset_dir, model_dir, info_dir):
        d.mkdir(parents=True, exist_ok=True)

    payloads = report["downloaded_payloads"]

    for item in report["code_resources"]:
        fname = item["local_name"]
        if fname in payloads:
            with open(code_dir / fname, "wb") as f:
                f.write(payloads[fname])

    for item in report["asset_resources"]:
        fname = item["local_name"]
        if fname in payloads:
            with open(asset_dir / fname, "wb") as f:
                f.write(payloads[fname])

    for item in report["model_resources"]:
        fname = item["local_name"]
        if fname in payloads:
            with open(model_dir / fname, "wb") as f:
                f.write(payloads[fname])

    summary = {
        "tool": "WEB FILE CATCHER",
        "version": __version__,
        "target_url": report["start_url"],
        "root_domain": report["root_host"],
        "counts": {
            "code_files": len(report["code_resources"]),
            "asset_files": len(report["asset_resources"]),
            "model_files": len(report["model_resources"]),
            "connected_sites": len(report["connected_sites"]["all_connected_hosts"]),
        },
        "connected_sites": {
            "all_connected_hosts": sorted(report["connected_sites"]["all_connected_hosts"]),
            "script_cdn_hosts": sorted(report["connected_sites"]["script_cdn_hosts"]),
            "api_endpoint_hosts": sorted(report["connected_sites"]["api_endpoint_hosts"]),
            "iframe_embed_hosts": sorted(report["connected_sites"]["iframe_embed_hosts"]),
            "external_link_hosts": sorted(report["connected_sites"]["external_link_hosts"]),
        },
    }
    with open(info_dir / "connected_sites.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\n{G}[✓] SAVED SUCCESSFULLY!{RST}")
    print(f"  {W}Save Location   :{C} {out_dir}{RST}")
    print(f"    ├── {Y}code_files/{RST}")
    print(f"    ├── {Y}asset_files/{RST}")
    print(f"    ├── {Y}models_files/{RST}")
    print(f"    └── {Y}site_connections/connected_sites.json{RST}")
    return out_dir


def live_web_review(report: dict):
    print(f"\n{C}═══ LIVE WEB & CONNECTION REVIEW ═══{RST}")
    print(f"  {W}Target URL      :{G} {report['start_url']}{RST}")
    print(f"  {W}Root Domain     :{C} {report['root_host']}{RST}")
    print(f"  {W}Code Files      :{G} {len(report['code_resources'])}{RST}")
    print(f"  {W}Asset Files     :{C} {len(report['asset_resources'])}{RST}")
    print(f"  {W}Model Files     :{M} {len(report['model_resources'])}{RST}")
    print(f"  {W}Connected Sites :{Y} {len(report['connected_sites']['all_connected_hosts'])}{RST}")

    # Serve captured index.html locally on a free port for live preview
    preview_dir = Path(tempfile.gettempdir()) / f"web_catcher_preview_{os.getpid()}"
    preview_dir.mkdir(parents=True, exist_ok=True)
    for fname, bdata in report["downloaded_payloads"].items():
        with open(preview_dir / fname, "wb") as f:
            f.write(bdata)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(preview_dir), **kwargs)

        def log_message(self, format, *args):
            pass

    try:
        httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        local_url = f"http://127.0.0.1:{port}/index.html"
        print(f"\n  {G}[+] Local Live Preview Server:{W} {local_url}{RST}")

        open_now = input(f"  {W}ব্রাউজারে ওপেন করতে চাও? (y/n): {G}").strip().lower()
        print(RST, end="")
        if open_now == "y":
            for opener in ("termux-open-url", "xdg-open", "open"):
                try:
                    res = subprocess.run([opener, local_url], capture_output=True, text=True, timeout=6)
                    if res.returncode == 0:
                        print(f"  {G}[+] Opened in browser via {opener}.{RST}")
                        break
                except Exception:
                    continue
            else:
                print(f"  {Y}[i] ব্রাউজারে গিয়ে এই লিংকটি খোলো: {W}{local_url}{RST}")

        input(f"  {GR}Local preview সার্ভার বন্ধ করতে Enter চাপুন...{RST}")
        httpd.shutdown()
        httpd.server_close()
    except Exception as e:
        print(f"  {R}[!] Preview server error: {e}{RST}")


def run_session(initial_target: str | None = None, custom_out: Path | None = None):
    while True:
        print_top_header()
        print_hacker_env("SCANNING_READY")

        if initial_target:
            raw_url = initial_target
            initial_target = None
            print(f"\n{G}operator@web-catcher:~# {W}catch {raw_url}{RST}")
        else:
            raw_url = input(f"\n{G}operator@web-catcher:~# {W}target url-> ").strip()
            print(RST, end="")

        target_url = normalize_url(raw_url)
        if not target_url:
            print(f"\n{R}[-] Invalid URL '{raw_url}'. (Example: https://example.com){RST}")
            retry = input(f"\n{Y}Press Enter to retry, or type 'exit' to quit: {W}").strip().lower()
            print(RST, end="")
            if retry == "exit":
                return
            continue

        print(f"\n{G}[+] Target Locked:{W} {target_url}{RST}")
        print(f"{G}[*] Catching code, assets, 3D models, and connected sites...{RST}")

        try:
            report = analyze_website(target_url)
        except urllib.error.URLError as e:
            print(f"\n{R}[-] Network/URL error: {e}{RST}")
            input(f"\n{GR}Press Enter to continue...{RST}")
            continue
        except Exception as e:
            print(f"\n{R}[-] Inspection failed: {e}{RST}")
            input(f"\n{GR}Press Enter to continue...{RST}")
            continue

        print_resource_list("CODE FILES", G, report["code_resources"])
        print_resource_list("ASSET FILES", C, report["asset_resources"])
        print_resource_list("MODELS FILES", M, report["model_resources"])
        print_connected_sites(report["connected_sites"])

        print(f"\n{DG}{'─' * 62}{RST}")
        print(f"{W}want to save in phon  then click {G}1{RST}")
        print(f"{W}want to live app  review click {C}2{RST}")
        print(f"{W}want to exit and start new click {Y}3{RST}")

        action = input(f"\n{G}operator@web-catcher:~/action# {W}").strip()
        print(RST, end="")

        if action == "1":
            save_web_dump(report, custom_out=custom_out)
            next_step = input(f"\n{C}Press Enter for next site, or type 'exit' to quit: {W}").strip().lower()
            print(RST, end="")
            if next_step == "exit":
                return
        elif action == "2":
            live_web_review(report)
            input(f"\n{GR}Press Enter to return to menu...{RST}")
        elif action == "3":
            print(f"\n{Y}[*] Resetting environment for new target...{RST}")
            continue
        else:
            print(f"\n{R}[!] Invalid option (choose 1, 2, or 3).{RST}")
            input(f"\n{GR}Press Enter to continue...{RST}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="web_file_catcher.py",
        description="Universal web file, code, 3D model, and connected-site catcher.",
    )
    parser.add_argument("url", nargs="?", help="Target website URL or domain (e.g. https://example.com)")
    parser.add_argument("-o", "--out", type=Path, default=None, help="Custom output base directory")
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args()


def main():
    args = parse_args()
    try:
        run_session(initial_target=args.url, custom_out=args.out)
    except KeyboardInterrupt:
        print(f"\n{R}[!] Session terminated.{RST}")


if __name__ == "__main__":
    main()
