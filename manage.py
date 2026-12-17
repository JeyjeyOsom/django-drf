#!/usr/bin/env python
"""Django's command-line utility for administrative tasks.

Every Django command starts here, for example:
    python manage.py runserver     start the development server
    python manage.py migrate       create or update the database tables
    python manage.py seed_demo     our own command that adds sample data
"""

import os
import sys


def main():
    """Run administrative tasks."""
    # Tell Django which settings file to use: config/settings.py.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    # sys.argv holds the words typed after `python`, e.g. ["manage.py", "runserver"].
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
