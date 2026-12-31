import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ly = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    source = root / 'records.json'
    rows = [['lyric-catalog-v1'], ['library', 'fish', 'Small TCP client'],
            ['release', 'fish', 'v1', 'a' * 40],
            ['recommend', 'fish', 'Stable', 'v1', '2026-01-01', 'Works', 'Report'],
            ['library', 'pond', 'Local server']]

    def check(command, term, output, error=''):
        source.write_text(json.dumps(rows))
        before = source.read_bytes()
        p = subprocess.run([ly, command, term, '--catalog', source], cwd=root,
                           env=dict(os.environ, LYRIC='not-absolute'),
                           capture_output=True, timeout=5)
        assert (p.returncode, p.stdout, p.stderr) == (int(bool(error)), output.encode(), error.encode()), p
        assert list(root.iterdir()) == [source] and source.read_bytes() == before

    check('search', 'tcp', 'fish: Small TCP client\n')
    check('search', 'IsH', 'fish: Small TCP client\n')
    check('info', 'fish', 'fish: Small TCP client\nRelease v1 at ' + 'a'*40 +
          '\nStable: v1 (2026-01-01)\nWhy: Works\nEvidence: Report\n')
    check('info', 'pond', 'pond: Local server\nNo recommendation.\n')
    check('info', 'missing', '', 'ly: library not found\n')
    rows.append(['recommend', 'pond', 'Stable', 'v1', '2026-01-01', 'Bad', 'Report'])
    check('search', 'fish', '', 'ly: invalid catalog\n')
    print('LY-CATALOG passed')
