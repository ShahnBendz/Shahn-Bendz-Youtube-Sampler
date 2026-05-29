# Shahn Bendz YouTube Sampler

Search any phrase → find every moment it's spoken on YouTube → extract a 5 second audio clip → drag it directly into your DAW.

## Option A — Just run it (Windows)
Download `Shahn Bendz YouTube Sampler.exe` from the dist/ folder and double-click it. No installs needed.

## Option B — Run from source (Mac or Windows)

**Requirements**
- Python 3.11+
- ffmpeg — Windows: `winget install ffmpeg` / Mac: `brew install ffmpeg`

**Setup**
1. Clone this repo
2. `pip install -r requirements.txt`
3. `python main.py`

## YouTube API Key (optional but recommended)

Without a key the app falls back to yt-dlp search automatically. With a key you get more results and better quota.

1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Create a project → Enable **YouTube Data API v3**
3. Create credentials → **API key**
4. Open `.env` in the project root and replace `your_key_here`:
   ```
   YOUTUBE_API_KEY=AIza...your_actual_key...
   ```

The app loads `.env` on startup. No restart of the OS required — just relaunch the app.

## Built by
Shahn Bendz — https://github.com/ShahnBendz/
