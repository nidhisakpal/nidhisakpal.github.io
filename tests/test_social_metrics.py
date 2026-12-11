import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import social_metrics as metrics


def parse(html):
    page = metrics.ProfileHTML()
    page.feed(html)
    page.close()
    return page


def instagram(followers="1,250", handle="bitsofnidhi"):
    return parse(f'<meta property="og:url" content="https://www.instagram.com/{handle}/">'
                 f'<meta property="og:description" content="{followers} Followers, 3 Following, '
                 f'1 Post - See Instagram photos and videos from Nidhi (@{handle})">')


def tiktok(handle="bitsofnidhi", **stats):
    detail = {"statusCode": 0, "userInfo": {"user": {"uniqueId": handle}, "stats": stats}}
    data = {"__DEFAULT_SCOPE__": {"webapp.user-detail": detail}}
    return parse(f'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__">{json.dumps(data)}</script>')


def embed(*contexts):
    options = [{"isProfileEmbed": True, "contextJSON": json.dumps({"context": item})} for item in contexts]
    config = {"require": [["PolarisEmbedSimple", "init", [], options]]}
    return parse('<div class="Embed" data-media-type="Profile" '
                 'data-permalink="https://www.instagram.com/bitsofnidhi/?utm_source=ig_embed"></div>'
                 f'<script>s.handle({json.dumps(config)})</script>')


class SocialMetricsTests(unittest.TestCase):
    def test_instagram_embed_requires_one_exact_account_context(self):
        profile = {"username": "bitsofnidhi", "followers_count": 33, "posts_count": 5}
        self.assertEqual(metrics.instagram_embed_counts(embed(profile)), {"followers": 33, "posts": 5})
        for page in [embed(dict(profile, username="another")), embed(profile, profile),
                     embed(dict(profile, followers_count="33K")), embed(dict(profile, posts_count=False)),
                     embed({"username": "bitsofnidhi", "posts_count": 8, "other": profile}), parse("challenge")]:
            with self.subTest(page=page), self.assertRaises(ValueError):
                metrics.instagram_embed_counts(page)

    def test_instagram_fallback_only_for_an_identified_or_missing_embed(self):
        url = metrics.PROFILES["instagram"]
        missing = HTTPError(url + "embed/", 404, "not found", {}, None)
        for response in [embed(), embed({"username": "bitsofnidhi", "posts_count": 1}), missing]:
            with patch.object(metrics, "fetch_page", side_effect=[response, instagram()]) as fetch:
                self.assertEqual(metrics.fetch_counts("instagram"), {"followers": 1250, "posts": 1})
                self.assertEqual([call.args[0] for call in fetch.call_args_list], [url + "embed/", url])
        for response in [parse("Sign in"), HTTPError(url + "embed/", 429, "rate limited", {}, None),
                         HTTPError(url + "challenge/", 404, "not found", {}, None)]:
            with patch.object(metrics, "fetch_page", side_effect=[response]) as fetch:
                with self.assertRaises((ValueError, HTTPError)):
                    metrics.fetch_counts("instagram")
                fetch.assert_called_once_with(url + "embed/")

    def test_exact_public_counts(self):
        self.assertEqual(metrics.instagram_counts(instagram()), {"followers": 1250, "posts": 1})
        self.assertEqual(metrics.tiktok_counts(tiktok(followerCount=0, videoCount=0, heartCount=0)),
                         {"followers": 0, "posts": 0, "likes": 0})

    def test_unverified_counts_are_rejected(self):
        for page in [instagram("1.2K"), instagram("1,25"), instagram(handle="another"), parse("Sign in")]:
            with self.subTest(page=page), self.assertRaises(ValueError):
                metrics.instagram_counts(page)
        for page in [tiktok("another", followerCount=0, videoCount=0, heartCount=0),
                     tiktok(followerCount=0, videoCount=0), tiktok(followerCount=0, videoCount=0, heartCount=False),
                     parse("Sign in")]:
            with self.subTest(page=page), self.assertRaises(ValueError):
                metrics.tiktok_counts(page)

    def test_partial_failure_and_same_day_rerun_preserve_history(self):
        tt = {"followers": 20, "posts": 2, "likes": 91}
        ig = {"followers": 9, "posts": 1}
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            path = Path(directory) / "data/history.json"
            with patch.object(metrics, "fetch_counts", side_effect=[tt, ig]):
                self.assertEqual(metrics.collect(path, "2026-01-01"), 0)
            for followers in [10, 11]:
                with patch.object(metrics, "fetch_counts", side_effect=[ValueError(), dict(ig, followers=followers)]):
                    self.assertEqual(metrics.collect(path, "2026-01-02"), 1)
            history = metrics.read_history(path)["platforms"]
            self.assertEqual(history["tiktok"], [dict(tt, date="2026-01-01")])
            self.assertEqual(history["instagram"], [dict(ig, date="2026-01-01"), dict(ig, followers=11, date="2026-01-02")])
            with patch.object(metrics, "MAX_SNAPSHOTS", 1), patch.object(metrics, "fetch_counts", side_effect=[tt, ig]):
                self.assertEqual(metrics.collect(path, "2026-01-03"), 0)
            latest = metrics.read_history(path)["platforms"]
            self.assertEqual(latest["instagram"], [dict(ig, date="2026-01-03")])
            self.assertEqual(latest["tiktok"], [dict(tt, date="2026-01-03")])
            path.write_text('{"handle": "wrong-account"}')
            with self.assertRaises(ValueError):
                metrics.collect(path, "2026-01-03")
            self.assertEqual(path.read_text(), '{"handle": "wrong-account"}')


if __name__ == "__main__":
    unittest.main()
