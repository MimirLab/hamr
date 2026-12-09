"""CLI for the ordered source editions behind shared character dossiers."""
import argparse
from pathlib import Path


def add_commands(sub):
    parser = sub('series', 'Register and inspect ordered volumes for a shared cast')
    commands = parser.add_subparsers(dest='series_command', required=True)
    create = commands.add_parser('create', help='Save the books in their declared reading order')
    create.add_argument('title')
    create.add_argument('sources', nargs='+', type=Path)
    append = commands.add_parser('add', help='Append books without editing an earlier series revision')
    append.add_argument('series')
    append.add_argument('sources', nargs='+', type=Path)
    append.add_argument('--expect-revision', type=int, required=True)
    inspect = commands.add_parser('inspect', help='Verify a series or list saved series')
    inspect.add_argument('series', nargs='?')
    inspect.add_argument('--revision', type=int)
    inspect.add_argument('--content', action='store_true', help='Include the complete saved source text')
    recover = commands.add_parser('recover', help='Restore a complete revision after an interrupted head update')
    recover.add_argument('series')
    recover.add_argument('--revision', type=int, required=True)
    recover.add_argument('--expect-revision', type=int, required=True)
    prepare = commands.add_parser('prepare', help='Prepare source-linked character dossiers for the volumes')
    cast = commands.add_parser('cast', help='List prepared roles and possible cross-volume name matches')
    evidence = commands.add_parser('evidence', help='Find source passages that mention a role and another role or phrase')
    link = commands.add_parser('link', help='Record which prepared roles portray the same character')
    dossier = commands.add_parser('dossier', help='Read a linked character’s dossier across volumes')
    actor_file = commands.add_parser('cast-file', help='Use a saved actor or a reviewed voice direction in a volume')
    for command in (prepare, cast, evidence, link, dossier, actor_file):
        command.add_argument('series')
        command.add_argument('--revision', type=int)
        command.add_argument('--cast-analysis', choices=('code', 'enhanced'), default='enhanced')
    selection = prepare.add_mutually_exclusive_group()
    selection.add_argument('--volume', action='append', type=int, default=[])
    selection.add_argument('--from-job', metavar='JOB', help='Reuse a saved whole-volume Full Cast plan')
    evidence.add_argument('members', nargs='+', metavar='VOLUME:ROLE')
    evidence.add_argument('--volume', action='append', type=int, default=[])
    evidence.add_argument('--term', action='append', default=[],
                          help='Find a source phrase alongside a prepared role')
    evidence.add_argument('--link', metavar='LINK_ID', help='Use the exact cast records saved with a series link')
    link.add_argument('members', nargs='*', metavar='VOLUME:ROLE')
    link.add_argument('--cite', action='append', default=[], metavar='VOLUME:BLOCK:START:END')
    link.add_argument('--extends', metavar='LINK', help='Keep an earlier identity and add roles or citations')
    dossier.add_argument('link')
    dossier.add_argument('--volume', type=int, help='Show the appearance and evidence in one source edition')
    actor_file.add_argument('volume', type=int)
    actor_file.add_argument('--base', type=Path, metavar='REVIEWED_CAST',
                            help='Preserve this source-bound cast file when carrying saved actors')
    actor_file.add_argument('--carry', type=Path, metavar='ACTOR_CAST',
                            help='Apply an existing actor-only series cast file to --base')
    actor_file.add_argument('--actor', action='append', default=[], metavar='LINK_ID=JOB')
    actor_file.add_argument('--register', action='append', default=[], metavar='LINK_ID=OBSERVATION_ID',
                            help='Confirm that this habitual voice register applies to the destination volume')
    actor_file.add_argument('--embodiment', action='append', default=[], metavar='LINK_ID=OBSERVATION_ID',
                            help='Confirm that this narrated fantasy form applies to the destination volume')
    actor_file.add_argument('--portrayal', action='append', default=[], metavar='LINK_ID=OBSERVATION_ID',
                            help='Confirm that this character observation should inform phrasing in the destination volume')
    for command in (create, append, inspect, recover, prepare, cast, evidence, link, dossier, actor_file):
        command.add_argument('--json', action='store_true', default=argparse.SUPPRESS)


def execute(store, args):
    from . import volumes

    if args.series_command == 'create':
        row = volumes.create(store, args.title, args.sources)
        return {'schema_version':1, 'series':row, 'source_verified':True}
    if args.series_command == 'add':
        row = volumes.append(store, args.series, args.sources, expect_revision=args.expect_revision)
        return {'schema_version':1, 'series':row, 'source_verified':True}
    if args.series_command == 'recover':
        row = volumes.recover(store, args.series, args.revision, expect_revision=args.expect_revision)
        return {'schema_version':1, 'series':row, 'source_verified':True}
    if args.series_command in ('prepare', 'cast', 'evidence', 'link', 'dossier', 'cast-file'):
        from . import volume_cast

        series = volumes.read(store, args.series, args.revision)
        if args.series_command == 'prepare':
            if args.from_job:
                return volume_cast.adopt(store, series, args.cast_analysis, args.from_job)
            return volume_cast.prepare(store, series, args.cast_analysis, args.volume)
        if args.series_command == 'cast':
            return volume_cast.catalog(store, series, args.cast_analysis)
        from . import volume_dossier

        if args.series_command == 'evidence':
            return volume_dossier.find_evidence(store, series, args.cast_analysis, args.members, args.volume,
                                               terms=args.term, link_id=args.link)
        if args.series_command == 'link':
            return volume_dossier.link(store, series, args.cast_analysis, args.members, args.cite, extends=args.extends)
        if args.series_command == 'cast-file':
            if args.base is not None or args.carry is not None:
                from . import cast_series
                from .core import Error, loadjson

                if args.base is None or args.carry is None or any(
                        (args.actor, args.register, args.portrayal, args.embodiment)):
                    raise Error('series_cast_carry','Use --base and --carry together with a saved-actor or linked-background cast file.')
                volume_cast.selection(series, (args.volume,))
                volume = series['volumes'][args.volume - 1]
                record = volume_cast.find_record(store, series, volume, args.cast_analysis)
                return cast_series.carry(store, volume['source_sha256'], loadjson(args.base), loadjson(args.carry),
                                         record)
            return volume_dossier.actor_file(store, series, args.cast_analysis, args.volume, args.actor,
                                            args.register, args.portrayal, args.embodiment)
        return volume_dossier.dossier(store, series, args.cast_analysis, args.link, number=args.volume)
    return volumes.inspect(store, args.series, revision=args.revision, content=args.content)
