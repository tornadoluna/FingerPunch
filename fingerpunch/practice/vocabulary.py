from __future__ import annotations

from enum import Enum, auto
from typing import NamedTuple


class Tag(Enum):
    PERSON = auto()
    RELATION = auto()
    ANIMAL = auto()
    VEHICLE = auto()
    OBJECT = auto()
    OPENABLE = auto()
    FURNITURE = auto()
    MACHINE = auto()
    FOOD = auto()
    BAKED = auto()
    TEXT = auto()
    WRITTEN = auto()
    PRINTED = auto()
    PLACE = auto()
    ROOM = auto()
    STOP = auto()


class Noun(NamedTuple):
    singular: str
    plural: str
    tags: frozenset[Tag]
    motion: tuple[str, ...] = ()
    location: tuple[str, ...] = ()


class Verb(NamedTuple):
    base: str
    third: str
    past: str
    subjects: frozenset[Tag]
    objects: frozenset[Tag] = frozenset()
    alone: bool = False
    moves: bool = False
    located: bool = False
    adverbs: tuple[str, ...] = ()


class Modifier(NamedTuple):
    word: str
    tags: frozenset[Tag]


def _ends_like_sibilant(word: str) -> bool:
    return word.endswith(("s", "sh", "ch", "x", "z"))


def _consonant_y(word: str) -> bool:
    return word.endswith("y") and word[-2] not in "aeiou"


def plural(singular: str) -> str:
    if _ends_like_sibilant(singular):
        return singular + "es"
    if _consonant_y(singular):
        return singular[:-1] + "ies"
    return singular + "s"


def third_person(base: str) -> str:
    if _ends_like_sibilant(base) or base.endswith("o"):
        return base + "es"
    if _consonant_y(base):
        return base[:-1] + "ies"
    return base + "s"


def regular_past(base: str) -> str:
    if base.endswith("e"):
        return base + "d"
    if _consonant_y(base):
        return base[:-1] + "ied"
    return base + "ed"


def _nouns(tags: set[Tag], *words: str) -> list[Noun]:
    nouns = []
    for word in words:
        singular, _, irregular = word.partition("/")
        nouns.append(Noun(singular, irregular or plural(singular), frozenset(tags)))
    return nouns


def _place(
    word: str,
    motion: tuple[str, ...],
    location: tuple[str, ...],
    *,
    room: bool = False,
    stop: bool = False,
) -> Noun:
    tags = {Tag.PLACE} | ({Tag.ROOM} if room else set()) | ({Tag.STOP} if stop else set())
    return Noun(word, plural(word), frozenset(tags), ("to", "toward", *motion), location)


def _verb(
    base: str,
    subjects: set[Tag],
    objects: set[Tag] | None = None,
    *,
    past: str | None = None,
    alone: bool = False,
    moves: bool = False,
    located: bool = False,
    adverbs: str = "",
) -> Verb:
    return Verb(
        base,
        third_person(base),
        past or regular_past(base),
        frozenset(subjects),
        frozenset(objects or ()),
        alone,
        moves,
        located,
        tuple(adverbs.split()),
    )


def _modifiers(groups: list[tuple[set[Tag], str]]) -> tuple[Modifier, ...]:
    merged: dict[str, set[Tag]] = {}
    for tags, words in groups:
        for word in words.split():
            merged.setdefault(word, set()).update(tags)
    return tuple(Modifier(word, frozenset(tags)) for word, tags in merged.items())


PERSON = {Tag.PERSON}
LIVING = {Tag.PERSON, Tag.ANIMAL}
TRAVELLING = {Tag.PERSON, Tag.VEHICLE}
MOVING = {Tag.PERSON, Tag.ANIMAL, Tag.VEHICLE}

INDOORS = (("into",), ("in", "near", "outside", "behind"))
ROOMS = (("into",), ("in",))

