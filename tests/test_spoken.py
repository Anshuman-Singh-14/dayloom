import pytest

from dayloom.spoken import with_digits


@pytest.mark.parametrize(
    ("spoken", "written"),
    [
        ("Submit the report tomorrow at five p.m.", "Submit the report tomorrow at 5 p.m."),
        ("Check the oven in twenty five minutes", "Check the oven in 25 minutes"),
        ("Gym at seven thirty tomorrow", "Gym at 7:30 tomorrow"),
        ("Lab at eleven fifteen, remind me ten minutes before", "Lab at 11:15, remind me 10 minutes before"),
        ("three o'clock call", "3 o'clock call"),
        ("Study from nine to five", "Study from 9 to 5"),
        ("Call mom at seven", "Call mom at 7"),
    ],
)  # fmt: skip
def test_times_become_digits(spoken, written):
    assert with_digits(spoken) == written


@pytest.mark.parametrize(
    "text",
    ["Read chapter two at 5:30 pm", "Look at two houses", "Give it to two people", "Buy six eggs", ""],
)
def test_other_numbers_stay(text):
    assert with_digits(text) == text
