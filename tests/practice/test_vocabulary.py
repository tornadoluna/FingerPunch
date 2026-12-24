import pytest

from fingerpunch.practice.vocabulary import (
    ADJECTIVES,
    NOUNS,
    VERBS,
    Tag,
    plural,
    regular_past,
    third_person,
)


@pytest.mark.parametrize(
    ("word", "expected"),
    [("box", "boxes"), ("bus", "buses"), ("peach", "peaches"), ("brush", "brushes"),
     ("pony", "ponies"), ("key", "keys"), ("dog", "dogs"), ("radio", "radios")],
)
def test_plural(word, expected):
    assert plural(word) == expected


@pytest.mark.parametrize(
    ("word", "expected"),
    [("carry", "carries"), ("watch", "watches"), ("wash", "washes"), ("fix", "fixes"),
     ("go", "goes"), ("play", "plays"), ("eat", "eats")],
)
def test_third_person(word, expected):
    assert third_person(word) == expected


@pytest.mark.parametrize(
    ("word", "expected"),
    [("bake", "baked"), ("carry", "carried"), ("play", "played"), ("walk", "walked")],
)
def test_regular_past(word, expected):
    assert regular_past(word) == expected


def test_irregular_forms_are_kept():
    nouns = {noun.singular: noun.plural for noun in NOUNS}
    verbs = {verb.base: verb for verb in VERBS}
    assert nouns["child"] == "children"
    assert nouns["sheep"] == "sheep"
    assert nouns["tomato"] == "tomatoes"
    assert verbs["eat"].past == "ate"
    assert verbs["eat"].third == "eats"
    assert verbs["nod"].past == "nodded"


def test_every_place_has_prepositions():
    places = [noun for noun in NOUNS if Tag.PLACE in noun.tags]
    assert places
    for place in places:
        assert place.motion[:2] == ("to", "toward")
        assert place.location


def test_only_places_have_prepositions():
    for noun in NOUNS:
        if Tag.PLACE not in noun.tags:
            assert noun.motion == ()
            assert noun.location == ()


def test_vehicles_can_reach_some_places():
    assert any(Tag.STOP in noun.tags for noun in NOUNS)
    assert all(Tag.PLACE in noun.tags for noun in NOUNS if Tag.STOP in noun.tags)


def test_every_verb_can_be_completed():
    for verb in VERBS:
        if not verb.objects and not verb.alone:
            assert verb.moves or verb.located, verb.base


def test_every_verb_has_subjects_and_objects_in_the_vocabulary():
    for verb in VERBS:
        assert any(noun.tags & verb.subjects for noun in NOUNS), verb.base
        if verb.objects:
            assert any(noun.tags & verb.objects for noun in NOUNS), verb.base


def test_adjectives_are_merged_across_groups():
    words = [adjective.word for adjective in ADJECTIVES]
    assert len(words) == len(set(words))
    quiet = next(adjective for adjective in ADJECTIVES if adjective.word == "quiet")
    assert {Tag.PERSON, Tag.ANIMAL, Tag.PLACE} <= quiet.tags


def test_no_word_needs_an_irregular_article():
    words = [noun.singular for noun in NOUNS] + [adjective.word for adjective in ADJECTIVES]
    for word in words:
        assert not word.startswith(("hour", "honest", "uni", "use", "one", "eu")), word


def test_vocabulary_uses_only_letters():
    words = [noun.singular for noun in NOUNS] + [noun.plural for noun in NOUNS]
    words += [verb.base for verb in VERBS] + [verb.third for verb in VERBS] + [verb.past for verb in VERBS]
    for word in words:
        assert word.isalpha() and word.islower(), word
