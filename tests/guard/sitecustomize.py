"""Loads the guard into every program that a test starts.

Python loads a module of this name by itself when it starts, from the folders in PYTHONPATH, where `conftest`
puts this one. Ubuntu's Python has one of its own, so the tests themselves import the guard by its name.
"""

import address_guard  # noqa: F401 - loading it is all it takes
