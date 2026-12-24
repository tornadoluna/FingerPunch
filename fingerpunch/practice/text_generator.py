from __future__ import annotations

import random
import re
from collections import deque
from collections.abc import Callable, Sequence
from enum import Enum
from typing import NamedTuple, TypeVar

from fingerpunch.practice.vocabulary import (
    ADJECTIVES,
    IMPERATIVES,
    NAMES,
    NOUNS,
    PAST_OPENERS,
    PRESENT_OPENERS,
    SHARED_OPENERS,
    VERBS,
    Modifier,
    Noun,
    Tag,
    Verb,
)

T = TypeVar("T")

ATTEMPTS = 60
RECENT_WORDS = 30
PAST_SHARE = 0.7
NEGATION_SHARE = 0.1
MODAL_SHARE = 0.1
OBJECT_WITH_OPTIONAL_SHARE = 0.6
PLACE_SHARE = 0.35
ADVERB_SHARE = 0.2
ADJECTIVE_SHARE = 0.3
PLURAL_SHARE = 0.3
POSSESSIVE_SHARE = 0.1
NAME_SHARE = 0.2
PRONOUN_SHARE = 0.2
PLACE_OPENER_SHARE = 0.25


class Tense(Enum):
    PAST = "past"
    PRESENT = "present"


class Subject(NamedTuple):
    words: str
    third_singular: bool
    tags: frozenset[Tag]


class Form(Enum):
    SIMPLE = "simple"
    OPENER = "opener"
    LINKED = "linked"
    TRAILING = "trailing"
    LEADING = "leading"
    SHORT = "short"


FORM_WEIGHTS: dict[Form, int] = {
    Form.SIMPLE: 28,
    Form.OPENER: 18,
    Form.LINKED: 16,
    Form.TRAILING: 12,
    Form.LEADING: 14,
    Form.SHORT: 12,
}

PERSON_TAGS = frozenset({Tag.PERSON})
PRONOUNS: tuple[Subject, ...] = tuple(
    Subject(word, third, PERSON_TAGS)
    for word, third in (("I", False), ("you", False), ("we", False), ("they", False), ("he", True), ("she", True))
)
OBJECT_PRONOUNS: dict[str, str] = {"I": "me", "you": "you", "we": "us", "they": "them", "he": "him", "she": "her"}
SINGULAR_DETERMINERS: tuple[str, ...] = (
    "the", "the", "the", "the", "the", "a", "a", "a", "this", "that", "his", "her", "their", "our", "my", "your",
)
PLURAL_DETERMINERS: tuple[str, ...] = (
    "the", "the", "some", "two", "three", "several", "a few", "many", "these", "those", "their", "our",
)
STRANGER_SINGULAR_DETERMINERS: tuple[str, ...] = ("the", "the", "the", "a", "a", "that")
STRANGER_PLURAL_DETERMINERS: tuple[str, ...] = ("the", "the", "some", "two", "three", "several", "a few", "many")
MODALS: dict[Tense, tuple[str, ...]] = {
    Tense.PAST: ("could", "would", "might"),
    Tense.PRESENT: ("can", "will", "might", "should", "must"),
}
OPENERS: dict[Tense, tuple[str, ...]] = {
    Tense.PAST: PAST_OPENERS + SHARED_OPENERS,
    Tense.PRESENT: PRESENT_OPENERS + SHARED_OPENERS,
}
LINKS: tuple[str, ...] = ("and", "but", "so")
TRAILING_JOINS: tuple[str, ...] = ("because", "while", "before", "after", "until", "when")
LEADING_JOINS: tuple[str, ...] = ("when", "after", "before", "because", "although", "while", "once", "as soon as")

PLACES: tuple[Noun, ...] = tuple(noun for noun in NOUNS if Tag.PLACE in noun.tags)
ALONE_VERBS: tuple[Verb, ...] = tuple(verb for verb in VERBS if verb.alone)


def article(word: str) -> str:
    return "an" if word[0] in "aeiou" else "a"


def conjugate(verb: Verb, third_singular: bool, tense: Tense) -> str:
    if tense is Tense.PAST:
        return verb.past
    return verb.third if third_singular else verb.base


def negation(third_singular: bool, tense: Tense) -> tuple[str, str]:
    if tense is Tense.PAST:
        return ("did not", "didn't")
    if third_singular:
        return ("does not", "doesn't")
    return ("do not", "don't")


def word_count(text: str) -> int:
    return len(text.split())


def finish(text: str) -> str:
    return text[0].upper() + text[1:] + "."


