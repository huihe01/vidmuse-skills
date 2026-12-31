import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/vidmuse-video-effects/scripts'))
import effects


class CleanupTest(unittest.TestCase):
    def test_download_before_cleanup(self):
        tid, pid = str(uuid4()), str(uuid4())
        task = '/v1/tasks/' + tid
        result = {'kind': 'render', 'status': 'complete', 'projectId': pid,
                  'result': {'bytes': 4, 'files': [task + '/files/video.mp4']}}
        for cleanup, payload in [(True, b'done'), (False, b'done'), (True, b'bad')]:
            with self.subTest(cleanup=cleanup, payload=payload), tempfile.TemporaryDirectory() as dest:
                args = effects.parser().parse_args(['wait', tid, '--out', dest] + (['--cleanup'] if cleanup else []))
                stream = io.BytesIO(payload)
                stream.headers = {}
                with patch.object(effects, 'api', return_value=result.copy()) as api, \
                     patch.object(effects, 'request', return_value=stream), patch.object(effects, 'emit'):
                    if len(payload) != 4:
                        with self.assertRaises(ValueError):
                            effects.task(tid, args)
                    else:
                        self.assertEqual(effects.task(tid, args), 0)
                        self.assertEqual((Path(dest) / 'video.mp4').read_bytes(), payload)
                    if cleanup and len(payload) == 4:
                        api.assert_called_with('/v1/projects/' + pid, 'DELETE')
                    else:
                        api.assert_called_once_with(task)
