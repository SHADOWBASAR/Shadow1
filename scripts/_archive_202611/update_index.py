with open('WORKTREE_INDEX.json', 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('"version": "2.3.0"', '"version": "2.4.0"')
text = text.replace('"timestamp": "2026-10-30T21:31:29.772673+00:00"', '"timestamp": "2026-10-30T22:30:00.000000+00:00"')

with open('WORKTREE_INDEX.json', 'w', encoding='utf-8') as f:
    f.write(text)

print("WORKTREE_INDEX.json updated to v2.4.0")

