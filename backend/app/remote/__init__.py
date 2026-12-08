"""Specialists that run as a SEPARATE service (their own process, their own port).

    contracts.py    what each remote specialist takes in and gives back (+ a version)
    specialists.py  the specialists themselves - plain functions, no database, no Amber imports
    server.py       a small web server that hosts them:  python -m app.remote.server --port 8765
    client.py       how Amber (the conductor) calls them: HTTP when a URL is set, else in-process -
                    but ALWAYS through the same contract check

Amber's own code may import only `client` and `contracts` from here (a test enforces it).
"""
