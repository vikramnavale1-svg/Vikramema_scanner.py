name: Market Scanner (Live)

on:
  schedule:
    # Every 5 min, 9:20 AM - 11:25 AM IST (UTC 03:50 - 05:55), Mon-Fri
    - cron: "*/5 3-5 * * 1-5"
  workflow_dispatch:

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install yfinance pandas requests

      # aaj pathvlele signals lakshat thevaayla (duplicate alert taalayla)
      - uses: actions/cache@v4
        with:
          path: sent_today.json
          key: sent-${{ github.run_id }}
          restore-keys: sent-

      - run: python scanner.py
        env:
          TG_TOKEN: ${{ secrets.TG_TOKEN }}
          TG_CHAT_ID: ${{ secrets.TG_CHAT_ID }}
          
