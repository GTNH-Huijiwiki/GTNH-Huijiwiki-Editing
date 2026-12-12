"""文件下载与上传。

不访问网络。运行：python -m unittest discover -s tests
"""

import hashlib
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                       "skills", "gtnh-wiki-editing", "scripts", "wiki.py")
_spec = importlib.util.spec_from_file_location("wiki_files_under_test", _SOURCE)
wiki = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wiki)

DATA = b"\x89PNG\r\n\x1a\n-test-bytes"
SHA1 = hashlib.sha1(DATA).hexdigest()


def _info(sha1=SHA1, redirect=False, exists=True):
    return {"redirect": redirect, "url": "https://example.org/a.png" if exists else None,
            "sha1": sha1 if exists else None, "size": len(DATA) if exists else None}


class NameTests(unittest.TestCase):
    def test_prefixes_and_underscores_are_removed(self):
        for title in ("文件:a_b.png", "File:a b.png", "a b.png"):
            self.assertEqual(wiki._file_name(title), "A b.png", title)

    def test_name_without_extension_is_rejected(self):
        with self.assertRaises(RuntimeError):
            wiki._file_name("File:abc")


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        for target, value in (("_file_info", _info()), ("_fetch", DATA)):
            patcher = patch.object(wiki, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_writes_the_file_then_reports_unchanged(self):
        path, written = wiki.download("File:a.png", dest=self.root.name)
        self.assertTrue(written)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), DATA)
        self.assertFalse(wiki.download("a.png", dest=self.root.name)[1])

    def test_different_local_file_needs_force(self):
        path = os.path.join(self.root.name, "A.png")
        with open(path, "wb") as f:
            f.write(b"local")
        with self.assertRaises(RuntimeError):
            wiki.download("a.png", dest=self.root.name)
        self.assertTrue(wiki.download("a.png", dest=self.root.name, force=True)[1])

    def test_corrupted_download_is_not_written(self):
        with patch.object(wiki, "_fetch", return_value=b"broken"):
            with self.assertRaises(RuntimeError):
                wiki.download("a.png", dest=self.root.name)
        self.assertEqual(os.listdir(self.root.name), [])

    def test_missing_file(self):
        with patch.object(wiki, "_file_info", return_value=_info(exists=False)):
            with self.assertRaises(RuntimeError):
                wiki.download("a.png", dest=self.root.name)


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = os.path.join(self.root.name, "a.png")
        with open(self.path, "wb") as f:
            f.write(DATA)
        for name, patcher in (("account", patch.object(wiki, "_account", {"name": "Bot"})),
                              ("token", patch.object(wiki, "_token", return_value="tok")),
                              ("info", patch.object(wiki, "_file_info", return_value=_info(exists=False))),
                              ("send", patch.object(wiki, "_upload_request",
                                                    return_value={"result": "Success"}))):
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def test_new_file(self):
        self.assertEqual(wiki.upload(self.path, comment="摘要", text="说明"), ("A.png", "uploaded"))
        fields, filename, data = self.send.call_args.args
        self.assertEqual((filename, data, fields["text"], fields["assertuser"]), ("A.png", DATA, "说明", "Bot"))
        self.assertNotIn("ignorewarnings", fields)

    def test_identical_content_is_not_uploaded(self):
        self.info.return_value = _info()
        self.assertEqual(wiki.upload(self.path)[1], "unchanged")
        self.send.assert_not_called()

    def test_existing_file_needs_overwrite(self):
        self.info.return_value = _info(sha1="0" * 40)
        with self.assertRaises(RuntimeError):
            wiki.upload(self.path)
        self.send.assert_not_called()
        self.send.side_effect = [{"result": "Warning", "warnings": {"exists": "A.png"}}, {"result": "Success"}]
        self.assertEqual(wiki.upload(self.path, overwrite=True)[1], "uploaded")
        self.assertEqual(self.send.call_args.args[0]["ignorewarnings"], "1")

    def test_redirect_target_is_refused(self):
        self.info.return_value = _info(redirect=True, exists=False)
        with self.assertRaises(RuntimeError):
            wiki.upload(self.path)
        self.send.assert_not_called()

    def test_other_warnings_stop_the_upload(self):
        self.send.return_value = {"result": "Warning", "warnings": {"duplicate": ["B.png"]}}
        with self.assertRaises(RuntimeError) as caught:
            wiki.upload(self.path, overwrite=True)
        self.assertIn("duplicate", str(caught.exception))
        self.assertEqual(self.send.call_count, 1)

    def test_login_is_required(self):
        with patch.object(wiki, "_account", None):
            with self.assertRaises(RuntimeError):
                wiki.upload(self.path)

    def test_multipart_body_keeps_bytes_and_fields(self):
        body, content_type = wiki._multipart({"filename": "图.png", "token": "a+\\"}, "图.png", DATA)
        boundary = content_type.split("boundary=")[1]
        self.assertIn(DATA, body)
        self.assertIn('name="filename"\r\n\r\n图.png\r\n'.encode("utf-8"), body)
        self.assertIn(b'name="token"\r\n\r\na+\\\r\n', body)
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode("ascii")))


if __name__ == "__main__":
    unittest.main()
