# Colorwork Chart Follower

A small, single-file web app for following colorwork knitting charts. You draw a pattern in Excel or as a CSV, and the app shows it as a numbered stitch grid. You then mark your progress stitch by stitch with the arrow keys.

It needs no install, build step, or internet connection: open `index.html` in a browser.

## Features

- **Excel (.xlsx) and CSV import.** Drag a file onto the page or use **Open pattern…**.
- **Numbered grid.** Row numbers run down both sides and stitch numbers across the top and bottom. Thick lines mark every 5 stitches and rows.
- **Progress tracking.** Finished stitches fade out with a checkmark. The current row and stitch are highlighted.
- **Color-run hints.** The status bar shows how many stitches are left in the current color and what comes next. It also shows the whole row as color runs, e.g. `8 A · 4 B · 8 A`.
- **Double knit mode.** Even rows are worked right to left, starting above the last stitch of the row before. On back-side rows the chart shows reversed colors, so you don't have to swap them in your head.
- **Recoloring.** Click any swatch to change a color.
- **Auto-save.** Progress, colors and settings are saved per pattern in your browser. The last pattern reopens automatically.

## Pattern format

Each spreadsheet cell is one stitch. The top row of the sheet is the top of the chart. **Row 1 is the bottom row**, and stitches read left to right.

A cell can contain:

| Cell content | Meaning |
|---|---|
| A short code: `A`, `B`, `MC`, `CC1`, `1`… | A yarn color. The app picks a color for each code, and you can change it. |
| A color: `#C0392B`, `navy`, `white`… | That exact color. |
| Nothing, but a fill color (.xlsx only) | The cell's fill color, so you can just paint the chart in Excel. |
| Nothing | An empty / white stitch. |

Comma, semicolon and tab-separated CSV files all work. For .xlsx files, the first sheet is used. See `sample-pattern.csv` and `sample-pattern.xlsx` for examples.

## Keys

| Key | Action |
|---|---|
| `→` / `Space` | Next stitch (wraps to the next row) |
| `←` | Previous stitch |
| `↑` | Finish the row and go to the next one |
| `↓` | Go back one row |
| `Home` / `End` | Start / end of the current row |
| `+` / `−` | Zoom |
| Click a stitch | Jump to it |
