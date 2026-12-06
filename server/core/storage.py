"""
storage.py — Picks which database the server uses.
Owner: Person 1

Every other file imports the database from here:
    from server.core.storage import db
so switching databases only needs USE_MEMORY_DB in config.py.
"""
from server.config import USE_MEMORY_DB

if USE_MEMORY_DB:
    from server.core import memory_db as db      # temporary test version
else:
    from server.db import database as db         # Person 4's real database