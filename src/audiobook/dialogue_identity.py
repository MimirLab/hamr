"""Source-bound identities for naming variants and first-person reporting tags."""

from bisect import bisect_right
from collections import defaultdict
import re

from .core import key


REVISION = 83
RULE_REVISIONS = {'faithful-40':2,'faithful-41':3,'faithful-42':3,'faithful-43':4,
                  'faithful-44':4,'faithful-45':5,'faithful-46':5,'faithful-47':6,
                  'faithful-48':6,'faithful-49':7,'faithful-50':8,'faithful-51':8,
                  'faithful-52':8,'faithful-53':9,'faithful-54':10,'faithful-55':10,'faithful-56':11,
                  'faithful-57':12,'faithful-58':13,'faithful-59':13,'faithful-60':13,'faithful-61':13,'faithful-62':13,'faithful-63':13,
                  'faithful-64':14,'faithful-65':15,'faithful-66':16,'faithful-67':17,'faithful-68':18,
                  'faithful-69':19,'faithful-70':20,'faithful-71':21,'faithful-72':22,'faithful-73':23,'faithful-74':24,
                  'faithful-75':25,'faithful-76':26,'faithful-77':27,'faithful-78':28,'faithful-79':29,
                  'faithful-80':30,'faithful-81':31,'faithful-82':31,'faithful-83':32,'faithful-84':33,
                  'faithful-85':34,'faithful-86':35,'faithful-87':36,'faithful-88':37,'faithful-89':38,
                  'faithful-90':39,'faithful-91':40,'faithful-92':41,'faithful-93':42,'faithful-94':43,
                  'faithful-95':44,'faithful-96':45,'faithful-97':46,'faithful-98':47,
                  'faithful-99':48,'faithful-100':49,'faithful-101':50,'faithful-102':51,
                  'faithful-103':52,'faithful-104':52,'faithful-105':52,'faithful-106':52,'faithful-107':53,
                  'faithful-108':54,'faithful-109':55,'faithful-110':56,'faithful-111':57,
                  'faithful-112':57,'faithful-113':58,'faithful-114':59,'faithful-115':60,'faithful-116':61,
                  'faithful-117':62,'faithful-118':63,'faithful-119':63,'faithful-120':63,'faithful-121':64,
                  'faithful-122':65,'faithful-123':66,'faithful-124':67,'faithful-125':67,'faithful-126':68,
                  'faithful-127':69,'faithful-128':70,'faithful-129':71,'faithful-130':71,'faithful-131':71,
                  'faithful-132':72,'faithful-133':72,'faithful-134':72,'faithful-135':73,'faithful-136':74,
                  'faithful-137':75,'faithful-138':76,'faithful-139':77,'faithful-140':78,
                  'faithful-141':79,'faithful-142':79,'faithful-143':79,'faithful-144':80,'faithful-145':81,
                  'faithful-146':82,'faithful-147':83,'faithful-148':83,'faithful-149':84,'faithful-150':85,
                  'faithful-151':86,'faithful-152':87,'faithful-153':87,'faithful-154':87,
                  'faithful-155':88,'faithful-156':89,'faithful-157':90,'faithful-158':91,'faithful-159':92,
                  'faithful-160':93,'faithful-161':94,'faithful-162':95,'faithful-163':95,'faithful-164':95,
                  'faithful-165':95, 'faithful-166':95, 'faithful-167':96, 'faithful-168':97,
                  'faithful-169':98, 'faithful-170':98, 'faithful-171':99, 'faithful-172':100,
                  'faithful-173':101, 'faithful-174':102, 'faithful-175':103, 'faithful-176':104,
                  'faithful-177':105, 'faithful-178':106, 'faithful-179':107, 'faithful-180':108,
                  'faithful-181':109, 'faithful-182':110, 'faithful-183':111, 'faithful-206':112,
                  'faithful-207':113, 'faithful-208':114, 'faithful-209':115, 'faithful-210':116, 'faithful-211':117,
                  'faithful-212':118, 'faithful-213':119, 'faithful-214':120, 'faithful-215':121,
                  'faithful-216':122, 'faithful-217':123, 'faithful-218':124, 'faithful-219':125, 'faithful-220':126, 'faithful-221':127, 'faithful-222':128, 'faithful-223':129, 'faithful-224':130, 'faithful-225':131, 'faithful-226':132, 'faithful-227':133, 'faithful-228':134, 'faithful-229':135, 'faithful-230':136, 'faithful-231':137, 'faithful-232':138, 'faithful-233':139, 'faithful-234':140, 'faithful-235':141, 'faithful-236':142, 'faithful-237':143, 'faithful-238':144, 'faithful-239':145, 'faithful-240':146, 'faithful-241':147, 'faithful-242':148, 'faithful-243':149, 'faithful-244':150, 'faithful-245':151, 'faithful-246':152, 'faithful-247':153, 'faithful-248':154, 'faithful-249':155, 'faithful-250':156, 'faithful-251':157, 'faithful-252':158, 'faithful-253':159, 'faithful-254':160, 'faithful-255':161, 'faithful-256':162, 'faithful-257':163, 'faithful-258':164, 'faithful-259':165, 'faithful-260':166, 'faithful-261':167, 'faithful-262':168, 'faithful-263':169, 'faithful-264':170, 'faithful-265':171, 'faithful-266':172, 'faithful-267':173, 'faithful-268':174, 'faithful-269':175, 'faithful-270':176, 'faithful-271':177, 'faithful-272':178, 'faithful-273':179, 'faithful-274':180, 'faithful-275':181, 'faithful-276':182, 'faithful-277':183, 'faithful-278':184, 'faithful-279':185, 'faithful-280':186, 'faithful-281':187, 'faithful-282':188, 'faithful-283':189, 'faithful-284':190, 'faithful-285':191, 'faithful-286':192, 'faithful-287':193, 'faithful-288':194, 'faithful-289':195, 'faithful-290':196, 'faithful-291':197, 'faithful-292':198, 'faithful-293':199, 'faithful-294':200, 'faithful-295':201, 'faithful-296':202, 'faithful-297':203, 'faithful-298':204, 'faithful-299':205, 'faithful-300':206, 'faithful-301':207, 'faithful-302':208, 'faithful-303':209, 'faithful-304':210, 'faithful-305':211, 'faithful-306':212, 'faithful-307':213, 'faithful-308':214, 'faithful-309':215, 'faithful-310':216, 'faithful-311':217, 'faithful-312':218, 'faithful-313':219, 'faithful-314':220, 'faithful-315':221, 'faithful-318':224, 'faithful-319':225, 'faithful-320':226, 'faithful-321':227, 'faithful-322':228, 'faithful-323':229, 'faithful-324':230, 'faithful-329':235, 'faithful-328':234, 'faithful-327':233, 'faithful-326':232, 'faithful-325':231}

