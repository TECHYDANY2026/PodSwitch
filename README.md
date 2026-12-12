# PodSwitch
Native Qt app (no Chromium, no Electron, no WebEngine). Drop a file, pick a format, convert.

On Windows with Microsoft Word/Excel/PowerPoint installed, PodSwitch uses them first for Office files (doc/docx/xls/xlsx/ppt/pptx/pdf etc.); otherwise LibreOffice.

Offline engines (used automatically when found; put portable copies in a `tools/` folder next to the app on Windows):
LibreOffice (documents/slides/sheets, PDF in/out), pandoc (md/tex/rst/epub...), ffmpeg (audio/video), Pillow + PyMuPDF (images, PDF to images).
Online: paste a CloudConvert API key; "Auto" mode falls back to it when offline conversion can't do the job.

Build: push to GitHub; Actions produces PodSwitch.exe and PodSwitch_1.0.0_amd64.deb under Artifacts.
Run locally: pip install -r requirements.txt && python podswitch/app.py

## Cloud (Supabase)
1. Run the setup SQL (bucket, profiles, workflows, storage rules), then `supabase/ai_usage.sql`, in the Supabase SQL Editor.
2. AI tools: `supabase functions deploy ai --no-verify-jwt` and `supabase secrets set ANTHROPIC_API_KEY=...` (see supabase/functions/ai).
3. Sign-in: Email + GitHub. Redirect URL to allow: http://127.0.0.1:54321/callback
Only the publishable key is in the app (podswitch/cloud.py). Never put the secret key in the app or GitHub.

THE DOWNLOADER FILE FOR WINDOWS AND LINUC WILL BE IN THE ACTIONS TAB
DOWNLOAD AND USE THE SETUP FILES 

