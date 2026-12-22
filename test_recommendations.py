import unittest
from recommendations import queue


class Recommendations(unittest.TestCase):
    def test_queue(self):
        def row(repo, uid=1, **extra):
            return dict({"author": {"databaseId": uid, "login": "user"}, "isMinimized": False,
                         "body": "Lyrito/recommend-v1 https://github.com/" + repo}, **extra)
        rows = [row("One/Test"), row("one/test"), row("one/test", 2),
                row("one/test", 3, isMinimized=True), row("one/test", 4, editor={"login": "other"}),
                row("bot/test", None), row("a/.."), row("a/b/c"), row("a/b?token=1"),
                row("known/test"), row("a/b", body="unrelated")]
        self.assertEqual(queue(rows, {"known/test"}), [{"repository": "one/test", "supporters": 2}])
        self.assertEqual(queue([], set()), [])
