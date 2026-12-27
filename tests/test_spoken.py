import pytest

from dayloom.spoken import with_digits


@pytest.mark.parametrize(
    ("spoken", "written"),
    [
        ("Submit the report tomorrow at five p.m.", "Submit the report tomorrow at 5 p.m."),
        ("Check the oven in twenty five minutes", "Check the oven in 25 minutes"),
        ("Gym at seven thirty tomorrow", "Gym at 7:30 tomorrow"),
        ("Lab at eleven fifteen, remind me ten minutes before", "Lab at 11:15, remind me 10 minutes before"),
        ("Meet at six thirty but remind me five minutes prior", "Meet at 6:30 but remind me 5 minutes prior"),
        ("three o'clock call", "3 o'clock call"),
        ("Study from nine to five", "Study from 9 to 5"),
        ("Call mom at seven", "Call mom at 7"),
        ("Lab two to four p.m.", "Lab 2 to 4 p.m."),
        ("Lab nine thirty to eleven am", "Lab 9:30 to 11 am"),
        ("Meet between two and four pm", "Meet between 2 and 4 pm"),
        ("Leave at half past seven", "Leave at half past 7"),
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
