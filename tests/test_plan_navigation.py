"""Keep both plan indexes navigable as chapters and stages are added."""
from pathlib import Path
import re

import pytest


PLANS = Path(__file__).resolve().parents[1] / 'docs' / 'plans'


@pytest.mark.parametrize(('directory', 'prefix'), [('sections', 'CAP'), ('stages', 'STAGE-')])
def test_index_links_all_plan_files(directory, prefix):
    root = PLANS / directory
    expected = {p.name for p in root.glob(f'{prefix}*.md') if not p.stem.endswith(' - Kopie')}
    text = (root / 'README.md').read_text(encoding='utf-8-sig')
    links = set(re.findall(r'\]\(([^/#)]+\.md)\)', text))
    indexed = {name for name in links if name.startswith(prefix)}
    assert expected, f'No {prefix} documents found'
    assert expected == indexed
