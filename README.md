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

## Analytics

Google Analytics counts the visits, in its MK Times property (measurement ID G-CRBC60C7Y0). `ANALYTICS` in `build.py` is its Google tag. Emptying it switches analytics off and puts the old privacy line back.

There is no cookie question, on purpose: don't add one. UK rules allow that only for statistics that improve the site, when readers are told and can easily object, and whether Google Analytics fits them is disputed. So keep the Privacy part of the About page, its off switch and the Privacy link at the foot of every page. In Google Analytics, never turn on Google signals, user-provided data or anything for advertising.

Our own checks aren't counted, because the tag stays off in automated browsers. To leave out any other browser, open https://mktimes.co.uk/?analytics=off in it once.

## Photos

Photos are from Wikimedia Commons. Each one is credited under its story, with its licence.
