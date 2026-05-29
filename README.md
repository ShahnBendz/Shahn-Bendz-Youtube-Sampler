# Shahn Bendz YouTube Sampler

Search any phrase → find every moment it's spoken on YouTube → extract a 5 second audio clip → drag it directly into your DAW.

## Option A — Just run it (Windows)
Download `Shahn Bendz YouTube Sampler.exe` from the dist/ folder and double-click it. On first launch you'll be prompted to export your YouTube cookies using the free [Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/ccjeldo) Chrome extension — takes 2 minutes, never asked again. No other installs needed.

## Option B — Run from source (Mac or Windows)

**Requirements**
- Python 3.11+
- ffmpeg — Windows: `winget install ffmpeg` / Mac: `brew install ffmpeg`
- YouTube API key — add to `.env` as `YOUTUBE_API_KEY=your_key`
- YouTube cookies — export from youtube.com using [Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/ccjeldo) Chrome extension, save as `youtube_cookies.txt` in project root

**Setup**
1. Clone this repo
2. `pip install -r requirements.txt`
3. `python main.py`

## YouTube API Key
1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Create a project → Enable **YouTube Data API v3**
3. Create credentials → **API key**
4. Add to `.env` in the project root:
   ```
   YOUTUBE_API_KEY=AIza...your_key...
   ```

## Built by
Shahn Bendz — https://github.com/ShahnBendz/
