"""Loads what guards the tests into every program that one starts.

Python loads a module of this name by itself when it starts, from the folders in PYTHONPATH, where `conftest`
puts this one. Ubuntu's Python has one of its own, so the tests themselves import the others by their names.
"""

import address_guard  # noqa: F401 - loading it is all it takes
import own_memory  # noqa: F401 - as above
