import random
import re

import pytest

from fingerpunch.fingers.finger_map import expected_fingers
from fingerpunch.practice import text_generator
from fingerpunch.practice.text_generator import (
    IMPERATIVES,
    LINKS,
    MODALS,
    NAMES,
    OBJECT_PRONOUNS,
    OPENERS,
    PERSON_TAGS,
    PLACES,
    STRANGER_SINGULAR_DETERMINERS,
    TRAILING_JOINS,
    Subject,
    Tense,
    TextWriter,
    article,
    conjugate,
    finish,
    generate_mixed_text,
    negation,
    respace,
    word_count,
)
from fingerpunch.practice.vocabulary import NOUNS, VERBS, Tag

RUNS = 300
VERB = {verb.base: verb for verb in VERBS}
NOUN = {noun.singular: noun for noun in NOUNS}
HE = Subject("he", True, PERSON_TAGS)
WE = Subject("we", False, PERSON_TAGS)
I = Subject("I", False, PERSON_TAGS)
BUS = Subject("the bus", True, frozenset({Tag.VEHICLE}))
DETERMINER_STARTS = {"The", "A", "An", "This", "That", "These", "Those"}


def forms(tags):
    return {form for noun in NOUNS if noun.tags & tags for form in (noun.singular, noun.plural)}


def writer(seed=0, tense=Tense.PAST):
    return TextWriter(random.Random(seed), tense)


def sentences(text):
    return re.split(r"(?<=\.) ", text)


@pytest.mark.parametrize("length", [1, 2, 3, 4, 5, 7, 10, 50, 500])
def test_text_has_exactly_the_requested_words(length):
    for seed in range(40):
        assert word_count(generate_mixed_text(length, random.Random(seed))) == length


def test_default_generator_uses_fifty_words_and_fresh_randomness():
    assert word_count(generate_mixed_text()) == 50
    assert word_count(generate_mixed_text(12)) == 12


def test_same_seed_gives_same_text():
    assert generate_mixed_text(80, random.Random(7)) == generate_mixed_text(80, random.Random(7))
    assert generate_mixed_text(80, random.Random(7)) != generate_mixed_text(80, random.Random(8))


def test_every_character_has_a_finger_in_the_guide():
    for seed in range(100):
        text = generate_mixed_text(60, random.Random(seed))
        assert all(expected_fingers(character) for character in text if character != " ")


def test_sentences_start_with_a_capital_and_end_with_a_full_stop():
    for seed in range(100):
        for sentence in sentences(generate_mixed_text(60, random.Random(seed))):
            assert sentence[0].isupper()
            assert sentence.endswith(".")
            assert sentence.count(".") == 1


def test_articles_match_the_next_word():
    for seed in range(200):
        text = generate_mixed_text(60, random.Random(seed))
        assert not re.search(r"\b[Aa] [aeiou]", text)
        assert not re.search(r"\b[Aa]n [^aeiou]", text)


def test_sentence_openings_are_varied():
    texts = [generate_mixed_text(50, random.Random(seed)) for seed in range(200)]
    all_sentences = [sentence for text in texts for sentence in sentences(text)]
    starts = [sentence.split()[0] for sentence in all_sentences]
    openings = {" ".join(sentence.split()[:2]) for sentence in all_sentences}
    assert sum(start in DETERMINER_STARTS for start in starts) / len(starts) < 0.45
    assert len(openings) / len(all_sentences) > 0.4
    assert len(set(all_sentences)) / len(all_sentences) > 0.9


def test_sentence_lengths_and_commas_are_mixed():
    chooser = writer(1)
    batch = [chooser.sentence(40) for _ in range(2000)]
    assert sum(word_count(sentence) <= 3 for sentence in batch) / len(batch) > 0.1
    assert 0.4 < sum("," in sentence for sentence in batch) / len(batch) < 0.6


def test_every_sentence_shape_appears():
    text = " ".join(generate_mixed_text(50, random.Random(seed)) for seed in range(100))
    assert any(f", {link} " in text for link in LINKS)
    assert any(f" {join} " in text for join in TRAILING_JOINS)
    assert re.search(r"\. (When|Because|Although|While|Once|As soon as) [^,]+, ", text)
    assert any(f". {opener.capitalize()}, " in text for opener in OPENERS[Tense.PAST])
    assert any(f". {opener.capitalize()}, " in text for opener in OPENERS[Tense.PRESENT])
    assert any(f". {name} {verb.past}." in text for name in NAMES for verb in VERBS)
    assert "'s " in text
    assert "n't " in text


def test_article():
    assert article("apple") == "an"
    assert article("old") == "an"
    assert article("umbrella") == "an"
    assert article("box") == "a"


