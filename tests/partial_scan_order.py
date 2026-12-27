"""Preserve direct rowid range searches when a partial index also matches."""
import compare
import reopen_check


def histories():
    predicates = ('active=1','active=0','id>0','id<0','amount>2','amount=3','active<>1','amount%2=0')
    indexes = ('amount DESC,title COLLATE NOCASE','title ASC,amount','id DESC','lower(title),amount')
    rows = []
    for k in range(-5,12):
        title = 'x'*(k%6+1)
        rows.append(f"({k},'{title}',{(k*7)%11},{int(k%3==0)})")
    for condition in predicates:
        for i, order in enumerate(indexes):
            setup = ('PRAGMA page_size=1024; CREATE TABLE tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, '
                     'amount INT, active INT);INSERT INTO tasks VALUES '+','.join(rows) +
                     f';CREATE INDEX staged ON tasks({order}) WHERE {condition};')
            change = f'DELETE FROM tasks WHERE {condition}; PRAGMA integrity_check;'
            yield f'{condition}-{i}', [
                compare.Step(setup+change),
                compare.Step('SELECT * FROM tasks ORDER BY id; PRAGMA integrity_check;'),
            ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('partial-scan-order', histories(), 'partial-scan-order.json'))