NOUNS: tuple[Noun, ...] = (
    *_nouns(
        {Tag.PERSON},
        "farmer", "baker", "doctor", "driver", "student", "artist", "pilot", "nurse",
        "child/children", "woman/women", "man/men", "girl", "boy", "stranger", "guard", "cook",
        "writer", "singer", "painter", "sailor", "captain", "visitor", "librarian", "mechanic",
        "gardener", "fisherman/fishermen", "musician", "carpenter", "waiter",
    ),
    *_nouns(
        {Tag.PERSON, Tag.RELATION},
        "friend", "neighbor", "teacher", "grandmother", "grandfather", "uncle", "aunt", "cousin",
        "sister", "brother",
    ),
    *_nouns(
        {Tag.ANIMAL},
        "dog", "cat", "horse", "fox", "rabbit", "goat", "sheep/sheep", "cow", "duck", "owl",
        "mouse/mice", "bear", "deer/deer", "squirrel", "crow", "puppy", "kitten", "pony", "donkey",
        "hen",
    ),
    *_nouns(
        {Tag.VEHICLE},
        "bus", "train", "truck", "van", "taxi", "tram", "tractor",
    ),
    *_nouns({Tag.OBJECT, Tag.OPENABLE}, "box", "basket", "bag", "jar", "bottle", "umbrella", "suitcase"),
    *_nouns({Tag.FURNITURE}, "chair", "stool", "ladder", "bench", "crate", "shelf/shelves"),
    *_nouns({Tag.OBJECT, Tag.MACHINE}, "lamp", "clock", "radio", "camera", "kettle", "fan", "bicycle"),
    *_nouns(
        {Tag.OBJECT},
        "key", "bucket", "blanket", "coat", "hat", "bell", "rope", "mirror", "wallet", "shovel",
        "candle", "plate", "cup", "scarf/scarves", "glove", "hammer", "brush", "pencil",
    ),
    *_nouns({Tag.OPENABLE, Tag.FURNITURE}, "door", "window", "gate", "drawer"),
    *_nouns(
        {Tag.FOOD},
        "apple", "sandwich", "orange", "carrot", "tomato/tomatoes", "potato/potatoes", "peach",
        "lemon", "onion", "pear", "plum", "melon", "egg",
    ),
    *_nouns({Tag.FOOD, Tag.BAKED}, "pie", "loaf/loaves", "cake", "cookie", "muffin", "pancake", "biscuit"),
    *_nouns({Tag.TEXT, Tag.WRITTEN}, "letter", "note", "poem", "report", "list", "story/stories", "recipe"),
    *_nouns({Tag.TEXT, Tag.WRITTEN, Tag.PRINTED}, "postcard", "book"),
    *_nouns({Tag.TEXT, Tag.PRINTED}, "map", "newspaper", "magazine", "ticket", "menu"),
    _place("kitchen", *ROOMS, room=True),
    _place("attic", ("up to",), ("in",), room=True),
    _place("cellar", ("down to",), ("in",), room=True),
    _place("hallway", ("into", "along"), ("in",), room=True),
    _place("classroom", *ROOMS, room=True),
    _place("office", *INDOORS, room=True),
    _place("bakery", *INDOORS, room=True),
    _place("cafe", *INDOORS, room=True),
    _place("library", *INDOORS, room=True),
    _place("museum", *INDOORS, stop=True),
    _place("school", *INDOORS, stop=True),
    _place("hospital", *INDOORS, stop=True),
    _place("station", ("into",), ("at", "near", "outside", "behind"), stop=True),
    _place("market", ("into", "through"), ("at", "near", "behind"), stop=True),
    _place("garden", ("into", "through", "across"), ("in", "near")),
    _place("park", ("into", "through", "across"), ("in", "near")),
    _place("field", ("into", "across"), ("in", "near")),
    _place("forest", ("into", "through"), ("in", "near")),
    _place("square", ("into", "across"), ("in", "near"), stop=True),
    _place("village", ("into", "through"), ("in", "near"), stop=True),
    _place("farm", (), ("on", "near"), stop=True),
    _place("beach", ("along", "across"), ("on", "near")),
    _place("harbor", ("along",), ("at", "near"), stop=True),
    _place("river", ("across", "along"), ("near", "beside")),
    _place("bridge", ("across", "over"), ("on", "near", "under"), stop=True),
    _place("road", ("across", "along"), ("on", "near", "beside"), stop=True),
    _place("lake", ("around",), ("near", "beside")),
    _place("hill", ("up", "over", "down"), ("on", "near"), stop=True),
)