def test_conjugate():
    eat = VERB["eat"]
    assert conjugate(eat, True, Tense.PAST) == "ate"
    assert conjugate(eat, False, Tense.PAST) == "ate"
    assert conjugate(eat, True, Tense.PRESENT) == "eats"
    assert conjugate(eat, False, Tense.PRESENT) == "eat"


def test_negation():
    assert negation(True, Tense.PAST) == ("did not", "didn't")
    assert negation(False, Tense.PAST) == ("did not", "didn't")
    assert negation(True, Tense.PRESENT) == ("does not", "doesn't")
    assert negation(False, Tense.PRESENT) == ("do not", "don't")


def test_finish():
    assert finish("as soon as she laughs, we smile") == "As soon as she laughs, we smile."


def test_writer_picks_a_tense_when_none_is_given():
    tenses = {TextWriter(random.Random(seed)).tense for seed in range(50)}
    assert tenses == {Tense.PAST, Tense.PRESENT}


def test_pick_avoids_recent_words():
    chooser = writer()
    chooser.recent.extend(["dog", "cat"])
    assert chooser.pick(["dog", "cat", "owl"], str) == "owl"
    assert list(chooser.recent) == ["dog", "cat", "owl"]


def test_pick_falls_back_when_everything_is_recent():
    chooser = writer()
    chooser.recent.extend(["dog", "cat"])
    assert chooser.pick(["dog", "cat"], str) in {"dog", "cat"}


@pytest.mark.parametrize(
    ("subject", "tense", "expected"),
    [(HE, Tense.PRESENT, "eats"), (WE, Tense.PRESENT, "eat"), (HE, Tense.PAST, "ate")],
)
def test_subordinate_clauses_use_the_plain_verb(subject, tense, expected):
    chooser = writer(tense=tense)
    for _ in range(RUNS):
        assert chooser.predicate(VERB["eat"], subject, main=False).split()[0] == expected


def test_main_clauses_sometimes_add_negation_or_a_modal():
    chooser = writer(tense=Tense.PAST)
    first_words = {chooser.predicate(VERB["eat"], HE).split()[0] for _ in range(RUNS)}
    assert first_words == {"ate", "did", "didn't", *MODALS[Tense.PAST]}


def test_present_negation_agrees_with_the_subject():
    chooser = writer(tense=Tense.PRESENT)
    he_words = {chooser.predicate(VERB["eat"], HE).split()[0] for _ in range(RUNS)}
    we_words = {chooser.predicate(VERB["eat"], WE).split()[0] for _ in range(RUNS)}
    assert {"does", "doesn't"} <= he_words
    assert not {"do", "don't", "eat"} & he_words
    assert {"do", "don't"} <= we_words
    assert not {"does", "doesn't", "eats"} & we_words


def test_adverbs_follow_only_plain_verbs():
    chooser = writer()
    seen = set()
    for _ in range(RUNS):
        words = chooser.predicate(VERB["laugh"], HE).split()
        if words[-1] in VERB["laugh"].adverbs:
            seen.add(words[-1])
            assert words[0] == "laughed"
    assert seen


def test_objects_fit_the_verb():
    chooser = writer()
    food = forms({Tag.FOOD})
    for _ in range(RUNS):
        assert chooser.object_phrase(VERB["eat"], HE).split()[-1] in food


def test_people_objects_never_repeat_the_subject():
    chooser = writer()
    people = forms({Tag.PERSON}) | set(NAMES) | set(OBJECT_PRONOUNS.values())
    objects = [chooser.object_phrase(VERB["help"], I) for _ in range(RUNS)]
    assert all(phrase.split()[-1] in people for phrase in objects)
    assert "me" not in objects
    assert {"him", "her", "us", "them"} & set(objects)
    assert set(NAMES) & set(objects)


def test_named_subject_does_not_help_itself():
    chooser = writer()
    maya = Subject("Maya", True, PERSON_TAGS)
    assert all(chooser.object_phrase(VERB["help"], maya) != "Maya" for _ in range(RUNS))


def test_vehicles_only_go_where_vehicles_stop():
    chooser = writer()
    stops = {place.singular for place in PLACES if Tag.STOP in place.tags}
    for _ in range(RUNS):
        assert chooser.place_phrase(VERB["stop"], BUS).split()[-1] in stops
        assert chooser.object_phrase(VERB["leave"], BUS).split()[-1] in stops


def test_vehicle_objects_skip_unreachable_places():
    chooser = writer()
    taxi = Subject("the taxi", True, frozenset({Tag.VEHICLE}))
    visit = VERB["visit"]._replace(subjects=frozenset({Tag.VEHICLE}))
    unreachable = {place.singular for place in PLACES if Tag.STOP not in place.tags}
    assert all(chooser.object_phrase(visit, taxi).split()[-1] not in unreachable for _ in range(RUNS))


