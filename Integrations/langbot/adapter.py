"""Read-only verification for a single LangBot marketplace Skill."""
from hashlib import sha256
from io import BytesIO
import re
import stat
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

from .review_cache import ReviewCache
from struct import error as StructError

MAX_BYTES = 10 * 1024 * 1024  # mirrors LangBot's marketplace download budget
MAX_ENTRIES = 512
PART = re.compile(r"[a-zA-Z0-9._\u4e00-\u9fff-]+")


def _matches(data, expected):
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        return False
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if not entries or len(entries) > MAX_ENTRIES:
            return False
        names, files, directories = set(), {}, set()
        total = 0
        for entry in entries:
            name = entry.filename
            if entry.orig_filename != name or entry.flag_bits & 1:
                return False
            directory = entry.is_dir()
            path = name.removesuffix("/")
            parts = path.split("/")
            if any(not PART.fullmatch(p) or p.endswith(".") for p in parts):
                return False
            kind = stat.S_IFMT(entry.external_attr >> 16)
            if kind not in (0, stat.S_IFDIR if directory else stat.S_IFREG):
                return False
            if path.casefold() in names or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                return False
            names.add(path.casefold())
            if directory:
                if entry.file_size or archive.read(entry):
                    return False
                directories.add(path)
                continue
            total += entry.file_size
            if total > MAX_BYTES:
                return False
            files[path] = entry

        manifests = [p for p in files if p.split("/")[-1].casefold() == "skill.md"]
        if len(manifests) != 1 or manifests[0].count("/") > 1:
            return False
        prefix = manifests[0].rpartition("/")[0]
        prefix = prefix + "/" if prefix else ""
        if set(files) != {prefix + path for path in expected}:
            return False
        if any(not any(p.startswith(d + "/") for p in files) for d in directories):
            return False
        for path, digest in expected.items():
            if sha256(archive.read(files[prefix + path])).digest() != digest:
                return False
        return True


class LangBotSkills:
    def __init__(self, cache: ReviewCache):
        self.cache = cache

    @staticmethod
    def bind(listing, releases):
        """Enrich PluginV4 from a trusted backend mapping, never by display name alone.

        Keys include the original repository URL. Values are (pinned tree URL,
        Lyrito version digest). No speculative fallback to the newest review.
        """
        fields = ("author", "name", "latest_version", "repository")
        if not isinstance(listing, dict) or listing.get("type") != "skill":
            return {}
        item = {"type": "skill", **{k: listing.get(k) for k in fields}}
        if not all(isinstance(item[k], str) and item[k].strip() for k in fields):
            return {}
        pair = releases.get(tuple(item[k] for k in fields))
        if pair is not None:
            pinned, digest = pair
            repo = item["repository"].rstrip("/")
            if pinned == repo or pinned.startswith(repo + "/tree/"):
                item.update(repository=pinned, version_digest=digest)
        return item

    def _resolve(self, listing, *, package=None):
        if not isinstance(listing, dict) or listing.get("type") != "skill":
            return {"status": "unsupported"}
        # A backend may supply the immutable source via an exact release mapping.
        url = listing.get("repository")
        claimed = listing.get("version_digest")
        try:
            review = self.cache.find(url) if isinstance(url, str) else None
        except LookupError:
            return {"status": "unavailable"}
        if review is None:
            return {"status": "no_match"}
        if claimed is not None and claimed != review.summary["version_digest"]:
            return {"status": "mismatch"}
        if package is None:
            if not claimed:
                return {"status": "no_match"}
            return {"status": "record_match", **review.summary}
        try:
            if not _matches(package, review.files):
                return {"status": "mismatch"}
        except (BadZipFile, StructError, ValueError, NotImplementedError, EOFError, OSError, zlib.error):
            return {"status": "mismatch"}
        # A concurrent refresh may have withdrawn the record while reading the ZIP.
        try:
            if self.cache.find(url) != review:
                return {"status": "no_match"}
        except LookupError:
            return {"status": "unavailable"}
        return {"status": "files_match", **review.summary}

    def preview(self, listing):
        return self._resolve(listing)

    def verify_zip(self, listing, data: bytes):
        if not isinstance(data, bytes):
            return {"status": "mismatch"}
        return self._resolve(listing, package=data)

    def verify_install(self, previewed, current, data: bytes):
        """Compare independent server-side snapshots before checking the downloaded bytes."""
        if not isinstance(previewed, dict) or not isinstance(current, dict):
            return {"status": "unsupported"}
        keys = ("type", "author", "name", "latest_version", "repository", "version_digest")
        if any(previewed.get(k) != current.get(k) for k in keys):
            return {"status": "changed"}
        return self.verify_zip(current, data)