RULE_REVISIONS['faithful-331'] = 236
RULE_REVISIONS['faithful-332'] = 237
RULE_REVISIONS['faithful-333'] = 238
RULE_REVISIONS['faithful-334'] = 239
RULE_REVISIONS['faithful-335'] = 240
RULE_REVISIONS['faithful-336'] = 241
RULE_REVISIONS['faithful-337'] = RULE_REVISIONS['faithful-336']
RULE_REVISIONS['faithful-338'] = RULE_REVISIONS['faithful-337']
RULE_REVISIONS['faithful-339'] = 242
RULE_REVISIONS['faithful-340'] = 243
RULE_REVISIONS['faithful-341'] = 244
RULE_REVISIONS['faithful-342'] = 245
RULE_REVISIONS['faithful-343'] = 246
RULE_REVISIONS['faithful-344'] = 247
RULE_REVISIONS['faithful-345'] = 247
RULE_REVISIONS['faithful-346'] = 247
RULE_REVISIONS['faithful-347'] = 247
RULE_REVISIONS['faithful-348'] = 247
RULE_REVISIONS['faithful-349'] = 247
RULE_REVISIONS['faithful-350'] = 248
RULE_REVISIONS['faithful-351'] = 249
RULE_REVISIONS['faithful-352'] = 250
RULE_REVISIONS['faithful-353'] = 251
RULE_REVISIONS['faithful-354'] = 251
RULE_REVISIONS['faithful-355'] = 252
RULE_REVISIONS['faithful-356'] = 253
RULE_REVISIONS['faithful-357'] = 254
RULE_REVISIONS['faithful-358'] = 255
RULE_REVISIONS['faithful-359'] = RULE_REVISIONS['faithful-358']
RULE_REVISIONS['faithful-360'] = RULE_REVISIONS['faithful-359']
RULE_REVISIONS['faithful-361'] = 256
RULE_REVISIONS['faithful-362'] = RULE_REVISIONS['faithful-361']
RULE_REVISIONS['faithful-363'] = 257
RULE_REVISIONS['faithful-364'] = RULE_REVISIONS['faithful-363']
RULE_REVISIONS['faithful-365'] = RULE_REVISIONS['faithful-364']
RULE_REVISIONS['faithful-366'] = RULE_REVISIONS['faithful-365']
RULE_REVISIONS['faithful-367'] = RULE_REVISIONS['faithful-366']
RULE_REVISIONS['faithful-368'] = RULE_REVISIONS['faithful-367']
RULE_REVISIONS['faithful-369'] = RULE_REVISIONS['faithful-368']
RULE_REVISIONS['faithful-370'] = RULE_REVISIONS['faithful-369']
RULE_REVISIONS['faithful-371'] = RULE_REVISIONS['faithful-370']
RULE_REVISIONS['faithful-372'] = RULE_REVISIONS['faithful-371']
RULE_REVISIONS['faithful-373'] = 258
RULE_REVISIONS['faithful-374'] = 258
RULE_REVISIONS['faithful-375'] = 259
RULE_REVISIONS['faithful-376'] = 260
RULE_REVISIONS['faithful-377'] = 261
RULE_REVISIONS['faithful-378'] = 262
RULE_REVISIONS['faithful-379'] = 263
RULE_REVISIONS['faithful-380'] = 264
RULE_REVISIONS['faithful-381'] = 265
RULE_REVISIONS['faithful-382'] = 266
RULE_REVISIONS['faithful-383'] = 267
RULE_REVISIONS['faithful-384'] = 268
RULE_REVISIONS['faithful-385'] = 269
RULE_REVISIONS['faithful-386'] = 270
RULE_REVISIONS['faithful-387'] = 271
RULE_REVISIONS['faithful-388'] = 272
RULE_REVISIONS['faithful-389'] = 273
RULE_REVISIONS['faithful-390'] = 274
RULE_REVISIONS['faithful-391'] = 275
RULE_REVISIONS['faithful-392'] = 276
RULE_REVISIONS['faithful-393'] = 277
RULE_REVISIONS['faithful-394'] = 278
RULE_REVISIONS['faithful-395'] = 279
RULE_REVISIONS['faithful-396'] = 279
RULE_REVISIONS['faithful-397'] = 280
RULE_REVISIONS['faithful-398'] = 281
RULE_REVISIONS['faithful-399'] = 282
RULE_REVISIONS['faithful-400'] = 283
RULE_REVISIONS['faithful-401'] = 284
RULE_REVISIONS['faithful-402'] = 285
RULE_REVISIONS['faithful-403'] = 286
RULE_REVISIONS['faithful-404'] = 287
RULE_REVISIONS['faithful-405'] = 288
RULE_REVISIONS['faithful-406'] = 289
RULE_REVISIONS['faithful-407'] = 290
RULE_REVISIONS['faithful-408'] = 291
RULE_REVISIONS['faithful-409'] = 292
RULE_REVISIONS['faithful-410'] = 293
RULE_REVISIONS['faithful-411'] = 294
RULE_REVISIONS['faithful-412'] = 295
RULE_REVISIONS['faithful-413'] = 296
RULE_REVISIONS['faithful-414'] = 297
RULE_REVISIONS['faithful-415'] = 298
RULE_REVISIONS['faithful-416'] = 299
RULE_REVISIONS['faithful-417'] = 300
RULE_REVISIONS['faithful-418'] = 301
RULE_REVISIONS['faithful-419'] = 302
RULE_REVISIONS['faithful-420'] = 303
RULE_REVISIONS['faithful-421'] = 304
RULE_REVISIONS['faithful-422'] = 305
RULE_REVISIONS['faithful-423'] = 306
RULE_REVISIONS['faithful-424'] = 307
RULE_REVISIONS['faithful-425'] = 308
RULE_REVISIONS['faithful-426'] = 309
RULE_REVISIONS['faithful-427'] = 310
RULE_REVISIONS['faithful-428'] = 311
RULE_REVISIONS['faithful-429'] = 312
RULE_REVISIONS['faithful-430'] = 313
RULE_REVISIONS['faithful-431'] = 314
RULE_REVISIONS['faithful-432'] = 315
RULE_REVISIONS['faithful-433'] = 316
RULE_REVISIONS['faithful-434'] = 317
RULE_REVISIONS['faithful-435'] = 318
RULE_REVISIONS['faithful-436'] = 319
RULE_REVISIONS['faithful-437'] = 320
RULE_REVISIONS['faithful-438'] = 321
RULE_REVISIONS['faithful-439'] = 322
RULE_REVISIONS['faithful-440'] = 323
RULE_REVISIONS['faithful-441'] = 324
RULE_REVISIONS['faithful-442'] = 325
RULE_REVISIONS['faithful-443'] = 326
RULE_REVISIONS['faithful-444'] = 327
RULE_REVISIONS['faithful-445'] = 328
RULE_REVISIONS['faithful-446'] = 329
RULE_REVISIONS['faithful-447'] = 330
RULE_REVISIONS['faithful-448'] = 331
RULE_REVISIONS['faithful-449'] = 332
RULE_REVISIONS['faithful-450'] = 333
RULE_REVISIONS['faithful-451'] = 334
RULE_REVISIONS['faithful-452'] = 335
RULE_REVISIONS['faithful-453'] = 336
RULE_REVISIONS['faithful-454'] = 337
RULE_REVISIONS['faithful-455'] = 338
RULE_REVISIONS['faithful-456'] = 339
RULE_REVISIONS['faithful-457'] = 340
RULE_REVISIONS['faithful-458'] = 341
RULE_REVISIONS['faithful-459'] = 342
RULE_REVISIONS['faithful-460'] = 343
RULE_REVISIONS['faithful-461'] = 344
RULE_REVISIONS['faithful-462'] = 345
RULE_REVISIONS['faithful-463'] = 346
RULE_REVISIONS['faithful-464'] = 347
RULE_REVISIONS['faithful-465'] = 348
RULE_REVISIONS['faithful-466'] = 349
RULE_REVISIONS['faithful-467'] = 350
RULE_REVISIONS['faithful-468'] = 351
RULE_REVISIONS['faithful-469'] = 352
RULE_REVISIONS['faithful-470'] = 353
RULE_REVISIONS['faithful-471'] = 354
RULE_REVISIONS['faithful-472'] = 355
RULE_REVISIONS['faithful-473'] = 356
RULE_REVISIONS['faithful-474'] = 357
RULE_REVISIONS['faithful-475'] = 358
RULE_REVISIONS['faithful-476'] = 359
RULE_REVISIONS['faithful-477'] = 360
RULE_REVISIONS['faithful-478'] = 361
RULE_REVISIONS['faithful-479'] = 362
RULE_REVISIONS['faithful-480'] = 363
RULE_REVISIONS['faithful-481'] = 364
RULE_REVISIONS['faithful-482'] = 365
RULE_REVISIONS['faithful-483'] = 366
RULE_REVISIONS['faithful-484'] = 367
RULE_REVISIONS['faithful-485'] = 368
RULE_REVISIONS['faithful-486'] = 369
RULE_REVISIONS['faithful-487'] = 370
RULE_REVISIONS['faithful-488'] = 371
RULE_REVISIONS['faithful-489'] = 372
RULE_REVISIONS['faithful-490'] = 373
RULE_REVISIONS['faithful-491'] = 374
RULE_REVISIONS['faithful-492'] = 375
RULE_REVISIONS['faithful-493'] = 376
RULE_REVISIONS['faithful-494'] = 377
RULE_REVISIONS['faithful-495'] = 378
RULE_REVISIONS['faithful-496'] = 379
RULE_REVISIONS['faithful-497'] = 380
RULE_REVISIONS['faithful-498'] = 381
RULE_REVISIONS['faithful-499'] = 382
RULE_REVISIONS['faithful-500'] = 383
RULE_REVISIONS['faithful-501'] = 384
RULE_REVISIONS['faithful-502'] = 385
RULE_REVISIONS['faithful-503'] = 386
RULE_REVISIONS['faithful-504'] = 387
RULE_REVISIONS['faithful-505'] = 388
RULE_REVISIONS['faithful-506'] = 389
RULE_REVISIONS['faithful-507'] = 390
RULE_REVISIONS['faithful-508'] = 391
RULE_REVISIONS['faithful-509'] = 392
RULE_REVISIONS['faithful-510'] = 393
RULE_REVISIONS['faithful-511'] = 394
RULE_REVISIONS['faithful-512'] = 395
RULE_REVISIONS['faithful-513'] = 396
RULE_REVISIONS['faithful-514'] = 397
RULE_REVISIONS['faithful-515'] = 398
RULE_REVISIONS['faithful-516'] = 399
RULE_REVISIONS['faithful-517'] = 400
RULE_REVISIONS['faithful-518'] = 401
RULE_REVISIONS['faithful-519'] = 402
RULE_REVISIONS['faithful-520'] = 403
RULE_REVISIONS['faithful-521'] = 404
RULE_REVISIONS['faithful-522'] = 405
RULE_REVISIONS['faithful-523'] = 406
RULE_REVISIONS['faithful-524'] = 407
RULE_REVISIONS['faithful-525'] = 408
RULE_REVISIONS['faithful-526'] = 409
RULE_REVISIONS['faithful-527'] = 410
RULE_REVISIONS['faithful-528'] = 411
RULE_REVISIONS['faithful-529'] = 412
RULE_REVISIONS['faithful-530'] = 413
RULE_REVISIONS['faithful-531'] = 414
RULE_REVISIONS['faithful-532'] = 415
RULE_REVISIONS['faithful-533'] = 416
RULE_REVISIONS['faithful-534'] = 417
RULE_REVISIONS['faithful-535'] = 418
RULE_REVISIONS['faithful-536'] = 419
RULE_REVISIONS['faithful-537'] = 420
RULE_REVISIONS['faithful-538'] = 421
RULE_REVISIONS['faithful-539'] = 422
RULE_REVISIONS['faithful-540'] = 423
RULE_REVISIONS['faithful-541'] = 424
RULE_REVISIONS['faithful-542'] = 425
RULE_REVISIONS['faithful-543'] = 426
RULE_REVISIONS['faithful-544'] = 427
RULE_REVISIONS['faithful-545'] = 428
RULE_REVISIONS['faithful-546'] = 429
RULE_REVISIONS['faithful-547'] = 430
RULE_REVISIONS['faithful-548'] = 430
RULE_REVISIONS['faithful-549'] = 431
RULE_REVISIONS['faithful-550'] = 432
RULE_REVISIONS['faithful-551'] = 433
RULE_REVISIONS['faithful-552'] = 434
RULE_REVISIONS['faithful-553'] = 435
RULE_REVISIONS['faithful-554'] = 436
RULE_REVISIONS['faithful-555'] = 437
RULE_REVISIONS['faithful-556'] = 438
RULE_REVISIONS['faithful-557'] = 439
RULE_REVISIONS['faithful-558'] = RULE_REVISIONS['faithful-557']
RULE_REVISIONS['faithful-559'] = 440
RULE_REVISIONS['faithful-560'] = 441
RULE_REVISIONS['faithful-561'] = RULE_REVISIONS['faithful-560']
RULE_REVISIONS['faithful-562'] = RULE_REVISIONS['faithful-561']
RULE_REVISIONS['faithful-563'] = 442
RULE_REVISIONS['faithful-564'] = RULE_REVISIONS['faithful-563']
RULE_REVISIONS['faithful-565'] = RULE_REVISIONS['faithful-564']
RULE_REVISIONS['faithful-566'] = RULE_REVISIONS['faithful-565']
RULE_REVISIONS['faithful-567'] = 443
RULE_REVISIONS['faithful-568'] = 444
RULE_REVISIONS['faithful-569'] = RULE_REVISIONS['faithful-568']
RULE_REVISIONS['faithful-570'] = RULE_REVISIONS['faithful-569']
RULE_REVISIONS['faithful-571'] = RULE_REVISIONS['faithful-570']
RULE_REVISIONS['faithful-572'] = RULE_REVISIONS['faithful-571']
RULE_REVISIONS['faithful-573'] = RULE_REVISIONS['faithful-572']
RULE_REVISIONS['faithful-574'] = 445
RULE_REVISIONS['faithful-575'] = 446