VERBS: tuple[Verb, ...] = (
    _verb("carry", PERSON, {Tag.OBJECT, Tag.FURNITURE, Tag.FOOD}, moves=True, adverbs="carefully slowly"),
    _verb("bring", PERSON, {Tag.OBJECT, Tag.FOOD, Tag.TEXT}, past="brought", moves=True, adverbs="quickly"),
    _verb("find", LIVING, {Tag.OBJECT, Tag.TEXT, Tag.FOOD}, past="found", located=True, adverbs="quickly"),
    _verb("drop", PERSON, {Tag.OBJECT, Tag.FOOD}, past="dropped", located=True, adverbs="suddenly"),
    _verb("lose", PERSON, {Tag.OBJECT, Tag.TEXT}, past="lost", located=True),
    _verb("hide", LIVING, {Tag.OBJECT, Tag.FOOD, Tag.TEXT}, past="hid", alone=True, located=True, adverbs="quickly carefully"),
    _verb("lift", PERSON, {Tag.OBJECT, Tag.FURNITURE}, adverbs="carefully slowly"),
    _verb("pack", PERSON, {Tag.OBJECT, Tag.FOOD}, adverbs="carefully quickly"),
    _verb("buy", PERSON, {Tag.OBJECT, Tag.FOOD, Tag.PRINTED}, past="bought", located=True),
    _verb("sell", PERSON, {Tag.OBJECT, Tag.FOOD, Tag.PRINTED}, past="sold", located=True),
    _verb("borrow", PERSON, {Tag.OBJECT, Tag.PRINTED}),
    _verb("open", PERSON, {Tag.OPENABLE}, adverbs="slowly quietly carefully"),
    _verb("close", PERSON, {Tag.OPENABLE}, adverbs="slowly quietly carefully"),
    _verb("paint", PERSON, {Tag.FURNITURE, Tag.ROOM}, adverbs="carefully slowly"),
    _verb("fix", PERSON, {Tag.FURNITURE, Tag.MACHINE, Tag.VEHICLE}, adverbs="carefully quickly"),
    _verb("clean", PERSON, {Tag.OBJECT, Tag.ROOM, Tag.VEHICLE}, adverbs="carefully quickly"),
    _verb("wash", PERSON, {Tag.FOOD, Tag.VEHICLE, Tag.ANIMAL}, adverbs="carefully"),
    _verb("read", PERSON, {Tag.TEXT}, past="read", alone=True, located=True, adverbs="quietly slowly carefully"),
    _verb("write", PERSON, {Tag.WRITTEN}, past="wrote", located=True, adverbs="carefully slowly quickly"),
    _verb("share", PERSON, {Tag.FOOD, Tag.TEXT}, adverbs="happily"),
    _verb("eat", LIVING, {Tag.FOOD}, past="ate", alone=True, located=True, adverbs="slowly quickly hungrily"),
    _verb("cook", PERSON, {Tag.FOOD}, alone=True, located=True, adverbs="carefully"),
    _verb("bake", PERSON, {Tag.BAKED}, alone=True, located=True),
    _verb("watch", LIVING, {Tag.PERSON, Tag.ANIMAL, Tag.VEHICLE}, located=True, adverbs="carefully nervously quietly"),
    _verb("follow", LIVING, {Tag.PERSON, Tag.ANIMAL, Tag.VEHICLE}, moves=True, adverbs="quietly slowly closely"),
    _verb("chase", LIVING, {Tag.PERSON, Tag.ANIMAL, Tag.VEHICLE}, moves=True, adverbs="eagerly"),
    _verb("catch", LIVING, {Tag.ANIMAL, Tag.VEHICLE}, past="caught", adverbs="quickly"),
    _verb("feed", PERSON, {Tag.ANIMAL}, past="fed", adverbs="gently"),
    _verb("call", PERSON, {Tag.PERSON, Tag.ANIMAL}, adverbs="loudly softly"),
    _verb("help", PERSON, {Tag.PERSON}, adverbs="patiently"),
    _verb("thank", PERSON, {Tag.PERSON}, adverbs="politely warmly"),
    _verb("meet", PERSON, {Tag.PERSON}, past="met", located=True),
    _verb("visit", PERSON, {Tag.PERSON, Tag.PLACE}),
    _verb("leave", MOVING, {Tag.PLACE}, past="left", alone=True, adverbs="quickly quietly early"),
    _verb("reach", TRAVELLING, {Tag.PLACE}),
    _verb("drive", PERSON, {Tag.VEHICLE}, past="drove", moves=True, adverbs="slowly carefully"),
    _verb("walk", LIVING, alone=True, moves=True, adverbs="slowly quickly"),
    _verb("run", LIVING, past="ran", alone=True, moves=True, adverbs="quickly"),
    _verb("hurry", PERSON, moves=True),
    _verb("wander", LIVING, alone=True, moves=True, adverbs="slowly"),
    _verb("go", MOVING, past="went", moves=True),
    _verb("return", MOVING, alone=True, moves=True, adverbs="quickly early late"),
    _verb("arrive", TRAVELLING, alone=True, located=True, adverbs="early late"),
    _verb("stop", MOVING, past="stopped", alone=True, located=True, adverbs="suddenly"),
    _verb("wait", MOVING, alone=True, located=True, adverbs="patiently quietly calmly"),
    _verb("sleep", LIVING, past="slept", alone=True, located=True, adverbs="soundly peacefully"),
    _verb("rest", LIVING, alone=True, located=True, adverbs="quietly"),
    _verb("sit", LIVING, past="sat", alone=True, located=True, adverbs="quietly"),
    _verb("laugh", PERSON, alone=True, adverbs="softly loudly nervously"),
    _verb("smile", PERSON, alone=True, adverbs="warmly"),
    _verb("sing", PERSON, past="sang", alone=True, located=True, adverbs="softly loudly happily"),
    _verb("shout", PERSON, alone=True, adverbs="loudly angrily"),
    _verb("wave", PERSON, alone=True, adverbs="happily"),
    _verb("nod", PERSON, past="nodded", alone=True, adverbs="slowly politely"),
    _verb("whisper", PERSON, alone=True, adverbs="softly"),
    _verb("listen", PERSON, alone=True, adverbs="carefully patiently"),
    _verb("sigh", PERSON, alone=True, adverbs="softly"),
)

