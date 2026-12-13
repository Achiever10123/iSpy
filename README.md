# iSpy
Title in, KDP manuscript out. Streamlit app using Gemini and/or Groq, with optional Cloudflare pictures.

## Run on Windows
1. Install Python 3.10+ (tick "Add to PATH").
2. Run `setup.bat`, put your keys in `.env`, then run `start.bat`.

## Deploy on Render (always on, paid)
1. Push this repository to GitHub.
2. In Render choose **New > Blueprint** and pick the repository (`render.yaml` does the rest).
3. Enter `APP_PASSWORD` and your API keys when asked.
4. To bring your books over: on your PC use **Backup & restore** in the sidebar, then restore that zip online.

Books are stored on the server disk at `/data`. Download a backup regularly.
See `README.txt` for how to make a book.