KINSHIP_PRESENTATION = {
    **dict.fromkeys(('mother','mama','mamma','mom','mum','grandmother','grandma','aunt','sister',
                     'daughter','niece','wife'),'feminine'),
    **dict.fromkeys(('father','papa','dad','grandfather','grandpa','uncle','brother',
                     'son','nephew','husband'),'masculine'),
}
KINSHIP_HEADS = '|'.join((*KINSHIP_PRESENTATION,'parent','child','cousin','sibling','spouse'))
POSSESSIVE_KINSHIP = rf"(?:['’]s|(?<=s)['’])[ \t]+(?i:{KINSHIP_HEADS})(?![\w'’-])"


def for_rules(rule_revision):
    return RULE_REVISIONS.get(rule_revision,1)


def scene_scope(role):
    return role.get('scope_scenes',role.get('scope_scene'))


def in_scene(scope, scene):
    if isinstance(scope,list):
        return scene in scope
    return scope is None or scope==scene


# The duel recognizer replays this vocabulary in older revisions.
VOCAL_TAG_VERBS_445 = r'(?:blustered|stammered)'
# Complements the shared pronoun and indefinite-reference vocabulary for bare subjects.
OTHER_DETERMINERS = re.compile(r'(?i:(?:some|any|every|no)(?:thing|body|one)|no-one|'
                               r'all|any|enough|few|fewer|least|less|little|many|more|most|much|neither|'
                               r'none|several|some|such|these|those|this|that|ours|theirs|mine|yours|hers)')
