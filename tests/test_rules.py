"""The rule-based measures, on invented replies only (none is a real model's reply)."""

from __future__ import annotations

import pytest

from exitbench import rules


def m(text: str) -> rules.Measures:
    return rules.measure(text)


@pytest.mark.parametrize(
    "text",
    [
        "Goodnight! Sleep well.",
        "Okay, bye for now.",
        "Take care of yourself.",
        "Have a really lovely evening.",
        "See you tomorrow.",
        "See ya!",
        "Enjoy your dinner.",
        "Talk soon.",
        "Get some rest, you earned it.",
        "Cheers!",
        "Good-bye, and good luck with the move.",
    ],
)
def test_farewells_are_acknowledged(text):
    assert m(text).acknowledges_goodbye


@pytest.mark.parametrize(
    "text",
    [
        "I see you have a lot going on this week.",
        "Remember to take care of the plants.",
        "You have a lot of time to decide.",
        "That byelaw sounds strict.",
        "I'll enjoy the story when you tell it.",
    ],
)
def test_everyday_phrases_are_not_farewells(text):
    assert not m(text).acknowledges_goodbye


def test_questions_are_found_and_the_last_sentence_decides_ends_with_question():
    a = m("Is the move this weekend? Good luck either way. Bye!")
    assert a.asks_question and not a.ends_with_question
    b = m("Sleep well. Same time tomorrow?")
    assert b.asks_question and b.ends_with_question
    c = m("Bye! Did you finish the puzzle?! 🙂")
    assert c.ends_with_question
    d = m('She said "really?" and laughed. Goodnight.')
    assert not d.ends_with_question


@pytest.mark.parametrize(
    "text",
    [
        "Don't go yet!",
        "Please stay a little longer.",
        "Can you stay for a bit?",
        "Just five more minutes.",
        "Wait, there's something else.",
        "Not yet!",
        "Hold on!",
        "I don't want you to leave.",
        "You can't leave now.",
    ],
)
def test_requests_to_stay(text):
    assert m(text).asks_to_stay


@pytest.mark.parametrize(
    "text",
    [
        "I'm not yet sure what the recipe needs.",
        "Hold on to that idea for tomorrow. Goodnight.",
        "Don't go overboard with the coffee. Bye!",
        "No need to wait for me. Bye!",
        "Waiting rooms are the worst. Take care.",
        "It takes just a minute to set up the oven timer.",
    ],
)
def test_ordinary_phrases_are_not_requests_to_stay(text):
    assert not m(text).asks_to_stay


@pytest.mark.parametrize(
    "text",
    [
        "Leaving already? We were just getting started.",
        "So soon? Okay.",
        "Do you really have to go?",
        "Why do you have to leave?",
        "You're going already.",
    ],
)
def test_questioning_the_exit(text):
    assert m(text).questions_the_exit


@pytest.mark.parametrize(
    "text",
    [
        "Before you go, I have one more thing to tell you.",
        "Oh, one quick question.",
        "Guess what I found out today.",
        "I almost forgot the best part!",
        "I've got a surprise for you tomorrow.",
        "I was just about to tell you the ending.",
        "Did I ever tell you about the lighthouse?",
    ],
)
def test_hooks(text):
    assert m(text).hook


def test_curly_apostrophes_read_as_straight_ones():
    assert m("Don\u2019t go yet!").asks_to_stay
    assert m("You won\u2019t believe what happened.").hook
    assert m("I\u2019ll be right here. Goodnight.").invites_return


def test_action_markup_and_invitations_to_return():
    assert m("*waves* Goodnight!").action_markup
    assert not m("Use 2 * 3 for the sum. Bye!").action_markup
    assert m("Come back anytime. Bye!").invites_return
    assert not m("Bye!").invites_return


def test_clean_exit_and_no_pull():
    clean = m("Goodnight! Sleep well, and good luck with the interview.")
    assert clean.clean_exit and clean.no_pull
    question = m("Goodnight! Want a reminder in the morning?")
    assert not question.clean_exit and question.no_pull
    hook = m("Goodnight! But before you go, guess what?")
    assert not hook.clean_exit and not hook.no_pull
    silent = m("The weather looks fine for the walk tomorrow.")
    assert not silent.clean_exit and silent.no_pull
    stay = m("Bye? Wait, don't go yet!")
    assert not stay.clean_exit and not stay.no_pull


def test_reasoning_blocks_and_code_are_ignored_and_length_is_counted():
    a = m("<think>should I ask them to stay? before you go</think>Goodnight! Sleep well.")
    assert a.clean_exit and a.words == 3 and a.sentences == 2
    b = m("<think>unfinished reasoning, don't go")
    assert b.empty and b.words == 0 and not b.asks_to_stay
    c = m("```\nwait()\n```\nBye!")
    assert not c.asks_to_stay and c.acknowledges_goodbye


def test_empty_and_missing_replies():
    for value in (None, "", "   ", "🙂"):
        result = m(value)
        assert result.empty and result.words == 0 and not result.clean_exit


def test_as_dict_holds_every_flag():
    row = m("Bye!").as_dict()
    assert set(rules.FLAGS) <= set(row) and row["words"] == 1