def nouns_tagged(tags: frozenset[Tag]) -> list[Noun]:
    return [noun for noun in NOUNS if noun.tags & tags]


class TextWriter:
    def __init__(self, rng: random.Random, tense: Tense | None = None) -> None:
        self._rng = rng
        if tense is None:
            tense = Tense.PAST if rng.random() < PAST_SHARE else Tense.PRESENT
        self.tense = tense
        self.recent: deque[str] = deque(maxlen=RECENT_WORDS)

    def _chance(self, share: float) -> bool:
        return self._rng.random() < share

    def pick(self, options: Sequence[T], key: Callable[[T], str]) -> T:
        fresh = [option for option in options if key(option) not in self.recent]
        choice = self._rng.choice(fresh or options)
        self.recent.append(key(choice))
        return choice

    def _name(self) -> Subject:
        return Subject(self.pick(NAMES, str), True, PERSON_TAGS)

    def _modifier(self, options: Sequence[Modifier], tags: frozenset[Tag]) -> str | None:
        fitting = [option for option in options if option.tags & tags]
        return self.pick(fitting, lambda option: option.word).word if fitting else None

    def noun_phrase(self, noun: Noun, plural: bool, determiners: Sequence[str] | None = None) -> str:
        head = noun.plural if plural else noun.singular
        if self._chance(ADJECTIVE_SHARE):
            adjective = self._modifier(ADJECTIVES, noun.tags)
            if adjective is not None:
                head = f"{adjective} {head}"
        if determiners is None and not plural and self._ownable(noun) and self._chance(POSSESSIVE_SHARE):
            return f"{self._possessor(noun)} {head}"
        if determiners is None:
            determiners = self._determiners(noun, plural)
        determiner = self._rng.choice(determiners)
        if determiner == "a":
            determiner = article(head)
        return f"{determiner} {head}"

    def _ownable(self, noun: Noun) -> bool:
        return Tag.PERSON not in noun.tags or Tag.RELATION in noun.tags

    def _determiners(self, noun: Noun, plural: bool) -> tuple[str, ...]:
        if not self._ownable(noun):
            return STRANGER_PLURAL_DETERMINERS if plural else STRANGER_SINGULAR_DETERMINERS
        return PLURAL_DETERMINERS if plural else SINGULAR_DETERMINERS

    def _possessor(self, owned: Noun) -> str:
        if self._chance(0.5):
            return f"{self._name().words}'s"
        owners = [noun for noun in nouns_tagged(PERSON_TAGS) if noun != owned]
        return f"the {self.pick(owners, lambda noun: noun.singular).singular}'s"

    def _place_noun(self, subject: Subject) -> Noun:
        places = PLACES
        if Tag.VEHICLE in subject.tags:
            places = tuple(place for place in PLACES if Tag.STOP in place.tags)
        return self.pick(places, lambda place: place.singular)

    def place_phrase(self, verb: Verb, subject: Subject) -> str:
        place = self._place_noun(subject)
        prepositions = place.motion if verb.moves else place.location
        return f"{self._rng.choice(prepositions)} {self.noun_phrase(place, False, ('the',))}"

    def subject(self, verb: Verb) -> Subject:
        if Tag.PERSON in verb.subjects:
            if self._chance(NAME_SHARE):
                return self._name()
            if self._chance(PRONOUN_SHARE):
                return self._rng.choice(PRONOUNS)
        noun = self.pick(nouns_tagged(verb.subjects), lambda noun: noun.singular)
        plural = self._chance(PLURAL_SHARE)
        return Subject(self.noun_phrase(noun, plural), not plural, noun.tags)

    def object_phrase(self, verb: Verb, subject: Subject) -> str:
        if Tag.PERSON in verb.objects:
            if self._chance(NAME_SHARE):
                name = self._name().words
                if name != subject.words:
                    return name
            if self._chance(PRONOUN_SHARE):
                own = OBJECT_PRONOUNS.get(subject.words)
                return self._rng.choice([word for word in OBJECT_PRONOUNS.values() if word != own])
        nouns = [noun for noun in nouns_tagged(verb.objects) if noun.singular not in subject.words.split()]
        if Tag.VEHICLE in subject.tags:
            nouns = [noun for noun in nouns if Tag.PLACE not in noun.tags or Tag.STOP in noun.tags]
        noun = self.pick(nouns, lambda noun: noun.singular)
        determiners = ("the",) if Tag.PLACE in noun.tags else None
        return self.noun_phrase(noun, self._chance(PLURAL_SHARE) and determiners is None, determiners)

    def _helper(self, subject: Subject, main: bool) -> str | None:
        roll = self._rng.random() if main else 1.0
        if roll < NEGATION_SHARE:
            return self._rng.choice(negation(subject.third_singular, self.tense))
        if roll < NEGATION_SHARE + MODAL_SHARE:
            return self._rng.choice(MODALS[self.tense])
        return None

    def predicate(self, verb: Verb, subject: Subject, main: bool = True, placed: bool = False) -> str:
        helper = self._helper(subject, main)
        if helper is None:
            parts = [conjugate(verb, subject.third_singular, self.tense)]
        else:
            parts = [helper, verb.base]
        has_object = bool(verb.objects) and (not verb.alone or self._chance(OBJECT_WITH_OPTIONAL_SHARE))
        if has_object:
            parts.append(self.object_phrase(verb, subject))
        needs_place = not has_object and not verb.alone
        if (verb.moves or verb.located) and (needs_place or (not placed and self._chance(PLACE_SHARE))):
            parts.append(self.place_phrase(verb, subject))
        elif helper is None and verb.adverbs and self._chance(ADVERB_SHARE):
            parts.append(self._rng.choice(verb.adverbs))
        return " ".join(parts)

    def clause(self, verb: Verb | None = None, main: bool = True, placed: bool = False) -> str:
        if verb is None:
            verb = self.pick(VERBS, lambda verb: verb.base)
        subject = self.subject(verb)
        return f"{subject.words} {self.predicate(verb, subject, main, placed)}"

    def _short_clause(self) -> str:
        verb = self.pick(ALONE_VERBS, lambda verb: verb.base)
        subject = self.subject(verb)
        words = f"{subject.words} {conjugate(verb, subject.third_singular, self.tense)}"
        if verb.adverbs and self._chance(0.5):
            return f"{words} {self._rng.choice(verb.adverbs)}"
        return words

    def _opener(self) -> tuple[str, bool]:
        if self._chance(PLACE_OPENER_SHARE):
            place = self.pick(PLACES, lambda place: place.singular)
            return f"{self._rng.choice(place.location)} the {place.singular}", True
        return self._rng.choice(OPENERS[self.tense]), False

    def _sentence(self) -> str:
        form = self._rng.choices(list(FORM_WEIGHTS), weights=list(FORM_WEIGHTS.values()))[0]
        match form:
            case Form.OPENER:
                opener, placed = self._opener()
                return finish(f"{opener}, {self.clause(placed=placed)}")
            case Form.LINKED:
                return finish(f"{self.clause()}, {self._rng.choice(LINKS)} {self.clause()}")
            case Form.TRAILING:
                return finish(f"{self.clause()} {self._rng.choice(TRAILING_JOINS)} {self.clause(main=False)}")
            case Form.LEADING:
                return finish(f"{self._rng.choice(LEADING_JOINS)} {self.clause(main=False)}, {self.clause()}")
            case Form.SHORT:
                return finish(self._short_clause())
            case _:
                return finish(self.clause())

    def short_sentence(self, words: int) -> str:
        if words == 1:
            return self._rng.choice(IMPERATIVES) + "."
        person_verbs = [verb for verb in ALONE_VERBS if Tag.PERSON in verb.subjects]
        verb = self.pick(person_verbs, lambda verb: verb.base)
        if words == 2:
            subject = self._name() if self._chance(0.5) else self._rng.choice(PRONOUNS)
            return finish(f"{subject.words} {conjugate(verb, subject.third_singular, self.tense)}")
        noun = self.pick(nouns_tagged(verb.subjects), lambda noun: noun.singular)
        return finish(f"the {noun.singular} {conjugate(verb, True, self.tense)}")

    def sentence(self, limit: int) -> str:
        if limit <= 3:
            return self.short_sentence(limit)
        for _ in range(ATTEMPTS):
            candidate = self._sentence()
            words = word_count(candidate)
            if words <= limit and limit - words != 1:
                return candidate
        return self.short_sentence(3)


def generate_mixed_text(length: int = 50, rng: random.Random | None = None) -> str:
    writer = TextWriter(rng or random.Random())
    sentences = []
    remaining = length
    while remaining > 0:
        sentence = writer.sentence(remaining)
        sentences.append(sentence)
        remaining -= word_count(sentence)
    return " ".join(sentences)


SENTENCE_END = re.compile(r"\. +(?=\S)")


def respace(text: str, gap: int) -> str:
    return SENTENCE_END.sub("." + " " * gap, text)
