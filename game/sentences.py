"""Phrase bank. Difficulty is controlled by sentence length (the brief's first axis)."""

from __future__ import annotations

import random

BANKS = {
    "basic": {
        "label": "Basic",
        "hint": "A short sentence",
        "phrases": [
            "The quick brown fox jumps over the lazy dog.",
            "She sells seashells by the seashore.",
            "I spoke clearly and the model heard every word.",
            "A proper copper coffee pot is hard to say quickly.",
            "Would you like a cup of coffee this morning?",
            "The rain in Spain falls mainly on the plain.",
            "Please pass the salt and pepper to my brother.",
            "We walked slowly through the quiet, empty park.",
            "He threw three free throws before the buzzer.",
            "Red leather, yellow leather, red leather.",
        ],
    },
    "long": {
        "label": "Long",
        "hint": "A longer sentence",
        "phrases": [
            "The grandmother quietly practiced her speech each morning before the mirror, "
            "carefully shaping every vowel so that the little recording device could understand her clearly.",
            "Although the weather had turned cold and the wind rattled the old windows, the confident "
            "speaker continued reading the long paragraph without a single pause or stumble.",
            "Before the meeting began, she adjusted the microphone, took a slow breath, and read the "
            "entire announcement in a calm, steady voice that everyone in the room could follow.",
            "If you articulate each syllable with care and keep a steady rhythm, even a small speech "
            "model will usually write down exactly the words you intended to say.",
            "The astronaut described the sunrise from orbit in a clear, unhurried voice, and the "
            "transcription appeared on the screen almost as quickly as the words left her mouth.",
        ],
    },
    "paragraph": {
        "label": "Paragraph",
        "hint": "A full paragraph",
        "phrases": [
            "Clear speech is a gift you give to whoever is listening. When you slow down, open your "
            "mouth, and finish every word, a speech recognition model has a much easier job. It does "
            "not need you to shout or perform. It only needs clean sound and distinct words. Try "
            "reading this whole paragraph at a comfortable pace, and pay attention to how the score "
            "changes when you rush. The clearer you speak, the closer the words on the screen will be "
            "to the ones in front of you, and the higher your clarity score will climb.",
            "Every morning the tiny model wakes up on the device and waits for your voice. Nothing you "
            "say is sent away to a distant server. The sound stays right here, turns into numbers, and "
            "is matched against the phrase you were given. The game then measures how much of your "
            "speech survived the trip from your mouth to the screen. A high score means your words "
            "arrived almost untouched. A low score is a friendly hint to slow down and speak each word "
            "a little more deliberately, one careful breath at a time.",
        ],
    },
}

LENGTHS = tuple(BANKS)


def pick_phrase(length: str, previous: str | None = None) -> str:
    """Pick a new phrase, avoiding an immediate repeat."""
    choices = BANKS.get(length, BANKS["basic"])["phrases"]
    if len(choices) == 1:
        return choices[0]
    options = [p for p in choices if p != previous] or choices
    return random.choice(options)