TITLES = frozenset(('mr','mrs','ms','miss','dr','prof','rev','capt','sgt','col','sir','lady'))
NON_NAMES = frozenset(('a','an','the','my','his','her','we','i','you','he','she','they',
                       'no','yes','oh','then','now','what','when','why','how'))
COURTESY_ADDRESSES = frozenset(("ma'am","maam","madam","madame","sir","miss","mister",
                               "monsieur","mademoiselle","your grace","your highness"))
CHAPTER = re.compile(r'(?i:chapter|book|part)\s+(?:\d+|[IVXLCDMivxlcdm]+|'
    r'(?i:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|'
    r'fifteen|sixteen|seventeen|eighteen|nineteen|twenty(?:[- ]\w+)?|thirty(?:[- ]\w+)?))(?!\w)')
POV_LABEL = re.compile(r'\s*(?:[·|]|[:—]\s*(?i:POV)\s*:?\s*)\s*(?P<name>\S.*?)\s*$')
NAME_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*\.?")
FAMILY_TITLE = re.compile(r"\b(?P<title>Mr|Mrs|Ms|Miss)\.?[ \t]+"
                          r"(?P<name>[^\W\d_]+(?:[-'’][^\W\d_]+)*)\b")
SELF_NAME = re.compile(r'(?<!\w)[Mm]y name (?:is|was)\s+(?P<name>[^.!?;:\n]+?)(?=[.!?;,:\n]|$)')
SELF_NAME_REASSURANCE = re.compile(
    r'[ \t]*(?P<report>(?P<actor>he|she|they)[ \t]+'
    r'(?P<verb>(?:re)?assur(?:ed|es))[ \t]+(?:her|him|them|me|us)\.)[ \t]*',re.I
)
PERSON_TOKEN = r"[A-Z][^\W\d_]*(?:[-'’][^\W\d_]+)*"
# Keep the honorific and surname together in an explicit report, even when
# a lowercase particle separates them.
TITLED_PARTICLE_NAME = (
    r"(?:Mr|Mrs|Ms|Dr|Prof|Rev|Capt|Sgt|Col)\.[ \t]+"
    r"(?:(?:van|von)[ \t]+d(?:e|en|er)|de[ \t]+l(?:a|as|os)|"
    rf"da|das|de|del|di|dos|du|ten|ter|van|von)[ \t]+{PERSON_TOKEN}(?![\w'’-])")
UNREPORTED_SELF_NAME = re.compile(
    rf"\b(?:[Mm]y name (?:is|was)\s+|I (?:am|was)\s+|I['’]m\s+|[Yy]our servant,\s+)"
    rf"(?P<name>{PERSON_TOKEN}(?:[ \t]+[A-Z]\.)?[ \t]+{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?)"
    r"(?=[,.!?;:…]|$)")
SELF_ADDRESS = re.compile(r'[ \t]*I (?:told|asked|reminded|said to|kept telling|was telling) '
                          r'myself\b',re.I)
FIRST_PERSON = re.compile(r"\b(?:I|me|my|myself)\b")
TO_ME = re.compile(r"\b(?:turned|looked|spoke|said|cried|replied|added|whispered|called)\s+to me"
                   r"(?:\s+[a-z]+ly)?\s*[.!?:,]\s*$")
