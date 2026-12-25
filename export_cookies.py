import sys
from yt_dlp.cookies import extract_cookies_from_browser

BROWSERS = ["chrome", "edge", "chromium", "brave"]

def main():
    for browser in BROWSERS:
        try:
            jar = extract_cookies_from_browser(browser)
        except Exception:
            continue
        if jar is not None and len(jar) > 0:
            jar.save("cookies.txt")
            print(f"Saved {len(jar)} cookies to cookies.txt from {browser}")
            return
    print("No Chromium-based browser cookies found.", file=sys.stderr)
    sys.exit(1)

if __name__ == "__main__":
    main()
