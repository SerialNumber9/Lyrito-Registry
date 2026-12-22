import unittest
from reviews import aggregate


class Reviews(unittest.TestCase):
    def test_latest_and_moderation(self):
        d = "a"*64
        cards = [dict(slug="demo", version_digest=d)]
        date = "2026-01-01T00:00:00Z"
        user = dict(login="u", databaseId=1, createdAt=date)
        header = f"Lyrito/v1 demo {d} "
        row = dict(id="1", updatedAt=date, createdAt=date, author=user,
                   isMinimized=False, body=header+"1")
        rows = [row, dict(row, id="2", body=header+"5\n\n    ok"),
                dict(row, id="3", isMinimized=True), dict(row, id="4", body=header+"6"),
                dict(row, id="5", editor={"login":"other"}),
                dict(row, body=header.replace(d,"b"*64)+"1"),
                dict(row, author=dict(user, databaseId=2, createdAt="2024-01-01T00:00:00Z"))]
        result = aggregate(cards, rows)
        self.assertEqual(result, aggregate(cards, reversed(rows)))
        self.assertEqual(result, {"demo:"+d: dict(count=2, score=1.8, weight=1.25,
                         comments=[dict(login="u", stars=5, text="ok")])})
        self.assertEqual(aggregate(cards, []), {})