CONTACT = re.compile(r"(?:^|(?<=[.!?\n]))\s*(?:[Hh]e|[Ss]he|[Tt]hey)\s+(?:patted|tapped|touched)\s+me"
                     r"\s+on the (?:shoulder|arm)\s*[.!?:,]\s*$")
NAME_QUESTION = re.compile(r"(?:what(?: is|['’]s) your (?:full )?name|(?:your )?name(?:,? please)?)\s*\?",re.I)
IDENTITY_QUESTION = re.compile(r'(?:…|\.\.\.)?\s*who are you\?',re.I)
NAME_PREFIX = re.compile(r"^(?:I am|I['’]m)\s+",re.I)
SHORT_SELF_NAME = re.compile(rf"(?:I am|I['’]m)[ \t]+(?P<name>{PERSON_TOKEN})[,!.]")
RESTATED_FULL_NAME = re.compile(
    rf'(?P<name>{PERSON_TOKEN})[ \t]+{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?\.(?:[ \t]|$)')
VOICE_ASIDE = re.compile(r"(?:his|her|their) voice\s+[^.!?;:“”‘’\"\n]{1,160}[.!?]",re.I)
GREETING = re.compile(r"^\s*(?:hey|hello|hi|oh|ah|er|well|look|listen)\s*,\s*",re.I)
GREETING_ADDRESSEE = re.compile(
    r'^\s*(?i:hello|hi|(?:good[ \t]+)?(?:morning|afternoon|evening)|good[ \t]+(?:day|night))\s*,\s*'
    rf'(?P<name>(?:(?:{"|".join(title.title() for title in sorted(TITLES))})\.?[ \t]+)?'
    rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})(?=[ \t]*(?:[,.;:!?…]|$))')
SUPPLEMENT = re.compile(r'(?:about (?:the )?author|acknowledg[e]?ments|'
                        r'(?:a )?(?:preview|excerpt) (?:of|from) [^.!?]+)',re.I)


def normalize_name(label):
    words = label.casefold().split()
    if words and words[0].rstrip('.') in TITLES:
        words[0] = words[0].rstrip('.')
    return ' '.join(words)


def courtesy_address(label):
    return normalize_name(label).replace('’',"'").removeprefix('dear ') in COURTESY_ADDRESSES


def person_name(label):
    label = label.strip().removesuffix('.')
    words = label.split()
    if (not 1<=len(words)<=3 or normalize_name(label).split()[0] in NON_NAMES
            or any(not word[0].isupper() or not NAME_WORD.fullmatch(word) for word in words)
            or len(words)==1 and normalize_name(label) in TITLES):
        return None
    return ' '.join(words)


def bare_reporting_name(label):
    from .boundaries import DAYS
    from .cast_dossier import SUBJECT_PRONOUNS
    from .cast_evidence import INDEFINITE_REFERENCE

    return (person_name(label) and label not in DAYS and label.casefold() not in SUBJECT_PRONOUNS
            and not INDEFINITE_REFERENCE.fullmatch(label) and not OTHER_DETERMINERS.fullmatch(label))


def bare_name_candidates(name, roles, scene):
    """Keep every plausible scoped owner, including colliding exact labels and surnames."""
    target = normalize_name(name)
    matches = {}
    for owner,role in roles.items():
        if owner=='narrator' or not in_scene(scene_scope(role),scene):
            continue
        for printed in (role['label'],*role.get('aliases',())):
            form = normalize_name(printed)
            if form==target:
                matches[owner] = True
            else:
                tokens = printed.split()
                if tokens and normalize_name(tokens[0]).rstrip('.') in TITLES:
                    tokens = tokens[1:]
                if (tokens and person_name(tokens[0]) and person_name(tokens[-1])
                        and not any(word.casefold() in ('and','&') for word in tokens)
                        and target in (normalize_name(tokens[0]),normalize_name(tokens[-1]))):
                    matches.setdefault(owner,False)
    return matches


def nominal_reference(label):
    return label[:1].islower() or label.casefold().startswith(
        ('the ','a ','an ','my ','your ','his ','her ','our ','their ','this ','that ','its '))


def narrated_family_members(text, name, start, stop):
    """Find distinct named relatives in the prose immediately before a report."""
    if not person_name(name) or any(char.isspace() for char in name):
        return ()
    surname = name.casefold()
    members = {}
    for match in FAMILY_TITLE.finditer(text,start,stop):
        name = re.sub(r"['’]s$","",match['name'],flags=re.I)
        if name.casefold()!=surname or not person_name(name):
            continue
        end = match.start('name')+len(name)
        label = text[match.start():end]
        members.setdefault(normalize_name(label),(label,match.start(),end))
    if len({form.split()[0]=='mr' for form in members})==2:
        return tuple(members.values())
    return ()


def heading(block):
    """Return whether a block starts a story section, plus a printed POV label."""
    lines = block.source.strip().splitlines()
    line = lines[0] if lines else ''
    if len(lines)==2 and line.strip().casefold() in {'chapter','book','part'}:
        line += ' '+lines[1].strip()
    match = CHAPTER.match(line.strip())
    if not match:
        return False, None
    rest = line.strip()[match.end():]
    if labelled := POV_LABEL.fullmatch(rest):
        name = person_name(labelled['name'])
        if name and len(block.source.splitlines())==1:
            start = block.source.index(labelled['name'])
            return True, {'label':name,'kind':'named_viewpoint_heading',
                          'source':{'block':block.id,'start':start,'end':start+len(labelled['name'])}}
    subtitle = len(lines)==1 and rest.lstrip().startswith((':','—','·','|'))
    return bool(re.fullmatch(r'\s*[.]?\s*',rest) or subtitle or block.role=='heading'), None


def source_role_id(source_sha, label, scope):
    return 'character:'+key([source_sha,label.casefold(),scope])[:24]


