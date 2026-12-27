# MK Times

Milton Keynes news, every morning: https://mktimes.co.uk

Claude finds, checks, writes and publishes up to three stories a day. [GUIDE.md](GUIDE.md) says how.

## How it works

Stories are text files in `content/news`. `python3 build.py` turns them into the pages in this folder, and GitHub Pages serves them from `main`.

| | |
|---|---|
| `content/news/` | The stories |
| `content/diary.md` | Dates coming up, and story ideas |
| `build.py` | Every page. The name, sections and contact email are at the top |
| `assets/` | Style, script, font, icons and photos |
| `tools/leads.py` | What was published lately and what has just been announced |
| `tools/photo.py` | Finds, crops and credits free photos |
| `tools/check.py` | Checks the stories and pages before they go out |
| `tools/announce.py` | Tells search engines and feed readers about new stories |

Don't edit the finished pages (`index.html`, `news/` and so on). The next build replaces them.

## Photos

Photos are from Wikimedia Commons. Each one is credited under its story, with its licence.
