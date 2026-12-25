@echo off
cd /d "%~dp0"
python -m yt_dlp --skip-download --write-subs --write-auto-subs --sub-langs "en,en-orig,en-US,en-GB" --sub-format "vtt/srt/best" --sleep-requests 2 --sleep-interval 5 --max-sleep-interval 8 --js-runtimes node --ignore-errors --max-downloads 25 --download-archive downloaded_subs.txt -o "exported_captions/%(id)s.%(ext)s" "https://www.youtube.com/@jessicamystic1"
pause