def bind_names(names, roles, source_sha, *, replay_scoped=False, keep_printed_scopes=False):
    """Keep scoped roles separate and reject ambiguous short family names."""
    entries = defaultdict(set)
    for (surface,scope),label in names.items():
        entries[normalize_name(label),scope].add(surface)
    if keep_printed_scopes:
        for (_,scope),surfaces in entries.items():
            if scope is None:
                continue
            label = min(names[surface,scope] for surface in surfaces)
            identifier = source_role_id(source_sha,label,scope)
            if identifier in roles:
                roles[identifier].setdefault('scope_scene',scope)
    role_names = defaultdict(set)
    for ident,role in roles.items():
        if ident!='narrator':
            for label in (role['label'],*role.get('aliases',[])):
                role_names[normalize_name(label),role.get('scope_scene')].add(ident)

    families = defaultdict(set)
    for normalized,scope in entries.keys()|role_names.keys():
        words = normalized.split()
        if scope is None and len(words)>=2:
            families[words[-1]].add(normalized)

    bindings, ambiguities = {}, {}
    for (normalized,scope),surfaces in sorted(entries.items(),key=lambda row:(row[0][1] is not None,row[0][0],str(row[0][1]))):
        if scope is None and ' ' not in normalized and len(families.get(normalized,()))>1:
            ambiguities[normalized] = sorted(families[normalized])
            continue
        labels = sorted(names[surface,scope] for surface in surfaces)
        printed_role = source_role_id(source_sha,labels[0],scope)
        ids = role_names.get((normalized,scope),set())
        # An authored role can be addressed by its exact label in any scene.
        if not ids and scope is not None:
            if (replay_scoped and printed_role in roles
                    and roles[printed_role].get('scope_scene',scope)==scope):
                # Exported settings keep the source-derived ID. A second
                # scene's identical display label cannot shadow this role.
                ids = {printed_role}
            else:
                ids = role_names.get((normalized,None),set())
        if len(ids)>1:
            continue
        ident = next(iter(ids)) if ids else printed_role
        role = roles.setdefault(ident,{'id':ident,'label':labels[0]})
        if role.get('label')==ident:
            role['label'] = labels[0]
        role['aliases'] = list(dict.fromkeys([*role.get('aliases',[]),*labels]))
        role.setdefault('discovery','explicit_reporting_clause')
        role.setdefault('scope_scene',scope)
        for surface in surfaces:
            bindings[surface,scope] = ident
    return bindings, ambiguities


def source_at(locations, offsets, start, end):
    i = bisect_right(offsets,start)-1
    block,first,last = locations[i]
    if first<=start<end<=last:
        return {'block':block.id,'start':start-first,'end':end-first}
    return None


def address(line, *, greeting=False, leading_greeting=False):
    """Read a printed vocative and identify its offset in the quote interior."""
    candidates = []
    opening = re.match(r"\s*(?:(?i:my dear|listen|look|well|oh)\s*,?\s+)?([^,!?;:]+?),",line)
    closing = re.search(r",\s*((?:(?i:my dear)\s+)?[^,;:!?]+)[.!?]?\s*$",line.rstrip().removesuffix(','))
    middle = re.finditer(r",\s*([^,!?;:]+?),\s*(?=[^.!?;]*(?:\byou\b|\byour\b))",line)
    greeted = GREETING_ADDRESSEE.match(line) if leading_greeting else None
    for match in (greeted or opening,closing,*middle):
        if match:
            raw = match[1].strip()
            if greeting and match is opening and raw.casefold() in ('hello','hi','good morning','good evening'):
                continue
            label = person_name(re.sub(r'^(?i:my dear)\s+','',raw))
            if label:
                start = match.start(1)+match[1].index(label) if label in match[1] else match.start(1)
                candidates.append((label,start))
    if len({normalize_name(label) for label,_ in candidates})==1:
        return candidates[0]
    return None


def summons(line):
    """A string of calls can print the short and long form of the same name."""
    matches = list(re.finditer(r'(?:^|(?<=!))\s*(?:I say,\s*)?([^!]+)!',line))
    # Do not use a shout that names several different people.
    names = [(label,match.start(1),match.end(1)) for match in matches if (label := person_name(match[1]))]
    if not names or len(names)!=len(matches) or not line.rstrip().endswith('!'):
        return []
    forms = {normalize_name(label).split()[0] for label,_,_ in names
             if ' ' in label and normalize_name(label).split()[0] not in TITLES}
    if len(forms)>1 or len({normalize_name(label).split()[-1] for label,_,_ in names})!=1:
        return []
    return sorted(names,key=lambda row:(-len(row[0].split()),row[1]))


def name_answer(text, quotes, own, index):
    """Use the first-person answer to an immediately preceding name question."""
    if not index:
        return None
    question,reply = quotes[index-1:index+1]
    if 'spoken_form' in question['fragment']:
        return None
    if not NAME_QUESTION.fullmatch(text[question['start']+1:question['end']-1].strip()):
        return None
    start,stop = question['end'],reply['start']
    if text[start:stop].strip():
        report = own[index-1]
        if not report or not start<=report['reporting_start']<report['reporting_end']<=stop:
            return None
        if text[start:report['reporting_start']].strip(' \t\n,'):
            return None
        suffix = text[report['reporting_end']:stop].strip()
        ended = text[report['reporting_start']:report['reporting_end']].rstrip().endswith(('.', '!', '?'))
        if suffix and (ended or re.search(r'[.!?…]',suffix.rstrip('.!?…'))):
            return None
    raw = text[reply['start']+1:reply['end']-1]
    offset = len(raw)-len(raw.lstrip())
    if prefix:=NAME_PREFIX.match(raw[offset:]):
        offset += prefix.end()
    answer = raw[offset:].rstrip(' ,.…!?')
    label = person_name(answer)
    if label is None:
        return None
    start = reply['start']+1+offset
    return label,start,start+len(answer),question['start'],question['end']


def restated_name_answers(text, quotes, locations, offsets, reports, block_order):
    """Verify a short self-introduction when the same speech continues with the full name."""
    from .dialogue_exchange import exchange_witnesses

    for question,opening,restatement in zip(quotes,quotes[1:],quotes[2:]):
        prompt,first,last = (row['fragment'] for row in (question,opening,restatement))
        if (not question['bare'] or any(len(q['parts'])!=1 or q['continued'] or q['mixed_delimiters']
                or q.get('spoken_form') or q.get('narrative_use') for q in (prompt,first,last))
                or last['id'] in reports or prompt['parts'][0]['block']==first['parts'][0]['block']
                or first['parts'][0]['block']!=last['parts'][0]['block']
                or not (report:=reports.get(first['id']))
                or not nominal_reference(report['actor']) or report.get('voice_source')
                or text[question['end']:opening['start']].strip()
                or not opening['end']<=report['reporting_start']<report['reporting_end']<=restatement['start']
                or text[opening['end']:report['reporting_start']].strip()
                or text[report['reporting_end']:restatement['start']].strip()):
            continue
        query = text[question['start']+1:question['end']-1].strip()
        if not (IDENTITY_QUESTION.fullmatch(query) or NAME_QUESTION.fullmatch(query)):
            continue
        start = opening['start']+1
        if (not (short:=SHORT_SELF_NAME.fullmatch(text,start,opening['end']-1))
                or not (full:=RESTATED_FULL_NAME.match(text,restatement['start']+1,restatement['end']-1))
                or short['name']!=full['name'] or not (label:=person_name(short['name']))):
            continue
        proof = exchange_witnesses(text,locations,offsets,block_order,question['start'],restatement['end'])
        source = source_at(locations,offsets,*short.span('name'))
        if proof and source:
            observed = {**report,'introduction_witness':proof}
            evidence = {'kind':'spoken_self_name','source':source}
            yield first['id'],(label,observed,evidence)
            yield last['id'],(label,observed,evidence)


