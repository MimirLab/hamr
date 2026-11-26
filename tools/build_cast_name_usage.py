"""Build the compact name-usage hints from the CC0 babynames snapshot.

Run with: uv run --no-project --with rdata==1.0.0 python tools/build_cast_name_usage.py ARCHIVE OUTPUT
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile


SOURCE = 'https://cran.r-project.org/src/contrib/babynames_1.0.1.tar.gz'
ARCHIVE_SHA256 = '70d8841a8dcd6e05ca9bd4935404352661c418342aa3f40bf8926366a96997bd'
PERIODS = ((1880,1979),(1980,2017))
MIN_COUNT = 500
MIN_PERCENT = 99


def build(archive):
    import rdata

    if sha256(archive.read_bytes()).hexdigest()!=ARCHIVE_SHA256:
        raise ValueError('The data archive does not match the pinned CC0 snapshot.')
    with tarfile.open(archive,'r:gz') as package:
        member = package.extractfile('babynames/data/babynames.rda')
        if member is None:
            raise ValueError('The pinned archive does not contain the name data.')
        frame = rdata.read_rda(BytesIO(member.read()))['babynames']
    if (int(frame.year.min()),int(frame.year.max()))!=(PERIODS[0][0],PERIODS[-1][-1]):
        raise ValueError('The dataset has a different year range.')
    if set(frame.sex)!=set('MF'):
        raise ValueError('The dataset has a different category format.')
    by_period = [frame[frame.year.between(first,last)].groupby(['name','sex'],observed=True)['n'].sum().to_dict()
                 for first,last in PERIODS]
    names = {}
    for name in sorted({name for name in frame.name if name.isascii() and name.isalpha()},key=str.casefold):
        totals = [tuple(int(table.get((name,tag),0)) for tag in ('F','M')) for table in by_period]
        for index,value in enumerate(('feminine','masculine')):
            counts = [[period[index],sum(period)] for period in totals]
            if all(winner>=MIN_COUNT and winner*100>=total*MIN_PERCENT for winner,total in counts):
                names[name.casefold()] = [value,*counts]
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    names = build(args.archive)
    metadata = {'schema_version':1,'source':SOURCE,'archive_sha256':ARCHIVE_SHA256,
                'source_license':'CC0','periods':PERIODS,'minimum_count':MIN_COUNT,'minimum_percent':MIN_PERCENT,
                'columns':['preference','earlier [matching, total]','recent [matching, total]']}
    header = json.dumps(metadata,indent=2)[:-2]
    rows = ',\n'.join(f'    {json.dumps(name)}: {json.dumps(counts,separators=(",",":"))}'
                      for name,counts in names.items())
    args.output.write_text(header+',\n  "names": {\n'+rows+'\n  }\n}\n',encoding='utf-8')
    print(f'Wrote {len(names)} names.')


if __name__=='__main__':
    main()