ADJECTIVES: tuple[Modifier, ...] = _modifiers([
    (PERSON, "tired young old careful cheerful patient nervous busy friendly clever polite"),
    ({Tag.ANIMAL}, "small old young sleepy hungry lazy wild brown black white gray"),
    (LIVING, "quiet curious brave"),
    (
        {Tag.OBJECT, Tag.FURNITURE, Tag.MACHINE},
        "old small heavy broken wooden red blue green yellow shiny new dusty tiny large",
    ),
    ({Tag.FOOD}, "fresh warm sweet ripe small large red green yellow"),
    ({Tag.TEXT}, "short long old strange folded torn secret new"),
    ({Tag.PLACE}, "quiet busy empty crowded old small large cold sunny narrow"),
    ({Tag.VEHICLE}, "old red blue small large crowded empty noisy late new"),
])


NAMES: tuple[str, ...] = (
    "Maya", "Omar", "Elena", "Theo", "Priya", "Jonas", "Lena", "Marcus", "Ada", "Felix",
    "Nora", "Samir", "Iris", "Hugo", "Rosa", "Kenji", "Clara", "Diego", "Wren", "Tomas",
    "Zara", "Leo", "Amara", "Ivan",
)

IMPERATIVES: tuple[str, ...] = ("Listen", "Wait", "Look", "Hurry", "Breathe", "Relax", "Stop")

PAST_OPENERS: tuple[str, ...] = (
    "yesterday", "last night", "last summer", "that morning", "later that day", "after lunch",
    "before dawn", "on Monday", "two days later", "in the end", "earlier", "without a word",
    "by evening", "the next day",
)

PRESENT_OPENERS: tuple[str, ...] = (
    "every morning", "on weekends", "most days", "each spring", "sometimes", "usually",
    "after school", "every Friday", "now and then",
)

SHARED_OPENERS: tuple[str, ...] = (
    "in the morning", "at night", "after dinner", "at first", "suddenly", "for a while",
)