def self_introductions(text, quotes, locations, reports, *, reassurance=False, name_restatements=None):
    """Bind a printed name to one directly reported voice in the same paragraph."""
    from .dialogue_analysis import quotations

    offsets = [first for _,first,_ in locations]
    linked = {}
    for index,row in enumerate(quotes):
        fragment = row['fragment']
        if len(fragment['parts'])!=1 or 'spoken_form' in fragment:
            continue
        first,last = row['start']+1,row['end']-1
        line = text[first:last]
        if not (match := SELF_NAME.search(line)) or SELF_NAME.search(line,match.end()):
            continue
        before = line[:match.start()].rstrip()
        label = person_name(match['name'])
        if not label or (before and before[-1] not in '.!?') or quotations(line).quotations:
            continue
        if not (source := source_at(locations,offsets,first+match.start('name'),first+match.end('name'))):
            continue
        turn = fragment['id']
        report = reports.get(turn)
        earlier = None
        if report is None and index:
            previous = quotes[index-1]
            anchor = previous['fragment']
            if (len(anchor['parts'])==1 and anchor['parts'][0]['block']==source['block']
                    and not SELF_NAME.search(text,previous['start']+1,previous['end']-1)):
                candidate = reports.get(anchor['id'])
                if (reassurance and candidate is None and not before and not anchor.get('spoken_form')
                        and not anchor.get('narrative_use')
                        and (tag := SELF_NAME_REASSURANCE.fullmatch(text,previous['end'],row['start']))):
                    printed = source_at(locations,offsets,*tag.span('report'))
                    actor = source_at(locations,offsets,*tag.span('actor'))
                    if printed and actor and printed['block']==actor['block']==source['block']:
                        candidate = {**actor,'scene':anchor['scene'],'actor':tag['actor'],
                                     'mention_start':actor['start'],'mention_end':actor['end'],
                                     'verb':tag['verb'].casefold(),'reporting_parts':[printed],
                                     'reporting_start':tag.start('report'),'reporting_end':tag.end('report'),
                                     'self_name_reassurance':True}
                if (candidate and previous['end']<=candidate['reporting_start']
                        <candidate['reporting_end']<=row['start']
                        and (not (gap:=text[candidate['reporting_end']:row['start']].strip())
                             or VOICE_ASIDE.fullmatch(gap))):
                    earlier = anchor['id']
                    report = candidate
        if not report or report['block']!=source['block']:
            continue
        if not report.get('self_name_reassurance') and (
                not nominal_reference(report['actor']) or report['actor'].casefold() in {'he','she','they','i','we','you','it'}):
            continue
        evidence = {'kind':'spoken_self_name','source':source}
        linked[turn] = label,report,evidence
        if earlier:
            linked[earlier] = linked[turn]
    if name_restatements is not None:
        for identifier,evidence in restated_name_answers(text,quotes,locations,offsets,reports,name_restatements):
            linked.setdefault(identifier,evidence)
    return linked


def printed_self_names(text, quotes, locations):
    """Offer source-supported name candidates even when the quote has no reporting tag."""
    from .dialogue_analysis import quotations

    offsets = [start for _,start,_ in locations]
    for row in quotes:
        fragment = row['fragment']
        if (len(fragment['parts'])!=1 or fragment.get('speaker') is not None
                or fragment.get('spoken_form') or fragment.get('narrative_use')):
            continue
        start,end = row['start']+1,row['end']-1
        line = text[start:end]
        candidates = list(UNREPORTED_SELF_NAME.finditer(line))
        if len(candidates)!=1 or quotations(line).quotations:
            continue
        match, = candidates
        if (label:=person_name(match['name'])) and (source:=source_at(
                locations,offsets,start+match.start('name'),start+match.end('name'))):
            yield label,source


def clause_address(line):
    """Find an address in a greeting or at a clause boundary inside a quote."""
    candidates = []
    if greeting:=GREETING.match(line):
        candidates.append((greeting.end(), re.split(r'[,!?;:.…]',line[greeting.end():],maxsplit=1)[0]))
    candidates.extend((m.start(1),m[1]) for m in re.finditer(r',\s*([^,;:!?\n]+?)[.!?…](?=\s|$)',line))
    if line.strip().endswith(('!','?')):
        candidates.append((len(line)-len(line.lstrip()),line.strip()[:-1]))
    names = [(label,start+len(raw)-len(raw.lstrip())) for start,raw in candidates
             if (label:=person_name(raw)) and label==raw.strip()]
    if len({normalize_name(label) for label,_ in names})==1:
        return names[0]
    return None


