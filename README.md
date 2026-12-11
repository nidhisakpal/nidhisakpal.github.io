# nidhisakpal.github.io
My personal portfolio landing page

## Social impact

[Social impact](https://nidhisakpal.github.io/social.html) tracks public follower and post counts for @bitsofnidhi on TikTok and Instagram, plus total TikTok likes. Follower change compares two observations exactly 30 days apart for the same account.

The [Update social impact workflow](https://github.com/nidhisakpal/nidhisakpal.github.io/actions/workflows/social-metrics.yml) runs daily at 13:23 UTC and can also run on demand. It keeps up to 365 daily readings per platform in `data/social-metrics.json` on the `social-metrics` branch. A failed reading leaves that platform's last verified date and counts in place. The page also includes the initial snapshot for offline development and as a fallback.

To refresh the local snapshot, run `python3 scripts/social_metrics.py` and serve the repository with `python3 -m http.server`. Open `/social.html` on the local server.
