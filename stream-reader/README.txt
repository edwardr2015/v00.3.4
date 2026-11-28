STREAM READER (separate tool)

What it does: watches YouTube videos of a trading-bot stream (the "PROPHET 2.0" layout) and writes
down every round it sees: price to beat, decision (UP / DOWN / SKIP), shares, entry price, W/L,
session P/L, streaks, clock time. It only collects data. It does not trade and does not touch
BTC Prophet.

How to use:
1. Open links.txt, paste one YouTube link per line, save.
2. Double-click "Start Stream Reader.command" (first time: right-click > Open, then Open).
   The first run installs its tools (a few minutes, needs internet).
3. Leave the window open. It reads one picture every 2 seconds of video.
4. Results appear in Downloads > Stream Reader Results:
     <video>-trades.csv   one row per win or loss
     <video>-events.csv   every change it saw (including skips)
     <video>-info.json    video title, link, start time
   Send the -trades.csv and -events.csv files to Claude.

Notes: personal research only; respect YouTube's terms. If a number can't be read it is left
empty, never guessed.