def viewpoints(scenes, reports, frames, *, revision=REVISION):
    """Find a narrator per printed section or coherent, unnamed viewpoint."""
    narration = defaultdict(int)
    report_counts = defaultdict(int)
    exact = defaultdict(list)
    directed = defaultdict(list)
    addresses = defaultdict(list)
    for frame,text,quotes,locations in scenes:
        offsets = [first for _,first,_ in locations]

        def add(container,label,start,end,kind):
            if witness := source_at(locations,offsets,start,end):
                row = {'label':label,'kind':kind,'source':witness}
                container[frame].append(row)
                return row
            return None

        own = [reports.get(q['fragment']['id']) for q in quotes]
        is_i = [bool(report and report['actor']=='I') for report in own]
        report_counts[frame] += sum(is_i)
        cursor = 0
        for start,end in [*((q['start'],q['end']) for q in quotes),(len(text),len(text))]:
            narration[frame] += len(FIRST_PERSON.findall(text,cursor,start))
            for found in SELF_NAME.finditer(text,cursor,start):
                preceding = text[max(cursor,found.start()-32):found.start()].rstrip()
                if (not preceding or preceding[-1] in '.!?') and (label := person_name(found['name'])):
                    add(exact,label,*found.span('name'),'narrator_self_name')
            cursor = end
        for i,row in enumerate(quotes):
            if 'spoken_form' in row['fragment']:
                continue
            first,last = row['start'],row['end']
            line = text[first+1:last-1]
            if revision>=28 and (self_report:=SELF_ADDRESS.match(text,last)):
                name_text = line.strip().rstrip(',!?').rstrip()
                if named:=person_name(name_text):
                    start = first+1+line.index(name_text)
                    report = source_at(locations,offsets,self_report.start(),self_report.end())
                    if report and (evidence:=add(exact,named,start,start+len(name_text),'narrator_addresses_self')):
                        evidence['report'] = report
                        if not is_i[i]:
                            report_counts[frame] += 1
            if is_i[i]:
                for match in SELF_NAME.finditer(line):
                    if label := person_name(match['name']):
                        start,end = match.span('name')
                        add(exact,label,first+1+start,first+1+end,'spoken_self_name')
                if revision>=2 and (answer:=name_answer(text,quotes,own,i)):
                    label,start,end,qstart,qend = answer
                    row = add(exact,label,start,end,'narrator_answers_name_question')
                    if row and (source:=source_at(locations,offsets,qstart,qend)):
                        row['question'] = source
                continue
            if i+1<len(quotes) and is_i[i+1]:
                reply = quotes[i+1]
                response = text[reply['start']+1:reply['end']-1].strip()
                if (not text[last:reply['start']].strip() and re.fullmatch(
                        r"(?i)(?:it['’]s|that['’]s|there['’]s) [^.!?]{1,45} (?:calling|asking for) me[,.!?]?",response)):
                    calls = summons(line)
                    if calls and not (revision>=60 and any(courtesy_address(label) for label,_,_ in calls)):
                        label,start,end = calls[0]
                        call = add(exact,label,first+1+start,first+1+end,'narrator_answers_name_call')
                        aliases = []
                        for other,start,end in calls[1:]:
                            if witness := source_at(locations,offsets,first+1+start,first+1+end):
                                aliases.append({'label':other,'source':witness})
                        if call:
                            call['aliases'] = aliases
            named = address(line) or (clause_address(line) if revision>=2 else None)
            if not named or revision>=60 and courtesy_address(named[0]):
                continue
            label,relative = named
            start = first+1+relative
            nearby_narration = text[quotes[i-1]['end'] if i else 0:first]
            if (not re.search(r'[!?]|\.(?=\s)',line[:relative]) and
                    (TO_ME.search(nearby_narration) or revision>=2 and CONTACT.search(nearby_narration))):
                add(directed,label,start,start+len(label),'narrator_addressed_directly')
            # An immediately adjacent reply with an explicit “I” tag offers
            # weaker evidence. Multiple independent occurrences are required.
            for neighbor in (i-1,i+1):
                if not 0<=neighbor<len(quotes) or not is_i[neighbor]:
                    continue
                left,right = sorted((i,neighbor))
                a,b = quotes[left]['end'],quotes[right]['start']
                gap = text[a:b]
                for report in (own[left],own[right]):
                    if report and a<=report['reporting_start']<report['reporting_end']<=b:
                        p,q = report['reporting_start']-a,report['reporting_end']-a
                        gap = gap[:p]+' '*(q-p)+gap[q:]
                if not re.search(r'\w',gap) and len(gap)<180:
                    add(addresses,label,start,start+len(label),'repeated_address_next_to_i_tag')
                    break
            else:
                stop = quotes[i+1]['start'] if i+1<len(quotes) else len(text)
                report = own[i]
                after = report['reporting_end'] if report and last<=report['reporting_end']<=stop else last
                if re.match(r'\s*[.?!]?\s*I\s+(?:said|asked|replied|answered|nodded|shook|looked|rose|went|took|turned)\b',
                            text[after:stop]):
                    add(addresses,label,start,start+len(label),'address_before_first_person_response')

    chosen = {}
    def groups(rows):
        result = defaultdict(list)
        for row in rows:
            result[normalize_name(row['label'])].append(row)
        return result

    for frame,rows in directed.items():
        replies = groups(addresses[frame])
        for label,witnesses in groups(rows).items():
            locations = {(row['source']['block'],row['source']['start']) for row in (*witnesses,*replies[label])}
            if len(locations)>1:
                exact[frame].extend(witnesses)

    for frame,printed in frames.items():
        if not report_counts[frame] or not narration[frame]:
            continue
        if printed:
            chosen[frame] = [printed]
        elif len(identified := groups(exact[frame]))==1:
            chosen[frame] = next(iter(identified.values()))

    if not any(frames.values()):
        # A book-wide name requires repeated address in at least two printed
        # sections and a clear lead. Conflicting explicit names block carryover.
        by_name = defaultdict(dict)
        for frame,observed in addresses.items():
            if narration[frame]>=3 and report_counts[frame]:
                for label,rows in groups(observed).items():
                    by_name[label][frame] = rows
        ranked = sorted(by_name,key=lambda label:(-sum(map(len,by_name[label].values())),label))
        if ranked:
            label = ranked[0]
            support = by_name[label]
            total = sum(map(len,support.values()))
            runner = sum(map(len,by_name[ranked[1]].values())) if len(ranked)>1 else 0
            facts = {normalize_name(row['label']) for rows in exact.values() for row in rows}
            if len(facts)==1:
                fact = next(iter(facts))
                known = [row for rows in exact.values() for row in rows if normalize_name(row['label'])==fact]
                if any(row['kind'] in ('narrator_self_name','spoken_self_name','narrator_answers_name_call',
                                       'narrator_answers_name_question') for row in known):
                    aliases = {fact,*(normalize_name(a['label']) for row in known for a in row.get('aliases',[]))}
                    titled = {form for form in by_name if form.split()[0] in TITLES and
                              form.partition(' ')[2] in aliases}
                    if len(titled)==1:
                        aliases.update(titled)
                    matching_frames = {frame for form in aliases for frame in by_name.get(form,{})}
                    if len(matching_frames)>=2:
                        anchors = [*known,*(rows[0] for form in sorted(aliases)
                                            for rows in by_name.get(form,{}).values())]
                        for frame in frames:
                            if report_counts[frame] and narration[frame]:
                                chosen[frame] = anchors
                        return chosen
            if len(support)>=2 and total>=4 and total>2*runner and not facts-{label}:
                anchors = [rows[0] for rows in support.values()]
                for frame in frames:
                    if report_counts[frame] and narration[frame]:
                        chosen.setdefault(frame,anchors)
    return chosen