@pytest.mark.parametrize(("verb", "field"), [("walk", "motion"), ("wait", "location")])
def test_place_prepositions_match_the_verb(verb, field):
    chooser = writer()
    for _ in range(RUNS):
        preposition, _, rest = chooser.place_phrase(VERB[verb], HE).partition(" the ")
        assert preposition in getattr(NOUN[rest.split()[-1]], field)


def test_verbs_without_objects_get_a_place():
    chooser = writer()
    for _ in range(RUNS):
        assert " the " in chooser.predicate(VERB["go"], HE, main=False)


def test_a_place_opener_suppresses_the_optional_place():
    chooser = writer()
    names = {place.singular for place in PLACES}
    for _ in range(RUNS):
        assert not names & set(chooser.clause(VERB["wait"], placed=True).split())
    assert any(names & set(chooser.clause(VERB["wait"]).split()) for _ in range(RUNS))


def test_strangers_never_take_possessives():
    chooser = writer()
    for _ in range(RUNS):
        assert chooser.noun_phrase(NOUN["farmer"], False).split()[0] in {*STRANGER_SINGULAR_DETERMINERS, "an"}


def test_relations_and_things_can_be_owned():
    chooser = writer()
    aunts = {chooser.noun_phrase(NOUN["aunt"], False).split()[0] for _ in range(RUNS)}
    keys = {chooser.noun_phrase(NOUN["key"], False) for _ in range(RUNS)}
    assert {"his", "her", "my"} & aunts
    assert any(word.endswith("'s") for word in aunts)
    assert any("'s " in phrase for phrase in keys)


def test_possessors_are_people_other_than_the_owned(monkeypatch):
    monkeypatch.setattr(text_generator, "NOUNS", (NOUN["uncle"], NOUN["aunt"], NOUN["key"]))
    monkeypatch.setattr(text_generator, "POSSESSIVE_SHARE", 1.0)
    chooser = writer()
    phrases = [chooser.noun_phrase(NOUN["uncle"], False) for _ in range(RUNS)]
    owners = {re.match(r"(the \w+|\w+)'s ", phrase).group(1) for phrase in phrases}
    assert "the aunt" in owners
    assert set(NAMES) & owners
    assert owners <= set(NAMES) | {"the aunt"}


def test_places_take_the_given_determiner():
    chooser = writer()
    for _ in range(RUNS):
        assert chooser.noun_phrase(NOUN["market"], False, ("the",)).startswith("the ")


def test_plural_phrases_use_plural_nouns():
    chooser = writer()
    for _ in range(RUNS):
        assert chooser.noun_phrase(NOUN["child"], True).endswith("children")


@pytest.mark.parametrize("words", [1, 2, 3])
def test_short_sentences_have_exactly_the_words_asked_for(words):
    chooser = writer(tense=Tense.PRESENT)
    for _ in range(RUNS):
        sentence = chooser.sentence(words)
        assert word_count(sentence) == words
        assert sentence.endswith(".")


def test_one_word_sentences_are_imperatives():
    chooser = writer()
    assert {chooser.sentence(1)[:-1] for _ in range(RUNS)} <= set(IMPERATIVES)


def test_two_word_sentences_agree():
    chooser = writer(tense=Tense.PRESENT)
    for _ in range(RUNS):
        subject, verb = chooser.sentence(2)[:-1].split()
        third = subject in NAMES or subject in {"He", "She"}
        assert any(verb == (option.third if third else option.base) for option in VERBS)


def test_sentences_never_leave_a_single_word():
    for limit in range(4, 15):
        chooser = writer(limit)
        for _ in range(50):
            words = word_count(chooser.sentence(limit))
            assert words <= limit
            assert words != limit - 1


def test_falls_back_to_a_short_sentence(monkeypatch):
    monkeypatch.setattr(text_generator.TextWriter, "_sentence", lambda self: "one two three four five six.")
    assert word_count(writer().sentence(5)) == 3


def test_double_spacing_widens_every_sentence_gap():
    assert respace("One two. Three four. Five.", 2) == "One two.  Three four.  Five."


def test_single_spacing_narrows_double_gaps():
    assert respace("One two.  Three four.  Five.", 1) == "One two. Three four. Five."


def test_respacing_keeps_the_words_and_their_order():
    text = generate_mixed_text(200, random.Random(5))
    spaced = respace(text, 2)
    assert spaced.split() == text.split()
    assert respace(spaced, 1) == text


def test_respacing_leaves_spaces_inside_sentences_alone():
    assert respace("Dogs run fast. Cats sleep.", 2) == "Dogs run fast.  Cats sleep."


def test_respacing_adds_no_trailing_space():
    assert respace("Go.", 2) == "Go."
